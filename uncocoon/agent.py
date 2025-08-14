# /Users/carpediem/project/Uncocoon/smartbrief/agent.py

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from uncocoon.config import get_config_manager
from uncocoon.core import SmartBriefCore  # 导入 SmartBriefCore
from uncocoon.logger_config import logger


class SmartBriefScheduler:
    """
    SmartBrief 的调度器，负责安排和运行定时任务。
    """

    def __init__(self):
        logger.info("正在初始化 SmartBrief 调度器...")
        self.core = SmartBriefCore()  # 实例化核心业务逻辑类
        self.scheduler = BlockingScheduler(timezone="Asia/Shanghai")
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

    def _schedule_jobs(self):
        """
        根据当前配置清除并重新向调度程序添加所有作业。
        """
        config_manager_instance = get_config_manager()
        fetch_interval = config_manager_instance.get("scheduler", {}).get(
            "fetch_interval_minutes", 60
        )
        self.scheduler.add_job(
            self.process_new_articles_task,
            "interval",
            minutes=fetch_interval,
            id="process_new_articles",
        )

        briefing_times = config_manager_instance.get("scheduler", {}).get(
            "briefing_times", ["08:00", "18:00"]
        )
        for i, b_time in enumerate(briefing_times):
            hour, minute = b_time.split(":")
            self.scheduler.add_job(
                self.run_scheduled_briefing_cycle,
                CronTrigger(hour=int(hour), minute=int(minute)),
                id=f"generate_briefing_{i}",
            )

        log_interval = config_manager_instance.get("scheduler", {}).get(
            "log_interval_minutes", 10
        )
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

        logger.info("所有作业已根据当前配置重新加载。")

    def _reload_config_and_reschedule_task(self):
        """
        定期重新加载配置，并在文件更改时重新安排作业。
        """
        config_manager = get_config_manager()
        if config_manager.reload_if_changed():
            logger.info("检测到配置更改，正在重新加载所有计划作业...")
            for job in self.scheduler.get_jobs():
                if job.id != "reload_config":
                    job.remove()
            self._schedule_jobs()

    def run(self):
        """
        启动调度器、安排作业并运行主循环。
        """
        logger.info("SmartBrief 调度器正在启动。")

        # Schedule the core tasks
        self._schedule_jobs()

        # Schedule the config reloader
        self.scheduler.add_job(
            self._reload_config_and_reschedule_task,
            "interval",
            minutes=1,
            id="reload_config",
        )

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
