# /Users/carpediem/project/Uncocoon/smartbrief/agent.py

from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from smartbrief.config import config_manager

# Import all the modules we've created
from smartbrief.data_fetcher import DataFetcher
from smartbrief.database import Database
from smartbrief.deduplication_db import DeduplicationDB
from smartbrief.llm_processor import LLMConnectionError, LLMProcessor

# Import the shared logger
from smartbrief.logger_config import logger
from smartbrief.notifier import Notifier
from smartbrief.vector_store import VectorStore


class CostEstimator:
    """计算LLM操作的成本。"""
    def calculate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        costs = config_manager.get("costs", {})
        llm_config = config_manager.get("text_model", {})
        model = llm_config.get("model_name")

        if not model or model not in costs:
            return 0.0

        model_costs = costs[model]
        prompt_cost = (prompt_tokens / 1_000_000) * model_costs.get(
            "prompt_cost", 0
        )
        completion_cost = (completion_tokens / 1_000_000) * model_costs.get(
            "completion_cost", 0
        )
        return prompt_cost + completion_cost


class SmartBriefAgent:
    """
    SmartBrief的核心代理，处理从抓取到通知的所有任务。
    """

    def __init__(self):
        logger.info("正在初始化 SmartBrief 代理...")
        self.db = Database()
        self.dedup_db = DeduplicationDB()
        self.fetcher = DataFetcher(self.dedup_db)
        self.processor = LLMProcessor()
        self.vector_store = VectorStore()
        self.notifier = Notifier()
        self.cost_estimator = CostEstimator()
        self.scheduler = BlockingScheduler(timezone="Asia/Shanghai")
        logger.info("所有模块已初始化。")

    def process_new_articles_task(self):
        """
        获取、处理、存储和向量化新文章的主要任务。
        """
        logger.info("--- [任务开始] 获取、处理和向量化新文章 ---")
        new_articles = self.fetcher.get_new_articles()
        if not new_articles:
            logger.info("未发现新文章。")
            logger.info("--- [任务结束] ---")
            return

        processed_in_this_run = 0
        for article in new_articles:
            try:
                (
                    llm_result,
                    usage_data,
                    full_content,
                ) = self.processor.process_single_article(article)
                self.dedup_db.add_link(article["link"])

                if usage_data:
                    self.db.save_usage_stats(
                        "article_processing",
                        usage_data.get("prompt_tokens", 0),
                        usage_data.get("completion_tokens", 0),
                    )

                if llm_result:
                    total_tokens = usage_data.get(
                        "prompt_tokens", 0
                    ) + usage_data.get("completion_tokens", 0)
                    article_id = self.db.save_processed_article(
                        article, llm_result, usage_data, full_content
                    )

                    if article_id:
                        processed_in_this_run += 1
                        logger.info(
                            f"已处理文章: {article['title']}-"
                            f"{llm_result.get('importance')}-"
                            f"{total_tokens} tokens-LanceDB_ID{article_id}"
                        )

                        summary_for_embedding = llm_result.get("summary")
                        if summary_for_embedding:
                            self.vector_store.add_article(
                                article_id, summary_for_embedding
                            )
                    else:
                        logger.warning(
                            f"文章保存失败: {article['title']}-"
                            f"{llm_result.get('importance')}-"
                            f"{total_tokens} tokens"
                        )

            except LLMConnectionError as e:
                logger.error(
                    f"LLM连接错误，跳过文章: {article['title']} - {e}"
                )
                continue
            except Exception as e:
                logger.error(
                    f"处理文章时发生未知错误: {article['title']} - {e}",
                    exc_info=True,
                )
                continue

        if processed_in_this_run > 0:
            logger.info(f"已处理并保存 {processed_in_this_run} 篇新文章。")

        _, processed_article = self.processor.get_stat()
        logger.info(f"本周期总共分析文章数: {processed_article}")
        logger.info("--- [任务结束] ---")

    def generate_and_send_briefing_task(self):
        """
        生成并发送预定简报的任务。
        """
        logger.info("--- [任务开始] 检查 RSS 更新并生成定时简报 ---")
        self.process_new_articles_task()

        articles_for_briefing = self.db.get_unsent_articles_for_briefing()
        if not articles_for_briefing:
            logger.info("没有新文章可发送，跳过简报。")
            logger.info("--- [任务结束] ---")
            return

        logger.info(f"正在为 {len(articles_for_briefing)} 篇文章生成宏观分析...")
        analysis = self.processor.generate_briefing_analysis(
            articles_for_briefing
        )
        usage_data, processed_article_counts = self.processor.get_stat()

        if analysis:
            importance_score = (
                processed_article_counts.get("high", 0) * 5
                + processed_article_counts.get("medium", 0) * 2
                + processed_article_counts.get("low", 0) * 1
            )

            briefing_data_for_persistence = {
                "generation_date": datetime.now().isoformat(),
                "importance_score": importance_score,
                "token_usage": usage_data,
                "briefing": analysis,
            }

            try:
                self.vector_store.add_briefing(briefing_data_for_persistence)
            except Exception as e:
                logger.error(
                    f"无法将简报持久化到 LanceDB: {e}", exc_info=True
                )

            briefing_cost = self.cost_estimator.calculate_cost(
                usage_data["prompt_tokens"],
                usage_data["completion_tokens"],
            )
            important_5 = self.db.get_top_important_unsent_articles()

            is_success = self.notifier.send_scheduled_briefing(
                analysis,
                important_5,
                usage_data,
                briefing_cost,
                processed_article_counts,
                importance_score,
            )

            if is_success:
                for article in articles_for_briefing:
                    self.db.mark_article_as_sent(article["id"], "briefing")
                logger.info("简报已发送，数据库状态已更新。")
                self.processor.reset_stat()
            else:
                logger.error("发送简报失败，将在下次重试。")
        else:
            logger.error("生成简报分析失败。")
        logger.info("--- [任务结束] ---")

    def log_db_stats_task(self):
        """记录当前数据库统计信息。"""
        logger.info("--- [任务开始] 记录数据库统计信息 ---")
        stats = self.db.get_article_stats()
        logger.info(
            f"数据库统计: 总数: {stats['total_articles']}, "
            f"已发送: {stats['sent_articles']}, "
            f"未发送: {stats['unsent_articles']}"
        )
        logger.info("--- [任务结束] ---")

    def delete_old_articles_task(self):
        """删除超过配置天数的旧文章。"""
        retention_days = config_manager.get(
            "database", {}
        ).get("retention_days", 90)
        logger.info(f"--- [任务开始] 删除 {retention_days} 天前的旧文章 ---")
        self.db.delete_old_articles(retention_days)
        logger.info("--- [任务结束] ---")

    def delete_old_dedup_links_task(self):
        """从去重数据库中删除旧链接。"""
        retention_days = config_manager.get(
            "deduplication_db", {}
        ).get("retention_days", 7)
        logger.info(f"--- [任务开始] 删除 {retention_days} 天前的旧去重链接 ---")
        self.dedup_db.delete_old_links(retention_days)
        logger.info("--- [任务结束] ---")

    def _schedule_jobs(self):
        """
        根据当前配置清除并重新向调度程序添加所有作业。
        """
        fetch_interval = config_manager.get("scheduler", {}).get(
            "fetch_interval_minutes", 60
        )
        self.scheduler.add_job(
            self.process_new_articles_task,
            "interval",
            minutes=fetch_interval,
            id="process_new_articles",
        )

        briefing_times = config_manager.get("scheduler", {}).get(
            "briefing_times", ["08:00", "18:00"]
        )
        for i, b_time in enumerate(briefing_times):
            hour, minute = b_time.split(":")
            self.scheduler.add_job(
                self.generate_and_send_briefing_task,
                CronTrigger(hour=int(hour), minute=int(minute)),
                id=f"generate_briefing_{i}",
            )

        log_interval = config_manager.get("scheduler", {}).get(
            "log_interval_minutes", 10
        )
        self.scheduler.add_job(
            self.log_db_stats_task,
            "interval",
            minutes=log_interval,
            id="log_db_stats",
        )
        self.scheduler.add_job(
            self.delete_old_articles_task,
            CronTrigger(hour=7, minute=0),
            id="delete_old_articles",
        )
        self.scheduler.add_job(
            self.delete_old_dedup_links_task,
            CronTrigger(hour=7, minute=5),
            id="delete_old_dedup_links",
        )

        logger.info("所有作业已根据当前配置重新加载。")

    def _reload_config_and_reschedule_task(self):
        """
        定期重新加载配置，并在文件更改时重新安排作业。
        """
        if config_manager.reload_if_changed():
            logger.info("检测到配置更改，正在重新加载所有计划作业...")
            for job in self.scheduler.get_jobs():
                if job.id != "reload_config":
                    job.remove()
            self._schedule_jobs()

    def run(self):
        """
        启动代理、安排作业并运行主循环。
        """
        logger.info("SmartBrief 代理正在启动。")

        # Schedule the core tasks
        self._schedule_jobs()

        # Schedule the config reloader
        self.scheduler.add_job(
            self._reload_config_and_reschedule_task,
            'interval',
            minutes=1,
            id="reload_config"
        )

        logger.info("调度器已配置。")

        try:
            # Run the main task once immediately on startup
            self.process_new_articles_task()
            self.log_db_stats_task()

            logger.info("SmartBrief 代理已启动。等待计划作业...")
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("SmartBrief 代理正在关闭。")
        finally:
            if self.scheduler.running:
                logger.info("正在关闭调度器...")
                self.scheduler.shutdown()
