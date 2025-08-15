# uncocoon/api/core.py
from uncocoon.database import Database
from uncocoon.llm_processor import LLMProcessor
from uncocoon.logger_config import logger
from uncocoon.reporting import Reporting
from uncocoon.retriever import HybridRetriever
from uncocoon.vector_store import VectorStore


class APICore:
    """
    一个专为API服务设计的轻量级核心类。

    这个类只包含响应API请求所必需的最小化组件集，
    以确保API服务进程的低内存占用和高效率。
    它移除了后台任务处理相关的重型组件，如DataFetcher和Notifier。
    """

    def __init__(self):
        """
        初始化APICore的最小依赖项。
        """
        # 数据库和向量存储是API查询的基础
        self.db = Database()
        self.vector_store = VectorStore()

        # 为了支持报告生成，我们需要Retriever和Reporting模块。
        # LLMProcessor是Reporting模块的依赖项，因此也需要实例化。
        # 注意：这里的LLMProcessor实例将仅在按需生成报告时使用。
        self.retriever = HybridRetriever(vector_store=self.vector_store)
        self.processor = LLMProcessor()
        self.reporting = Reporting(self.db, self.retriever, self.processor)

        logger.info("APICore 初始化完成，包含 Database, VectorStore, 和 Reporting。")

    def get_report_by_id(self, report_id: int):
        """根据ID获取单个报告。"""
        return self.db.get_analysis_report_by_id(report_id)

    def get_latest_report(self):
        """获取最新的报告。"""
        return self.db.get_latest_analysis_report()

    def get_report_by_topic(self, topic: str):
        """根据其精确主题查找报告。"""
        return self.db.get_report_by_topic(topic)

    def check_for_recent_report(self, topic: str):
        """检查近期是否已存在关于该主题的报告。"""
        return self.db.find_recent_report_by_topic(topic)

    def generate_report_for_topic(self, topic: str):
        """
        根据给定主题生成报告。
        这是对reporting模块功能的直接封装，以供API调用。
        """
        logger.info(f"--- [API任务开始] 为主题 '{topic}' 生成报告 ---")
        try:
            report_content = self.reporting.generate_topic_report(topic)
            if report_content:
                logger.info(f"成功为主题 '{topic}' 生成并存储报告。")
            else:
                logger.error(f"为主题 '{topic}' 生成报告失败。")
        except Exception as e:
            logger.error(f"生成报告任务发生严重错误: {e}", exc_info=True)
        finally:
            logger.info(f"--- [API任务结束] 为主题 '{topic}' 的报告生成 ---")

    def get_high_importance_news(self, n: int = 10):
        """
        获取最近n条重要性为高的新闻。
        """
        return self.db.get_latest_high_importance_articles(n)
