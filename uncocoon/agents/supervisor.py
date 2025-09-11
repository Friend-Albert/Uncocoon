"""
定义 Supervisor Agent，整个多智能体系统的总指挥。
"""

import json
import os
import traceback
from typing import AsyncIterable, Dict, List, Optional

from jinja2 import Template
from pydantic import Field

from uncocoon.agents.base_agent import Agent
from uncocoon.agents.worker import Worker
from uncocoon.llm.client import CoreLLMClient
from uncocoon.logger_config import logger
from uncocoon.models.events import (
    AssignTodoEvent,
    BaseEvent,
    ErrorEvent,
    GapAnalysisResultEvent,
    KnowledgeBaseResultEvent,
    OutputTextEvent,
    PlanningEvent,
    WebSearchResultEvent,
)
from uncocoon.models.planning import Planning, PlanningItem, TaskType
from uncocoon.state.deep_search_state import DeepSearchStateManager
from uncocoon.state.global_state import GlobalState


class Supervisor(Agent):
    """
    Supervisor Agent 是研究流程的总指挥和协调者。

    它的核心职责包括：
    1.  **规划（Planning）**：接收一个高层级的根任务（root_task），通过调用 LLM 生成一个
        由多个具体步骤（PlanningItem）组成的结构化计划。
    2.  **任务分配（Dispatching）**：按照计划，依次将任务项（PlanningItem）分配给
        对应的、最合适的 Worker Agent 来执行。
    3.  **动态调整（Dynamic Adjustment）**：在每个 Worker 执行完任务后，根据其产出的结果，
        再次调用 LLM 来评估当前计划，并决定是继续执行、修改计划还是结束流程。
    """

    workers: Dict[str, Worker] = Field(default_factory=dict)
    state_manager: Optional[DeepSearchStateManager] = Field(default=None)
    llm_client: CoreLLMClient

    # --- 内部使用的模板对象 ---
    planning_decompose_prompt_template: Template  # 新增：用于任务分解的提示词模板

    async def astream(self, global_state: GlobalState, **kwargs) -> AsyncIterable[PlanningEvent]:
        """Supervisor 的核心执行循环。"""
        stop_before_task = kwargs.get("stop_before_task")
        planning: Planning = global_state.custom_state.planning

        if not planning or not planning.items:
            logger.info("未找到有效规划，开始制定新规划...")
            planning = self._create_initial_plan(global_state.custom_state.root_task)
            global_state.custom_state.planning = planning

            yield PlanningEvent(
                action="made",
                planning=planning,
                usage=global_state.custom_state.total_usage,
            )
            if self.state_manager:
                await self.state_manager.dump(global_state.custom_state)

        logger.info("规划制定完成或已存在，开始执行...")

        while planning.get_todos():
            next_todo = planning.get_next_todo()
            logger.info(f"准备执行下一个任务: ID={next_todo.id}, 任务类型: {next_todo.task_type.value}")

            # --- “暂停/快照”功能 ---
            if stop_before_task and next_todo.task_type.value == stop_before_task:
                logger.info(f"触发停止条件：即将在任务 {stop_before_task} 前停止。")

                snapshot_dir = "evaluation/snapshots"
                os.makedirs(snapshot_dir, exist_ok=True)
                file_path = os.path.join(snapshot_dir, f"{stop_before_task}_input.json")

                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(global_state.model_dump_json(indent=2))

                logger.info(f"当前状态已作为“黄金数据集”快照，保存至: {file_path}。流程终止。")
                # 抛出一个特殊的事件来通知调用者
                yield BaseEvent(event_type="snapshot_created", details={"path": file_path})
                return  # 停止生成器，终止流程

            # --- 任务分解逻辑（前置判断） ---
            if next_todo.task_type == TaskType.COMPREHENSIVE_REPORT:
                logger.info(f"检测到复杂任务 '{next_todo.description}'，跳过执行，直接进入分解阶段。")
                async for receive_chunk in self._update_planning(
                    global_state=global_state,
                    task_to_update=next_todo,
                ):
                    yield receive_chunk

                if self.state_manager:
                    await self.state_manager.dump(state=global_state.custom_state)
                continue

            # --- Worker 执行 ---
            yield AssignTodoEvent(
                agent_name=next_todo.assign_agent,
                planning_item=next_todo,
            )

            if next_todo.assign_agent not in self.workers:
                error_msg = f"Worker '{next_todo.assign_agent}' 未找到。"
                logger.error(error_msg)
                yield ErrorEvent(message=error_msg, api_exception=ValueError(error_msg))
                return

            worker = self.workers[next_todo.assign_agent]
            try:
                logger.info(f"Worker '{worker.name}' 开始执行任务...")
                accumulated_text_output = ""
                async for worker_chunk in worker.astream(
                    global_state=global_state,
                    task_id=next_todo.id,
                ):
                    # --- 核心重构：捕获事件并更新“黑板” --- #
                    if isinstance(worker_chunk, (KnowledgeBaseResultEvent, WebSearchResultEvent)):
                        documents = global_state.custom_state.shared_context.setdefault("documents", [])
                        documents.extend(worker_chunk.documents)
                        logger.info(
                            f"黑板更新：从 {worker.name} 收到 {len(worker_chunk.documents)} 篇文档，"
                            f"当前共 {len(documents)} 篇。"
                        )

                    elif isinstance(worker_chunk, GapAnalysisResultEvent):
                        global_state.custom_state.shared_context["gaps_json"] = worker_chunk.gaps_json
                        logger.info(f"黑板更新：从 {worker.name} 收到知识差距JSON。")

                    elif isinstance(worker_chunk, OutputTextEvent):
                        accumulated_text_output += worker_chunk.delta

                    yield worker_chunk  # 仍将原始事件流转发出去

                # --- 在Worker执行完成后，处理累积的产出并更新状态 --- #
                if accumulated_text_output:
                    logger.info(f"Worker '{worker.name}' 产出完整文本，开始更新黑板和任务摘要。")
                    reports = global_state.custom_state.shared_context.setdefault("reports", [])
                    reports.append(
                        {
                            "task_id": next_todo.id,
                            "description": next_todo.description,
                            "content": accumulated_text_output,
                        }
                    )
                    next_todo.result_summary = accumulated_text_output

                logger.info(f"Worker '{worker.name}' 执行任务完成。")
            except Exception as e:
                logger.error(f"执行 Worker '{worker.name}' 时出错: {e}")
                traceback.print_exc()
                yield ErrorEvent(message=str(e), api_exception=e)
                return

            # --- 更新规划（标记完成） --- #
            logger.info("任务完成，开始更新规划...")
            async for receive_chunk in self._update_planning(
                global_state=global_state,
                task_to_update=next_todo,
            ):
                yield receive_chunk

            if self.state_manager:
                await self.state_manager.dump(state=global_state.custom_state)

            yield PlanningEvent(
                action="update",
                planning=planning,
                usage=global_state.custom_state.total_usage,
            )
        logger.info("所有规划任务已完成。")

    def _create_initial_plan(self, root_task: str) -> Planning:
        """
        根据“层级规划”思想，创建一个简洁的、高层级的初始计划。
        """
        logger.info("正在创建高层级初始计划...")

        plan_items = [
            PlanningItem(
                id="1",
                task_type=TaskType.KNOWLEDGE_BASE_SEARCH,
                assign_agent="knowledge_base_expert",
                description=f"针对主题“{root_task}”，从内部知识库中初步检索相关信息。",
            ),
            PlanningItem(
                id="2",
                task_type=TaskType.GAP_ANALYSIS,
                assign_agent="gap_analysis_expert",
                description="分析初步检索到的信息，识别出当前内容的知识空白和待补充的研究方向。",
            ),
            PlanningItem(
                id="3",
                task_type=TaskType.WEB_SEARCH,
                assign_agent="web_search_expert",
                description="根据分析出的知识空白，进行针对性的网络搜索，以补充缺失的信息。",
            ),
            PlanningItem(
                id="4",
                task_type=TaskType.COMPREHENSIVE_REPORT,
                assign_agent="llm_generator_expert",  # 报告生成任务最终由它执行，但Supervisor会先分解它
                description=f"综合现有全部信息，生成一份关于“{root_task}”的最终综合报告。这是一个复杂的、需要进一步分解的任务。",
            ),
        ]

        planning = Planning(root_task=root_task, items=plan_items)

        logger.info(f"已创建包含 {len(plan_items)} 个步骤的高层级计划。")
        logger.info("--- 初始计划已生成 ---")
        logger.info(planning.to_markdown_str())
        logger.info("--------------------")

        return planning

    async def _update_planning(
        self, global_state: GlobalState, task_to_update: PlanningItem
    ) -> AsyncIterable[PlanningEvent]:  # Changed return type
        """
        根据任务类型，执行不同操作：
        - 如果是 COMPREHENSIVE_REPORT，则将其分解为子任务并替换原任务。
        - 否则，仅将任务标记为完成。
        """
        planning = global_state.custom_state.planning

        # 1. 如果是需要分解的复杂任务
        if task_to_update.task_type == TaskType.COMPREHENSIVE_REPORT:
            logger.info(f"检测到复杂任务 '{task_to_update.description}'，开始分解。")

            # 获取分解所需的上下文
            completed_tasks_summary = "\n".join(
                [
                    f"- {item.description}: {item.result_summary}"
                    for item in planning.items
                    if item.done and item.result_summary
                ]
            )
            context_for_decomposition = (
                f"当前正在规划根任务 '{planning.root_task}'，需要分解以下复杂任务：'{task_to_update.description}'。"
            )
            if completed_tasks_summary:
                summary_header = "\n\n为了更好地分解，请参考已完成任务的总结:\n"
                context_for_decomposition += summary_header
                context_for_decomposition += completed_tasks_summary

            sub_tasks = await self._decompose_task_with_llm(task_to_update, context_for_decomposition)

            if sub_tasks:
                # 用分解后的子任务替换原有的复杂任务
                try:
                    index_to_insert = next(i for i, item in enumerate(planning.items) if item.id == task_to_update.id)
                    planning.items.pop(index_to_insert)

                    numeric_ids = [int(item.id) for item in planning.items if item.id.isdigit()]
                    current_max_id = max(numeric_ids + [0])
                    for i, sub_task in enumerate(sub_tasks):
                        sub_task.id = str(current_max_id + 1 + i)
                        planning.items.insert(index_to_insert + i, sub_task)

                    logger.info(f"成功将 '{task_to_update.description}' 分解为 {len(sub_tasks)} 个子任务并插入规划。")
                except (StopIteration, ValueError) as e:
                    logger.error(f"在规划中替换任务ID {task_to_update.id} 时出错: {e}")
            else:
                logger.warning(
                    f"任务 '{task_to_update.description}' 未能成功分解为子任务。"
                    "该任务将被标记为完成，但可能不会产生预期结果。"
                )
                # 分解失败，作为回退，标记为完成
                task_to_update.done = True
                planning.update_item(task_to_update.id, task_to_update)

        # 2. 如果是简单任务 (此方法在简单任务执行后被调用)
        else:
            task_to_update.done = True
            planning.update_item(task_to_update.id, task_to_update)
            logger.info(f"任务 '{task_to_update.description}' 已标记为完成。")

        # 无论如何，都发出规划更新事件
        yield PlanningEvent(
            action="update",
            planning=planning,
            usage=global_state.custom_state.total_usage,
        )

    async def _decompose_task_with_llm(self, task_to_decompose: PlanningItem, context: str) -> List[PlanningItem]:
        """
        使用LLM和Function Calling来分解一个复杂的任务项，并返回一个子任务列表。
        这是层级规划的核心。
        """

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "save_tasks",
                    "description": "调用此函数以分解任务，按顺序传入子任务描述",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "task_descriptions": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "子任务描述列表",
                            },
                        },
                        "required": ["task_descriptions"],
                    },
                },
            }
        ]

        messages = [
            {
                "role": "user",
                "content": self._prepare_decompose_prompt(task_to_decompose=task_to_decompose, context=context),
            },
        ]

        response = self.llm_client.chat_completion(
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )

        tool_calls = response.choices[0].message.tool_calls
        if not tool_calls:
            logger.warning("LLM未能成功分解任务，未返回任何工具调用。")
            return []

        tool_call = tool_calls[0]
        if tool_call.function.name == "save_tasks":
            try:
                args = json.loads(tool_call.function.arguments)
                task_descriptions = args.get("task_descriptions", [])

                sub_tasks = []
                for desc in task_descriptions:
                    sub_tasks.append(
                        PlanningItem(
                            id="sub",  # ID将在插入时被重新分配
                            task_type=TaskType.FOCUSED_REPORT,  # Changed task_type to FOCUSED_REPORT
                            assign_agent="llm_generator_expert",  # Hardcode assign_agent
                            description=desc,
                        )
                    )
                logger.info(f"LLM成功将任务分解为 {len(sub_tasks)} 个子任务。")

                # 在末尾追加最终的“整合报告”任务
                sub_tasks.append(
                    PlanningItem(
                        id="final_synthesis",  # ID将在插入时被重新分配
                        task_type=TaskType.SYNTHESIZE_REPORT,
                        assign_agent="llm_generator_expert",
                        description="整合所有已完成的“专注报告”，生成一份结构完整、内容连贯的最终综合报告。请确保移除重复信息，增加总结和结论。",
                    )
                )
                logger.info("已在任务列表末尾追加“最终整合报告”任务。")

                return sub_tasks
            except json.JSONDecodeError as e:
                logger.error(f"解析LLM返回的子任务参数失败: {e}")
                return []
        return []

    def _prepare_decompose_prompt(self, task_to_decompose: PlanningItem, context: str) -> str:
        """为分解任务准备提示。"""
        # 此处我们假设有一个名为 planning_decompose_prompt_template 的新模板
        # 这个模板需要被创建和加载
        prompt_template = getattr(self, "planning_decompose_prompt_template", Template("缺少分解模板"))
        return prompt_template.render(
            task_to_decompose=task_to_decompose.description,
            context=context,
            worker_details=self._format_agent_desc(),
        )

    def _format_agent_desc(self) -> str:
        """格式化所有 Worker 的描述，用于提示词。"""
        if not self.workers:
            return "- 暂无可用成员。"
        descs = []
        for worker in self.workers.values():
            descs.append(f"- 成员name: {worker.name}  成员能力: {worker.instruction}")
        return "\n".join(descs)
