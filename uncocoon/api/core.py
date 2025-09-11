"""
为 FastAPI 服务提供核心业务逻辑。
"""

from uncocoon.agents.orchestrator import DeepSearchOrchestrator
from uncocoon.logger_config import logger
from uncocoon.storage.database import Database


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
        # 在API核心启动时，创建并持有一个总指挥官的单例
        self.orchestrator = DeepSearchOrchestrator()
        logger.info("APICore 初始化完成，DeepSearchOrchestrator 已准备就绪。")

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
                # 将生成的报告存入数据库，以便将来检索
                # 注意：当前 Agent 流程不返回源文章ID，因此我们传入一个空列表
                report_id = self.db.save_analysis_report(topic, report_content, [])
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
        return self.db.get_latest_high_importance_articles(n)
