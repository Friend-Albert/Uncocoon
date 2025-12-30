# /Users/carpediem/project/Uncocoon/smartbrief/agent.py

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from uncocoon.config import get_config_manager
from uncocoon.core import SmartBriefCore  # 导入 SmartBriefCore
from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.logger_config import logger
from uncocoon.memory.manager import MemoryManager
from uncocoon.memory.store import MemoryStore


class SmartBriefScheduler:
    """
    SmartBrief 的调度器，负责安排和运行定时任务。
    """

    def __init__(self):
        logger.info("正在初始化 SmartBrief 调度器...")
        self.core = SmartBriefCore()  # 实例化核心业务逻辑类
        self.scheduler = BlockingScheduler(timezone="Asia/Shanghai")
        # 记忆管理器（聚类/升档/清理）
        self.memory_manager = MemoryManager(store=MemoryStore(), llm_client=LangChainLLMClient())
        logger.info("调度器和核心业务模块已初始化。")

    def process_new_articles_task(self):
        """
        获取、处理、存储和向量化新文章的主要任务。
        """
        self.core.process_new_articles_task()

    def run_scheduled_briefing_cycle(self):
        """
        执行完整的定时简报任务周期。
        """
        self.core.run_scheduled_briefing_cycle()

    def log_db_stats_task(self):
        """记录当前数据库统计信息。"""
        self.core.log_db_stats_task()

    def run_cleanup_tasks(self):
        """Wrapper method to call the core logic for running all cleanup tasks."""
        logger.info("Agent: 触发核心层的数据清理任务。")
        self.core.run_cleanup_tasks()

    def delete_old_dedup_links_task(self):
        """
        从去重数据库中删除旧链接。
        """
        self.core.delete_old_dedup_links_task()

    def apply_trend_decay_task(self):
        """
        对所有行业的趋势分数应用时间衰减。
        """
        self.core.apply_trend_decay_task()

    def run_orphan_clustering_task(self):
        """定期的、独立的孤儿实体聚类任务。"""
        self.core.run_orphan_clustering_task()

    def run_memory_task(self):
        """每天执行一次记忆聚类/升档/清理。"""
        self.memory_manager.run_daily()

    def run_flywheel_task(self):
        """执行数据飞轮收集任务（默认100篇文章）。"""
        logger.info("Agent: 触发数据飞轮收集任务。")

        import subprocess
        import sys

        try:
            # 使用 subprocess 调用 run_flywheel.py
            result = subprocess.run(
                [sys.executable, "run_flywheel.py", "--articles", "100"],
                capture_output=True,
                text=True,
                timeout=21600,  # 6小时超时
            )

            if result.returncode == 0:
                logger.info("数据飞轮收集任务完成")
                if result.stdout:
                    logger.info(f"输出: {result.stdout}")
            else:
                logger.error(f"数据飞轮收集任务失败，返回码: {result.returncode}")
                if result.stderr:
                    logger.error(f"错误: {result.stderr}")

        except subprocess.TimeoutExpired:
            logger.error("数据飞轮收集任务超时（6小时）")
        except Exception as e:
            logger.error(f"数据飞轮收集任务异常: {e}", exc_info=True)

    def _schedule_jobs(self):
        """
        根据当前配置清除并重新向调度程序添加所有作业。
        """
        config_manager_instance = get_config_manager()
        fetch_interval = config_manager_instance.get("scheduler", {}).get("fetch_interval_minutes", 60)
        self.scheduler.add_job(
            self.process_new_articles_task,
            "interval",
            minutes=fetch_interval,
            id="process_new_articles",
        )

        briefing_times = config_manager_instance.get("scheduler", {}).get("briefing_times", ["08:00", "18:00"])
        for i, b_time in enumerate(briefing_times):
            hour, minute = b_time.split(":")
            self.scheduler.add_job(
                self.run_scheduled_briefing_cycle,
                CronTrigger(hour=int(hour), minute=int(minute)),
                id=f"generate_briefing_{i}",
            )

        log_interval = config_manager_instance.get("scheduler", {}).get("log_interval_minutes", 10)
        self.scheduler.add_job(
            self.log_db_stats_task,
            "interval",
            minutes=log_interval,
            id="log_db_stats",
        )
        self.scheduler.add_job(
            self.run_cleanup_tasks,
            CronTrigger(hour=3, minute=0),  # 和其他维护任务时间保持一致
            id="cleanup_tasks",
            replace_existing=True,
        )
        self.scheduler.add_job(
            self.run_flywheel_task,
            CronTrigger(hour=3, minute=0),  # 与清理任务同时执行
            id="flywheel_task",
            replace_existing=True,
        )
        self.scheduler.add_job(
            self.delete_old_dedup_links_task,
            CronTrigger(hour=7, minute=5),
            id="delete_old_dedup_links",
        )

        self.scheduler.add_job(
            self.apply_trend_decay_task,
            CronTrigger(hour=3, minute=0),  # 每天凌晨3点执行
            id="apply_trend_decay",
        )

        # 新增：调度孤儿实体聚类任务
        self.scheduler.add_job(
            self.run_orphan_clustering_task,
            CronTrigger(hour=5, minute=0),
            id="orphan_clustering_task",
        )
        self.scheduler.add_job(
            self.run_memory_task,
            CronTrigger(hour=0, minute=0),
            id="memory_task",
            replace_existing=True,
        )

        logger.info("所有作业已根据当前配置完成调度。")

    def run(self):
        """
        启动调度器、安排作业并运行主循环。
        """
        logger.info("SmartBrief 调度器正在启动。")

        # Schedule the core tasks
        self._schedule_jobs()

        logger.info("调度器已配置。")

        try:
            # Run the main task once immediately on startup
            self.process_new_articles_task()
            self.log_db_stats_task()

            logger.info("SmartBrief 调度器已启动。等待计划作业...")
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("SmartBrief 调度器正在关闭。")
        finally:
            if self.scheduler.running:
                if hasattr(self.core, "trend_analyzer"):
                    self.core.trend_analyzer.shutdown()
                logger.info("正在关闭调度器...")
                self.scheduler.shutdown()
