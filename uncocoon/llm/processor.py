# /Users/carpediem/project/Uncocoon/smartbrief/llm_processor.py

from typing import Any, Dict, List, Optional, Tuple

from uncocoon.llm.client import CoreLLMClient
from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.llm.workflows.article_agent import ArticleAgent
from uncocoon.llm.workflows.briefing_agent import BriefingAgent
from uncocoon.llm.workflows.content_fetcher import ContentFetcher
from uncocoon.llm.workflows.trend_agent import TrendAgent

# 导入共享的 logger


class LLMProcessor:
    """
    协调所有与大语言模型 (LLM) 相关的交互。
    作为服务外观（Facade），将具体任务委托给专门的Agent或Service。
    """

    def __init__(self, initial_stats: Optional[Dict[str, Any]] = None):
        """
        初始化 LLMProcessor 实例。
        """
        # 初始化统计信息
        if initial_stats:
            self.total_usage = initial_stats["total_usage"]
            self.article_stats = initial_stats["article_stats"]
        else:
            self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
            self.article_stats = {"ignore": 0, "low": 0, "medium": 0, "high": 0}

        # 初始化 LLM 客户端
        self.llm_client = CoreLLMClient()
        self.langchain_llm_client = LangChainLLMClient()

        # 初始化服务和Agent
        self.content_fetcher = ContentFetcher()
        self.article_agent = ArticleAgent(
            llm_client=self.langchain_llm_client,
            content_fetcher=self.content_fetcher,
        )
        self.briefing_agent = BriefingAgent(llm_client=self.langchain_llm_client)
        self.trend_agent = TrendAgent(llm_client=self.langchain_llm_client)

    def process_single_article(
        self, article: Dict[str, Any]
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]], Optional[str], Optional[str]]:
        """
        将单篇文章的处理委托给 ArticleAgent，并负责更新统计数据。
        """
        # 调用 ArticleAgent 处理文章
        (
            final_result,
            usage,
            full_content,
            importance_string,
        ) = self.article_agent.process_article(article)

        # 更新统计数据
        if usage:
            self.total_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
            self.total_usage["completion_tokens"] += usage.get("completion_tokens", 0)

        if importance_string and importance_string in self.article_stats:
            self.article_stats[importance_string] += 1

        # 返回与原始接口一致的结果
        return final_result, usage, full_content, importance_string

    def get_embedding(self, text: str) -> Optional[List[float]]:
        """
        为给定文本生成 embedding 向量。
        """
        embeddings = self.get_embeddings([text])
        return embeddings[0] if embeddings else None

    def get_embeddings(self, texts: List[str]) -> Optional[List[List[float]]]:
        """
        将 embedding 生成任务委托给 CoreLLMClient。
        """
        return self.langchain_llm_client.embedding_completion(texts)

    def generate_briefing_analysis(
        self,
        articles: List[Dict[str, Any]],
        override_stage1_prompt: Optional[str] = None,
        override_stage2_prompt: Optional[str] = None,
        override_stage3_prompt: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        将简报生成委托给 BriefingAgent，并负责更新统计数据。
        """
        final_report, usage = self.briefing_agent.generate_analysis(
            articles,
            override_stage1_prompt,
            override_stage2_prompt,
            override_stage3_prompt,
        )

        if usage:
            self.total_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
            self.total_usage["completion_tokens"] += usage.get("completion_tokens", 0)

        return final_report

    def get_trend_analysis_for_cluster(self, cluster_entities: List[str]) -> Optional[Dict[str, Any]]:
        """
        将趋势分析委托给 TrendAgent。
        """
        return self.trend_agent.get_trend_analysis_for_cluster(cluster_entities)

    def is_cluster_coherent(self, cluster_entities: List[str]) -> Tuple[bool, str]:
        """
        将簇的连贯性检查委托给 TrendAgent。
        """
        return self.trend_agent.is_cluster_coherent(cluster_entities)

    def get_stat(self):
        return self.total_usage, self.article_stats

    def reset_stat(self):
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.article_stats = {"ignore": 0, "low": 0, "medium": 0, "high": 0}
