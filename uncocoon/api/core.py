"""
为 FastAPI 服务提供核心业务逻辑。
"""

from datetime import datetime

from uncocoon.agents.orchestrator import DeepSearchOrchestrator
from uncocoon.logger_config import logger
from uncocoon.repositories.factory import RepositoryFactory
from uncocoon.repositories.models import Briefing, Importance
from uncocoon.storage.database import Database
from uncocoon.storage.langchain_vector_store import LangChainVectorStore


class APICore:
    """
    一个专为API服务设计的核心类。

    这个类在启动时会初始化并持有一个 DeepSearchOrchestrator 实例，
    负责处理所有与 Agent 相关的业务逻辑。
    """

    def __init__(self):
        """
        初始化APICore的依赖项。
        """
        self.db = Database()

        # 创建仓储实例
        self.repositories = RepositoryFactory.create_all_repositories(self.db)
        self.article_repo = self.repositories["article"]
        self.briefing_repo = self.repositories["briefing"]
        self.trend_repo = self.repositories["trend"]

        try:
            self.vector_store = LangChainVectorStore()
        except Exception as e:
            self.vector_store = None
            logger.error("初始化向量存储失败，相关 API 将不可用: %s", e, exc_info=True)

        # 在API核心启动时，创建并持有一个总指挥官的单例
        self.orchestrator = DeepSearchOrchestrator()
        logger.info("APICore 初始化完成，DeepSearchOrchestrator 已准备就绪。")

    def get_report_by_id(self, report_id: int):
        """根据ID获取单个报告。"""
        briefing = self.briefing_repo.get_briefing_by_id(report_id)
        if briefing:
            # 转换为API期望的格式
            return {
                "id": briefing.id,
                "topic": briefing.topic,
                "report_content": briefing.content,
                "created_at": briefing.generation_date,
            }
        return None

    def get_latest_report(self):
        """获取最新的报告。"""
        briefing = self.briefing_repo.get_latest_briefing()
        if briefing:
            return {
                "id": briefing.id,
                "topic": briefing.topic,
                "report_content": briefing.content,
                "created_at": briefing.generation_date,
            }
        return None

    def get_report_by_topic(self, topic: str):
        """根据其精确主题查找报告。"""
        briefing = self.briefing_repo.get_briefing_by_topic(topic)
        if briefing:
            return {
                "id": briefing.id,
                "topic": briefing.topic,
                "report_content": briefing.content,
                "created_at": briefing.generation_date,
            }
        return None

    def check_for_recent_report(self, topic: str):
        """检查近期是否已存在关于该主题的报告。"""
        briefing = self.briefing_repo.get_briefing_by_topic(topic)
        if briefing:
            # 简化实现：如果存在报告就返回，实际应用中可以添加时间检查
            return {
                "id": briefing.id,
                "topic": briefing.topic,
                "report_content": briefing.content,
                "created_at": briefing.generation_date,
            }
        return None

    async def generate_report_for_topic(self, topic: str):
        """
        根据给定主题，启动 Agent 团队在后台生成一份深度分析报告并存入数据库。

        Args:
            topic: 用户输入的研究主题。
        """
        logger.info(f"--- [后台任务开始] 为主题 '{topic}' 生成报告 ---")
        try:
            # 直接调用 orchestrator 的 run 方法，等待最终结果
            report_content = await self.orchestrator.run(topic)

            if report_content:
                # 创建简报对象并保存
                briefing = Briefing(content=report_content, topic=topic, title=topic, generation_date=datetime.now())
                report_id = self.briefing_repo.save_briefing(briefing)
                if report_id:
                    logger.info(f"报告已成功存入数据库, ID: {report_id}")
                else:
                    logger.error("无法将生成的报告存入数据库。")
            else:
                logger.warning(f"Orchestrator 为主题 '{topic}' 返回了空报告，不进行存储。")

        except Exception as e:
            logger.error(f"为主题 '{topic}' 生成报告的后台任务发生严重错误: {e}", exc_info=True)
        finally:
            logger.info(f"--- [后台任务结束] 主题: '{topic}' ---")

    def get_high_importance_news(self, n: int = 10):
        """
        获取最近n条重要性为高的新闻。
        """
        # 使用文章仓储获取高重要性文章
        articles = self.article_repo.get_articles_by_importance(Importance.HIGH, limit=n)
        # 转换为字典格式
        return [
            {
                "title": article.title,
                "summary": article.summary,
                "link": article.link,
                "published_time": article.published_time,
                "importance": article.importance.value,
            }
            for article in articles
        ]
