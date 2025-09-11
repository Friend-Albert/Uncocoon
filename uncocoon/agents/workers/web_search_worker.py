"""
实现网络搜索专家 Worker。
"""

import json
from typing import AsyncIterable, Dict, List

from pydantic import Field
from tavily import TavilyClient

from uncocoon.agents.worker import Worker
from uncocoon.logger_config import logger
from uncocoon.models.events import BaseEvent, WebSearchResultEvent
from uncocoon.state.global_state import GlobalState


class WebSearchWorker(Worker):
    """
    网络搜索专家（Web Search Worker）。

    使用 Tavily API 来执行外部网络搜索，并对结果进行分级处理，
    输出干净的字典列表。
    """

    # 定义 Worker 的固定属性
    name: str = "web_search_expert"
    instruction: str = "执行外部网络搜索，以获取关于特定主题的最新信息、数据或背景知识。"

    # --- 内部使用的服务实例 ---
    client: TavilyClient = Field(exclude=True)

    async def astream(
        self, global_state: GlobalState, task_id: str, max_results: int = 5, **kwargs
    ) -> AsyncIterable[BaseEvent]:
        """
        执行搜索、分级处理和数据清理的核心方法。
        新版：从共享的“黑板”中主动获取搜索查询指令。
        """
        planning = global_state.custom_state.planning
        task = planning.get_item(task_id)
        if not task:
            logger.error(f"在规划中未找到任务ID: {task_id}")
            return

        # 1. 从“黑板”获取搜索查询列表
        shared_context = global_state.custom_state.shared_context
        gaps_json = shared_context.get("gaps_json", "[]")
        queries = []
        try:
            # 解析由GapAnalysisWorker生成的JSON
            queries_from_gaps = json.loads(gaps_json)
            if isinstance(queries_from_gaps, list) and all(isinstance(q, str) for q in queries_from_gaps):
                queries = queries_from_gaps
                logger.info(f"成功从黑板解析出 {len(queries)} 个搜索查询。")
            else:
                logger.warning(f"黑板中的gaps_json不是一个字符串列表，将使用任务描述作为查询。 内容: {gaps_json}")
                queries = [task.description]
        except (json.JSONDecodeError, TypeError):
            logger.warning(f"解析gaps_json失败，将使用任务描述作为查询。 内容: {gaps_json}")
            queries = [task.description]

        if not queries:
            logger.warning("没有可执行的搜索查询。")
            yield WebSearchResultEvent(documents=[])
            return

        # 2. 对每个查询执行搜索并聚合结果
        raw_documents = []
        any_query_succeeded = False
        try:
            for query in queries:
                try:
                    response = self.client.search(
                        query=query,
                        max_results=max_results,
                    )
                    results = response.get("results", [])
                    raw_documents.extend(results)
                    any_query_succeeded = True
                    logger.info(f"查询 '{query}' 检索到 {len(results)} 个结果。")
                except Exception as e:
                    logger.error(f"网络搜索专家在执行查询 '{query}' 时出错: {e}", exc_info=True)

            if not any_query_succeeded:
                raise RuntimeError("所有网络搜索查询均失败。")

            if not raw_documents:
                yield WebSearchResultEvent(documents=[])
                return

            # 3. 分级处理成干净的字典列表
            processed_documents: List[Dict[str, str]] = []
            for doc in raw_documents:
                processed_documents.append(
                    {
                        "title": doc.get("title", "无标题"),
                        "content": doc.get("content", ""),
                    }
                )

            logger.info(f"处理了 {len(processed_documents)} 篇搜索结果用于上下文构建。")
            task.result_summary = f"处理了 {len(processed_documents)} 篇搜索结果用于上下文构建。"

            # 4. 产生事件，将结果放入黑板（由Supervisor处理）
            yield WebSearchResultEvent(documents=processed_documents)

        except Exception as e:
            logger.error(f"网络搜索专家在执行任务 '{task.description}' 时发生严重错误: {e}", exc_info=True)
            raise  # 将严重错误抛给Supervisor

    def _get_queries_from_context(self, context: str, fallback_query: str) -> List[str]:
        """
        智能地从上下文（context）中提取查询列表。
        如果上下文是有效的JSON列表，则使用它；否则，回退到使用任务描述。
        """
        if not context:
            logger.info("上下文为空，使用任务描述作为查询。")
            return [fallback_query]

        try:
            # 尝试将上下文解析为JSON列表
            queries = json.loads(context)
            if isinstance(queries, list) and all(isinstance(q, str) for q in queries):
                logger.info(f"成功从上下文中解析出 {len(queries)} 个搜索查询。")
                return queries
            else:
                logger.warning("上下文不是一个字符串列表，将整个上下文作为单个查询。")
                return [context]
        except json.JSONDecodeError:
            logger.warning("上下文不是有效的JSON，将整个上下文作为单个查询。")
            return [context]
