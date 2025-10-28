"""
实现 LLM 生成专家 Worker。
"""

from typing import AsyncIterable

from pydantic import Field

from uncocoon.agents.worker import Worker
from uncocoon.llm.client import CoreLLMClient
from uncocoon.logger_config import logger
from uncocoon.models.events import BaseEvent, OutputTextEvent
from uncocoon.state.global_state import GlobalState


class LLMGeneratorWorker(Worker):
    """
    LLM 生成专家（LLM Generator Worker）。

    负责将其他 Worker 收集到的背景资料进行最终的综合、分析，
    并生成一篇结构化的深度分析报告。
    """

    # 定义 Worker 的固定属性
    name: str = "llm_generator_expert"
    instruction: str = "根据给定的主题和背景资料，撰写一份全面、深刻的综合分析报告。"

    # --- 内部使用的服务实例 ---
    llm_client: CoreLLMClient = Field(exclude=True)
    system_prompt: str = Field(exclude=True)

    async def astream(self, global_state: GlobalState, task_id: str) -> AsyncIterable[BaseEvent]:
        """
        执行报告生成任务的核心方法。
        新版：从共享的“黑板”中主动获取上下文，而不是依赖 context 参数。
        """
        planning = global_state.custom_state.planning
        task = planning.get_item(task_id)
        if not task:
            logger.error(f"在规划中未找到任务ID: {task_id}")
            return

        # 1. 从“黑板”获取上下文
        shared_context = global_state.custom_state.shared_context
        documents = shared_context.get("documents", [])
        previous_reports = shared_context.get("reports", [])

        # 2. 构建一个更丰富的提示词
        prompt_parts = []
        prompt_parts.append(f"当前需要完成的任务是：'{task.description}'")
        prompt_parts.append(f"整个研究的根任务是：'{planning.root_task}'")

        if previous_reports:
            report_summaries = ["为了确保报告的连续性和一致性，请参考已经完成的相关报告部分："]
            for report in previous_reports:
                report_summaries.append(f"- 已完成部分“{report['description']}”的内容: {report['content']}")
            prompt_parts.append("\n".join(report_summaries))

        if documents:
            docs_str_parts = []
            for doc in documents:
                if doc.get("published_at") is not None:
                    doc_str = f"标题: {doc.get('title')} 发布于: {doc.get('published_at')}\n内容: {doc.get('content')}"
                else:
                    doc_str = f"标题: {doc.get('title')}\n内容: {doc.get('content')}"
                docs_str_parts.append(doc_str)

            docs_context_str = "\n\n---\n\n".join(docs_str_parts)
            prompt_parts.append("请基于以下原始参考资料进行撰写：\n" + docs_context_str)

        user_prompt = "\n\n".join(prompt_parts)

        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        logger.info(f"LLM生成专家接收到任务: '{task.description}, 上下文长度为{len(user_prompt)}'")

        # 3. 调用 LLM 并产出结果
        try:
            response = self.llm_client.chat_completion(
                messages=messages,
                model=self.llm_model,
                temperature=0.4,
            )

            final_report = response.choices[0].message.content
            if final_report:
                # Worker的核心职责是产出结果，而不是更新状态
                yield OutputTextEvent(delta=final_report)

            logger.info(f"LLM生成专家成功完成任务 '{task.description}'。")

        except Exception as e:
            logger.error(f"LLM生成专家在执行任务 '{task.description}' 时出错: {e}", exc_info=True)
            # 失败时不再自行更新任务状态，而是将异常抛出，由Supervisor处理
            raise
