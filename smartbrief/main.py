import sys
from typing import Dict, Any
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

# Import the shared logger
from smartbrief.logger_config import logger

# Import all the modules we've created
from smartbrief.data_fetcher import DataFetcher
from smartbrief.database import Database
from smartbrief.deduplication_db import DeduplicationDB
from smartbrief.llm_processor import LLMProcessor, LLMConnectionError
from smartbrief.notifier import Notifier
from smartbrief.config import config_manager # Import the global config manager

# --- Global State ---
# This dictionary will hold the counts of articles processed since the last briefing,
# categorized by importance. It's a simple in-memory solution that resets on restart.
processed_article_counts = {
    "高": 0,
    "中": 0,
    "低": 0,
    "不重要": 0
}


# --- Cost Estimator ---
class CostEstimator:
    def calculate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        costs = config_manager.get("costs", {})
        openai_config = config_manager.get("openai", {})
        model = openai_config.get("model")

        if not model or model not in costs:
            return 0.0
        
        model_costs = costs[model]
        prompt_cost = (prompt_tokens / 1_000_000) * model_costs.get("prompt_cost", 0)
        completion_cost = (completion_tokens / 1_000_000) * model_costs.get("completion_cost", 0)
        return prompt_cost + completion_cost

# --- Startup Verification ---
def run_startup_checks(fetcher: DataFetcher):
    """
    Performs startup checks to ensure all external services are available.
    If RSS feeds are problematic, they are removed from the current session.
    """
    logger.info("--- [启动检查开始] ---")
    
    # 1. Check RSS Feeds and update the fetcher's list for this session
    successful_feeds, failed_feeds = fetcher.check_feeds()

    if failed_feeds:
        logger.warning(f"发现 {len(failed_feeds)} 个有问题的 RSS 源。它们将在此次运行中被忽略。")
        for feed in failed_feeds:
            logger.warning(f"  - 已忽略: {feed}")
        # Overwrite the fetcher's session feed list with only the successful ones
        fetcher.session_rss_feeds = successful_feeds

    if not successful_feeds:
        logger.error("致命错误: 所有 RSS 源均无法访问。无法继续运行。")
        sys.exit(1)
    
    logger.info(f"成功验证 {len(successful_feeds)} 个 RSS 源。")
    logger.info("--- [启动检查结束] 所有检查均已通过。---")


# --- Core Task Functions ---
def process_new_articles_task(fetcher, db, processor, notifier, dedup_db):
    """
    The main task for fetching, processing, and alerting on new articles.
    This function is run every N minutes.
    """
    global processed_article_counts
    logger.info("--- [任务开始] 正在执行新闻获取与处理 ---")
    new_articles = fetcher.get_new_articles()
    if not new_articles:
        logger.info("没有找到新文章。")
        logger.info("--- [任务结束] ---")
        return

    processed_in_this_run = 0
    for article in new_articles:
        llm_result, usage_data = processor.process_single_article(article)
        dedup_db.add_link(article['link'])
        
        # Always save usage stats, regardless of importance
        if usage_data:
            db.save_usage_stats('article_processing', usage_data["prompt_tokens"], usage_data["completion_tokens"])
        
        # Increment the counter for the determined importance level
        if llm_result and llm_result.get('importance') in processed_article_counts:
            importance = llm_result.get('importance')
            processed_article_counts[importance] += 1
        else:
            # This handles the "不重要" case where llm_result is None
            processed_article_counts["不重要"] += 1

        if llm_result:
            total_tokens = usage_data["prompt_tokens"] + usage_data["completion_tokens"]
            logger.info(f"{article['title']}-{llm_result.get('importance')}-{total_tokens} tokens")
            article_id = db.save_full_article(article, llm_result, usage_data)
            if not article_id:
                logger.warning(f"无法保存完整文章数据: {article['link']}")
                continue
            processed_in_this_run += 1
    
    if processed_in_this_run > 0:
        logger.info(f"处理并保存了 {processed_in_this_run} 篇新文章。")
    
    total_processed = sum(processed_article_counts.values())
    logger.info(f"本周期内已分析文章总数: {total_processed}")
    logger.info("--- [任务结束] ---")

