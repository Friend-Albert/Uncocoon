# /Users/carpediem/project/Uncocoon/uncocoon/reporting.py
from typing import Any, Dict, List, Optional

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

    def generate_topic_report(self, topic: str) -> Optional[str]:
        """
        生成关于特定主题的综合分析报告，并将其存入数据库。
        """
        logger.info(f"开始为主题 '{topic}' 生成分析报告...")

        # 1. 检索 (Retrieve) - 使用新的HybridRetriever
        # k=20表示初筛召回20篇，rerank_k=5表示精选出5篇
        retrieved_articles = self.retriever.search(topic, k=20, rerank_k=5)

        if not retrieved_articles:
            logger.warning(f"未能找到与主题 '{topic}' 相关的文章。")
            return "未能找到与该主题相关的已分析文章。"

        logger.info(
            f"检索并重排后，选出 {len(retrieved_articles)} 篇文章用于生成报告。"
        )
        source_article_ids = [article["article_id"] for article in retrieved_articles]

        # 2. 增强 (Augment)
        # HybridRetriever返回的结果已经包含了summary和content，无需额外查询
        context_str = self._build_context_from_articles(retrieved_articles)

        # 3. 生成 (Generate)
        logger.info("正在调用LLM生成最终报告...")
        final_prompt = (
            f"用户查询的主题是: '{topic}'\n\n"
            f"请根据以下相关文章内容，生成一份综合分析报告:\n\n{context_str}"
        )

        try:
            response = self.processor.client.chat.completions.create(
                model=self.processor.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": self.report_generation_prompt,
                    },
                    {"role": "user", "content": final_prompt},
                ],
                temperature=0.7,
            )
            report = response.choices[0].message.content
            logger.info(f"成功为主题 '{topic}' 生成报告。")

            # 4. 存储 (Store)
            report_id = self.db.save_analysis_report(topic, report, source_article_ids)
            if report_id:
                logger.info(f"报告已成功存入数据库, ID: {report_id}")
            else:
                logger.error("无法将生成的报告存入数据库。")

            return report
        except Exception as e:
            logger.error(f"调用LLM生成报告时出错: {e}", exc_info=True)
            return None

    def _build_context_from_articles(self, articles: List[Dict[str, Any]]) -> str:
        """根据文章列表构建用于LLM的上下文。"""
        context_str = ""
        for article in articles:
            context_str += (
                f"""<article>\n<title>{article["summary"]}</title>\n"""
                f"""<summary>{article["summary"]}</summary>\n"""
            )
            content = article.get("content") or article["summary"]
            context_str += f"<content>{content}</content>\n</article>\n\n"
        return context_str
