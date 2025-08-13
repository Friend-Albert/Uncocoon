# /Users/carpediem/project/Uncocoon/uncocoon/reporting.py
from typing import Any, Dict, List

from uncocoon.database import Database
from uncocoon.llm_processor import LLMProcessor
from uncocoon.logger_config import logger
from uncocoon.retriever import HybridRetriever


class Reporting:
    """
    负责生成关于特定主题的深度分析报告。
    这是执行RAG（检索增强生成）的核心模块。
    """

    def __init__(
        self, db: Database, retriever: HybridRetriever, processor: LLMProcessor
    ):
        """
        初始化 Reporting 实例。
        """
        self.db = db
        self.retriever = retriever
        self.processor = processor
        self.report_generation_prompt = self._load_prompt(
            "system_prompt_report_generation.txt"
        )

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示词。"""
        import os

        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", file_name)
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            logger.error(f"报告生成提示词文件未找到: {prompt_path}")
            return (
                "You are a helpful assistant. Please summarize the following content."
            )

    def generate_topic_report(self, topic: str, core_news=10, summary_news=50):
        """
        生成关于特定主题的综合分析报告，并将其存入数据库。
        V2版本：采用分级上下文和混合重要性排序。
        """
        logger.info(f"开始为主题 '{topic}' 生成分析报告 (V2)...")

        # 1. 扩大检索范围，获取高质量的候选文章
        retrieved_articles = self.retriever.search(topic, k=100, rerank_k=50)

        # 2. 质量门禁：过滤掉相关性过低的文章
        RELEVANCE_THRESHOLD = 0.7
        qualified_articles = [
            article
            for article in retrieved_articles
            if article.get("relevance_score", 0) >= RELEVANCE_THRESHOLD
        ]
        if not qualified_articles:
            logger.warning(
                f"未能找到与主题 '{topic}' 高度相关的文章"
                f"（阈值 > {RELEVANCE_THRESHOLD}）。"
            )
            return (
                f"未能找到与该主题高度相关的已分析文章"
                f"（阈值 > {RELEVANCE_THRESHOLD}）。"
            )

        logger.info(
            f"找到 {len(qualified_articles)} 篇相关性高于 "
            f"{RELEVANCE_THRESHOLD} 的文章。"
        )

        # 3. 计算加权分并排序
        importance_weights = {"高": 5, "中": 2, "低": 1}
        for article in qualified_articles:
            relevance = article.get("relevance_score", 0)
            # 假设 'importance' 字段在文章数据中，如果不存在则默认为'中'
            importance_str = article.get("importance", "低")
            importance = importance_weights.get(importance_str, 1)
            article["final_score"] = relevance * importance

        sorted_articles = sorted(
            qualified_articles, key=lambda x: x.get("final_score", 0), reverse=True
        )

        # 4. 分级构建上下文
        core_articles = sorted_articles[:core_news]
        background_articles = sorted_articles[core_news:summary_news]

        context_str = self._build_tiered_context(core_articles, background_articles)

        # 如果没有任何文章被选中（例如，排序或切片后为空），则提前退出
        if not context_str:
            logger.warning(f"未能为主题 '{topic}' 构建有效的上下文。")
            return "未能构建有效的报告上下文。"

        # 5. 生成 (Generate)
        logger.info("正在调用LLM生成最终报告...")
        final_prompt = (
            f"用户查询的主题是: '{topic}'\n\n"
            f"请根据以下核心文章的全文和背景文章的摘要，生成一份综合分析报告:\n\n{context_str}"
        )

        try:
            response = self.processor.client.chat.completions.create(
                model=self.processor.model_name,
                messages=[
                    {"role": "system", "content": self.report_generation_prompt},
                    {"role": "user", "content": final_prompt},
                ],
                temperature=0.7,
            )
            report = response.choices[0].message.content
            logger.info(f"成功为主题 '{topic}' 生成报告。")

            # 6. 存储 (Store)
            # 合并所有引用文章的ID
            source_article_ids = [a["article_id"] for a in core_articles] + [
                a["article_id"] for a in background_articles
            ]
            report_id = self.db.save_analysis_report(topic, report, source_article_ids)
            if report_id:
                logger.info(f"报告已成功存入数据库, ID: {report_id}")
            else:
                logger.error("无法将生成的报告存入数据库。")

            return report
        except Exception as e:
            logger.error(f"调用LLM生成报告时出错: {e}", exc_info=True)
            return None

    def _build_tiered_context(
        self,
        core_articles: List[Dict[str, Any]],
        background_articles: List[Dict[str, Any]],
    ) -> str:
        """根据核心文章（全文）和背景文章（摘要）构建分层上下文。"""
        context_str = ""

        if core_articles:
            context_str += "--- 核心文章 (全文) ---\n"
            for article in core_articles:
                title = article.get("summary", "无标题")  # 假设summary是标题
                content = (article.get("content") or article.get("summary", ""))[:2000]
                context_str += f"<article>\n<title>{title}</title>\n"
                context_str += f"<content>{content}</content>\n</article>\n\n"

        if background_articles:
            context_str += "--- 背景文章 (摘要) ---\n"
            for article in background_articles:
                title = article.get("summary", "无标题")
                summary = article.get("summary", "")  # 背景文章只用summary
                context_str += f"<article>\n<title>{title}</title>\n"
                context_str += f"<summary>{summary}</summary>\n</article>\n\n"

        return context_str
