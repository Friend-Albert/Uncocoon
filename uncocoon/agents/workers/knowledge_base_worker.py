"""
实现知识库专家 Worker。
"""

from typing import Any, AsyncIterable, Dict, List

from pydantic import Field

from uncocoon.agents.worker import Worker
from uncocoon.logger_config import logger
from uncocoon.models.events import BaseEvent, KnowledgeBaseResultEvent
from uncocoon.services.retriever import HybridRetriever
from uncocoon.state.global_state import GlobalState


class KnowledgeBaseWorker(Worker):
    """
    知识库专家（Knowledge Base Worker）。

    作为 HybridRetriever 的“操作员”，负责根据 Supervisor 的指令，
    从项目内部的知识库（LanceDB）中检索、排序、分级，并处理成干净的字典列表。
    """

    # 定义 Worker 的固定属性
    name: str = "knowledge_base_expert"
    instruction: str = "从内部存储的近期新闻文章中，检索与特定主题最相关的内容。这是进行深度分析前的首要信息源。"

    # --- 内部使用的服务实例 ---
    retriever: HybridRetriever = Field(exclude=True)

    async def astream(
        self, global_state: GlobalState, task_id: str, core_news=10, summary_news=40, **kwargs
    ) -> AsyncIterable[BaseEvent]:
        """
        执行检索、排序、分级和数据清理的核心方法。
        """
        planning = global_state.custom_state.planning
        task = planning.get_item(task_id)
        if not task:
            logger.error(f"在规划中未找到任务ID: {task_id}")
            return

        query = global_state.custom_state.root_task
        logger.info(f"知识库专家接收到任务: '{query}'")

        # 1. 扩大检索范围
        try:
            retrieved_articles = self.retriever.search(query, k=100, rerank_k=50)
            logger.info(retrieved_articles[0])
        except Exception as e:
            logger.error(f"知识库专家在执行检索时出错: {e}", exc_info=True)
            retrieved_articles = []

        if not retrieved_articles:
            task.result_summary = "未能找到相关文章。"
            planning.update_item(task_id, task)
            yield KnowledgeBaseResultEvent(documents=[])
            return

        # 2. 计算加权分并排序
        importance_weights = {"高": 5, "中": 2, "低": 1}
        for article in retrieved_articles:
            relevance = article.get("relevance_score", 0)
            importance_str = article.get("importance", "低")
            importance = importance_weights.get(importance_str, 1)
            article["final_score"] = relevance * importance

        sorted_articles = sorted(retrieved_articles, key=lambda x: x.get("final_score", 0), reverse=True)

        # 3. 分级并处理成干净的字典列表
        processed_documents: List[Dict[str, Any]] = []
        core_articles = sorted_articles[:core_news]
        background_articles = sorted_articles[core_news:summary_news]

        for article in core_articles:
            processed_documents.append(
                {
                    "published_at": article.get("published_time"),
                    "title": article.get("title", "无标题"),
                    "content": (article.get("content") or article.get("summary", ""))[:2000],
                }
            )

        for article in background_articles:
            processed_documents.append(
                {
                    "published_at": article.get("published_time"),
                    "title": article.get("title", "无标题"),
                    "content": article.get("summary", ""),  # 背景文章只使用摘要
                }
            )

        logger.info(f"处理了 {len(processed_documents)} 篇文章用于上下文构建。")

        # 4. 更新任务的简短摘要
        result_summary = f"检索并处理了 {len(processed_documents)} 篇文章。"
        task.result_summary = result_summary
        planning.update_item(task_id, task)

        # 5. 产生事件，传递处理后的干净字典列表
        yield KnowledgeBaseResultEvent(documents=processed_documents)