def generate_and_send_briefing_task(db, processor, notifier, cost_estimator):
    """
    The task for generating and sending the scheduled briefing.
    """
    global processed_article_counts
    logger.info("--- [任务开始] 正在生成并发送定时简报 ---")
    articles_for_briefing = db.get_unsent_articles_for_briefing()
    if not articles_for_briefing:
        logger.info("没有需要发送的新闻，跳过本次简报。")
        logger.info("--- [任务结束] ---")
        return

    logger.info(f"正在为 {len(articles_for_briefing)} 篇文章生成宏观分析...")
    analysis, usage_data = processor.generate_briefing_analysis(articles_for_briefing)

    if analysis:
        db.save_usage_stats('briefing_analysis', usage_data["prompt_tokens"], usage_data["completion_tokens"])
        briefing_cost = cost_estimator.calculate_cost(usage_data["prompt_tokens"], usage_data["completion_tokens"])
        total_briefing_tokens = usage_data["prompt_tokens"] + usage_data["completion_tokens"]
        important_5 = db.get_top_important_unsent_articles()
        
        # Pass the new dictionary of counts to the notifier
        is_success = notifier.send_scheduled_briefing(
            analysis, 
            important_5, 
            total_briefing_tokens, 
            briefing_cost, 
            processed_article_counts
        )
        
        if is_success:
            for article in articles_for_briefing:
                db.mark_article_as_sent(article['id'], 'briefing')
            logger.info("简报已发送，并已更新数据库状态。")
            # Reset the counters
            logger.info(f"重置周期内文章计数器 (之前的值: {processed_article_counts})")
            for key in processed_article_counts:
                processed_article_counts[key] = 0
        else:
            logger.error("简报未成功发送,等待下一次发送。")
    else:
        logger.error("无法生成简报分析，本次发送失败。")
    logger.info("--- [任务结束] ---")


def log_db_stats_task(db):
    """
    Logs the current database statistics.
    """
    logger.info("--- [任务开始] 正在记录数据库统计信息 ---")
    stats = db.get_article_stats()
    logger.info(f"数据库统计: 总条目数: {stats['total_articles']}, 已推送条目数: {stats['sent_articles']}, 未推送条目数: {stats['unsent_articles']}")
    logger.info("--- [任务结束] ---")

def delete_old_articles_task(db):
    """
    Deletes articles older than 30 days from the database.
    """
    logger.info("--- [任务开始] 正在删除旧文章 ---")
    db.delete_old_articles(30)
    logger.info("--- [任务结束] ---")

def delete_old_dedup_links_task(dedup_db):
    """
    Deletes old links from the deduplication database.
    """
    retention_days = config_manager.get("deduplication_db", {}).get("retention_days", 7)
    logger.info("--- [任务开始] 正在删除去重数据库中的旧链接 ---")
    dedup_db.delete_old_links(retention_days)
    logger.info("--- [任务结束] ---")

