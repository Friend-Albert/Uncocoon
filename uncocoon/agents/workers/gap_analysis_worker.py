# -*- coding: utf-8 -*-

from pydantic import Field

from uncocoon.agents.worker import Worker
from uncocoon.llm.client import CoreLLMClient
from uncocoon.logger_config import logger
from uncocoon.models.events import (
    GapAnalysisResultEvent,
)
from uncocoon.state.global_state import GlobalState


class GapAnalysisWorker(Worker):
    """
    一个“思考型”工作单元，负责分析给定的一组文本，以识别出其中存在的知识差距。
    它利用大语言模型来判断，为了形成对一个主题的全面理解，当前还缺少哪些关键信息。
    """

    name: str = "gap_analysis_expert"
    instruction: str = "分析现有信息，识别知识空白和待补充的研究方向。"

    llm_client: CoreLLMClient = Field(exclude=True)
    system_prompt: str = Field(exclude=True)

    async def astream(self, global_state: GlobalState, task_id: str):
        planning = global_state.custom_state.planning
        task = planning.get_item(task_id)
        if not task:
            logger.error(f"在规划中未找到任务ID: {task_id}")
            return

        logger.info(f"差距分析专家接收到任务: '{task.description}'")

        try:
            # 1. 从“黑板”获取上下文
            shared_context = global_state.custom_state.shared_context
            documents = shared_context.get("documents", [])

            if not documents:
                logger.warning("黑板上没有找到任何文档，差距分析专家无法执行。")
                yield GapAnalysisResultEvent(gaps_json="[]")  # 产出一个空的JSON数组
                return

            # 2. 构建提示词
            docs_str_parts = []
            for doc in documents:
                doc_str = f"标题: {doc.get('title', 'N/A')}\n内容: {doc.get('content', '')}"
                docs_str_parts.append(doc_str)
            docs_context_str = "\n\n---\n\n".join(docs_str_parts)

            user_prompt = f"参考文章信息:\n{docs_context_str}"
            topic = global_state.custom_state.root_task
            messages = [
                {"role": "system", "content": self.system_prompt.format(topic=topic)},
                {"role": "user", "content": user_prompt},
            ]

            # 3. 调用LLM
            response = self.llm_client.chat_completion(
                messages=messages,
                model=self.llm_model,
                temperature=0.4,
            )

            response_content = response.choices[0].message.content

            # 4. 清理并产出结果
            if "```json" in response_content:
                response_content = response_content.split("```json")[1].split("```")[0].strip()

            result_summary = f"当前还缺乏的信息有: {response_content}"
            task.result_summary = result_summary

            yield GapAnalysisResultEvent(gaps_json=response_content)
            logger.info("差距分析专家成功完成任务。")

        except Exception as e:
            logger.error(f"差距分析专家在执行任务 '{task.description}' 时出错: {e}", exc_info=True)
            # 将异常抛出，由Supervisor处理
            raise
