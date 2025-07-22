# /Users/carpediem/project/Uncocoon/smartbrief/reporting.py
from typing import Optional

from smartbrief.database import Database
from smartbrief.llm_processor import LLMProcessor
from smartbrief.logger_config import logger
from smartbrief.vector_store import VectorStore


class Reporting:
    """
    负责生成关于特定主题的深度分析报告。
    这是执行RAG（检索增强生成）的核心模块。
    """

    def __init__(
        self, db: Database, vector_store: VectorStore, processor: LLMProcessor
    ):
        """
        初始化 Reporting 实例。
        """
        self.db = db
        self.vector_store = vector_store
        self.processor = processor
        self.report_generation_prompt = self._load_prompt(
            "system_prompt_report_generation.txt"
        )

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示词。"""
        import os

        prompt_path = os.path.join(
            os.path.dirname(__file__), "prompts", file_name
        )
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            logger.error(f"报告生成提示词文件未找到: {prompt_path}")
            return (
                "You are a helpful assistant. "
                "Please summarize the following content."
            )

    def generate_topic_report(
        self, topic: str, n_articles: int = 5
    ) -> Optional[str]:
        """
        生成关于特定主题的综合分析报告，并将其存入数据库。
        """
        logger.info(f"开始为主题 '{topic}' 生成分析报告...")

        # 1. 检索 (Retrieve)
        similar_article_ids = self.vector_store.query_similar_articles(
            query_text=topic, n_results=n_articles
        )
        if not similar_article_ids:
            logger.warning(f"未能找到与主题 '{topic}' 相关的文章。")
            return "未能找到与该主题相关的已分析文章。"

        # 2. 增强 (Augment)
        articles_with_content = self.db.get_articles_with_content(
            similar_article_ids
        )
        if not articles_with_content:
            logger.error("无法从数据库中获取文章内容，即使已找到相关ID。")
            return None

        context_str = ""
        for article in articles_with_content:
            context_str += (
                f'''<article>\n<title>{article["title"]}</title>\n'''
                f'''<summary>{article["summary"]}</summary>\n'''
            )
            content = article.get("full_content") or article["summary"]
            context_str += f"<content>{content}</content>\n</article>\n\n"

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
            report_id = self.db.save_analysis_report(
                topic, report, similar_article_ids
            )
            if report_id:
                logger.info(f"报告已成功存入数据库, ID: {report_id}")
            else:
                logger.error("无法将生成的报告存入数据库。")

            return report
        except Exception as e:
            logger.error(f"调用LLM生成报告时出错: {e}")
            return None