# --- Dynamic Job Scheduling ---
def schedule_jobs(scheduler, fetcher, db, processor, notifier, dedup_db, cost_estimator):
    """
    Clears and re-adds all jobs to the scheduler based on the current configuration.
    """
    # 1. Schedule the article processing task
    fetch_interval = config_manager.get("scheduler", {}).get("fetch_interval_minutes", 60)
    scheduler.add_job(
        process_new_articles_task,
        'interval',
        minutes=fetch_interval,
        args=[fetcher, db, processor, notifier, dedup_db],
        id="process_new_articles" # Add a unique ID
    )

    # 2. Schedule the briefing task
    briefing_times = config_manager.get("scheduler", {}).get("briefing_times", ["08:00", "18:00"])
    for i, b_time in enumerate(briefing_times):
        hour, minute = b_time.split(':')
        scheduler.add_job(
            generate_and_send_briefing_task,
            CronTrigger(hour=int(hour), minute=int(minute)),
            args=[db, processor, notifier, cost_estimator],
            id=f"generate_briefing_{i}" # Add a unique ID
        )

    # 3. Schedule the database stats logging task
    log_interval = config_manager.get("scheduler", {}).get("log_interval_minutes", 10)
    scheduler.add_job(
        log_db_stats_task, 
        'interval', 
        minutes=log_interval, 
        args=[db],
        id="log_db_stats" # Add a unique ID
    )

    # 4. Schedule the old article deletion task
    scheduler.add_job(
        delete_old_articles_task, 
        CronTrigger(hour=7, minute=0), 
        args=[db],
        id="delete_old_articles" # Add a unique ID
    )

    # 5. Schedule the deduplication DB cleanup task
    scheduler.add_job(
        delete_old_dedup_links_task, 
        CronTrigger(hour=7, minute=0), 
        args=[dedup_db],
        id="delete_old_dedup_links" # Add a unique ID
    )
    
    logger.info("所有任务已根据当前配置重新加载。")
    logger.info(f"- 新闻获取任务将每 {fetch_interval} 分钟运行一次。")
    logger.info(f"- 定时简报任务将在每天的 {' 和 '.join(briefing_times)} 发送。")
    logger.info(f"- 数据库统计日志将每 {log_interval} 分钟输出一次。")

def reload_config_and_reschedule_task(scheduler, fetcher, db, processor, notifier, dedup_db, cost_estimator):
    """
    Periodically reloads the configuration and reschedules jobs if the file has changed.
    """
    if config_manager.reload_if_changed():
        logger.info("检测到配置变更，正在重新加载所有定时任务...")
        # Reschedule all jobs
        # Use scheduler.modify_job or remove and re-add jobs
        for job in scheduler.get_jobs():
            # Keep the config reload job itself
            if job.id != "reload_config":
                job.remove()
        
        schedule_jobs(scheduler, fetcher, db, processor, notifier, dedup_db, cost_estimator)


# --- Main Execution ---
if __name__ == "__main__":
    # Initialize all our modules (they now get config from the manager)
    db = Database()
    dedup_db = DeduplicationDB()
    fetcher = DataFetcher(dedup_db)
    processor = LLMProcessor()
    notifier = Notifier()
    cost_estimator = CostEstimator()

    # Ensure the database is set up before starting
    db.initialize_db()

    # Run startup checks before scheduling tasks
    run_startup_checks(fetcher)

    # Initialize the scheduler
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")

    # --- Schedule the Tasks ---
    # Initial scheduling of all tasks
    schedule_jobs(scheduler, fetcher, db, processor, notifier, dedup_db, cost_estimator)

    # Schedule the config reloader task to run every minute
    scheduler.add_job(
        reload_config_and_reschedule_task, 
        'interval', 
        minutes=1, 
        args=[scheduler, fetcher, db, processor, notifier, dedup_db, cost_estimator],
        id="reload_config"
    )

    logger.info("SmartBrief Agent 已启动。")
    logger.info(f"- 旧文章清理任务将在每天 07:00 运行。")
    logger.info(f"- 去重数据库清理任务将在每天 07:00 运行，保留 {config_manager.get('deduplication_db', {}).get('retention_days', 7)} 天的数据。")
    logger.info("- 配置文件将每分钟自动加载一次。")
    logger.info("按 Ctrl+C 退出。")

    try:
        # Run the tasks once immediately on startup for testing and immediate feedback
        process_new_articles_task(fetcher, db, processor, notifier, dedup_db)
        log_db_stats_task(db)
        
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("SmartBrief Agent 已关闭。")
