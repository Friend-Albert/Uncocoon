# /Users/carpediem/project/Uncocoon/smartbrief/main.py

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
from smartbrief.vector_store import VectorStore # <-- 引入新模块
from smartbrief.notifier import Notifier
from smartbrief.config import config_manager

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

# --- Core Task Functions ---
def process_new_articles_task(fetcher: DataFetcher, db: Database, processor: LLMProcessor, dedup_db: DeduplicationDB, vector_store: VectorStore):
    """
    The main task for fetching, processing, storing, and vectorizing new articles.
    """
    logger.info("--- [任务开始] 正在执行新闻获取、处理与向量化 ---")
    new_articles = fetcher.get_new_articles()
    if not new_articles:
        logger.info("没有找到新文章。")
        logger.info("--- [任务结束] ---")
        return

    processed_in_this_run = 0
    for article in new_articles:
        try:
            # 1. 使用LLM处理文章
            llm_result, usage_data, full_content = processor.process_single_article(article)
            dedup_db.add_link(article['link'])
            
            # 2. 无论结果如何，先保存token使用记录
            if usage_data:
                db.save_usage_stats('article_processing', usage_data.get("prompt_tokens", 0), usage_data.get("completion_tokens", 0))

            # 3. 如果LLM认为文章有价值，则保存并向量化
            if llm_result:
                total_tokens = usage_data.get("prompt_tokens", 0) + usage_data.get("completion_tokens", 0)
                
                # 使用新的事务性方法保存文章元数据和原文
                article_id = db.save_processed_article(article, llm_result, usage_data, full_content)
                
                if article_id:
                    processed_in_this_run += 1
                    logger.info(f"{article['title']}-{llm_result.get('importance')}-{total_tokens} tokens-LanceDB_ID{article_id}")
                    
                    # 4. 在文章成功保存后，进行向量化
                    summary_for_embedding = llm_result.get('summary')
                    if summary_for_embedding:
                        vector_store.add_article(article_id, summary_for_embedding)
                else:
                    logger.warning(f"{article['title']}-{llm_result.get('importance')}-{total_tokens} tokens-保存失败")

        except LLMConnectionError as e:
            logger.error(f"LLM连接错误，跳过文章: {article['title']} - {e}")
            continue
        except Exception as e:
            logger.error(f"处理文章时发生未知错误: {article['title']} - {e}", exc_info=True)
            continue

    if processed_in_this_run > 0:
        logger.info(f"处理并保存了 {processed_in_this_run} 篇新文章。")
    
    _, processed_article = processor.get_stat()
    logger.info(f"本周期内已分析文章总数: {processed_article}")
    logger.info("--- [任务结束] ---")

def generate_and_send_briefing_task(db, processor, notifier, cost_estimator, fetcher, dedup_db, vector_store):
    """
    The task for generating and sending the scheduled briefing.
    """
    logger.info("--- [任务开始] 检查RSS更新并生成定时简报 ---")
    # 在简报前，先执行一次文章处理任务，确保数据最新
    process_new_articles_task(fetcher, db, processor, dedup_db, vector_store)
    
    articles_for_briefing = db.get_unsent_articles_for_briefing()
    if not articles_for_briefing:
        logger.info("没有需要发送的新闻，跳过本次简报。")
        logger.info("--- [任务结束] ---")
        return

    logger.info(f"正在为 {len(articles_for_briefing)} 篇文章生成宏观分析...")
    analysis = processor.generate_briefing_analysis(articles_for_briefing)
    usage_data, processed_article_counts = processor.get_stat()

    if analysis:
        db.save_usage_stats('briefing_analysis', usage_data["prompt_tokens"], usage_data["completion_tokens"])
        briefing_cost = cost_estimator.calculate_cost(usage_data["prompt_tokens"], usage_data["completion_tokens"])
        total_briefing_tokens = usage_data["prompt_tokens"] + usage_data["completion_tokens"]
        important_5 = db.get_top_important_unsent_articles()
        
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
            processor.reset_stat()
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
    Deletes articles older than a configured number of days.
    """
    retention_days = config_manager.get("database", {}).get("retention_days", 90)
    logger.info("--- [任务开始] 正在删除旧文章 ---")
    db.delete_old_articles(retention_days)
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
def schedule_jobs(scheduler, fetcher, db, processor, notifier, dedup_db, vector_store, cost_estimator):
    """
    Clears and re-adds all jobs to the scheduler based on the current configuration.
    """
    fetch_interval = config_manager.get("scheduler", {}).get("fetch_interval_minutes", 60)
    scheduler.add_job(
        process_new_articles_task,
        'interval',
        minutes=fetch_interval,
        args=[fetcher, db, processor, dedup_db, vector_store],
        id="process_new_articles"
    )

    briefing_times = config_manager.get("scheduler", {}).get("briefing_times", ["08:00", "18:00"])
    for i, b_time in enumerate(briefing_times):
        hour, minute = b_time.split(':')
        scheduler.add_job(
            generate_and_send_briefing_task,
            CronTrigger(hour=int(hour), minute=int(minute)),
            args=[db, processor, notifier, cost_estimator, fetcher, dedup_db, vector_store],
            id=f"generate_briefing_{i}"
        )

    log_interval = config_manager.get("scheduler", {}).get("log_interval_minutes", 10)
    scheduler.add_job(log_db_stats_task, 'interval', minutes=log_interval, args=[db], id="log_db_stats")
    scheduler.add_job(delete_old_articles_task, CronTrigger(hour=7, minute=0), args=[db], id="delete_old_articles")
    scheduler.add_job(delete_old_dedup_links_task, CronTrigger(hour=7, minute=5), args=[dedup_db], id="delete_old_dedup_links")
    
    logger.info("所有任务已根据当前配置重新加载。")

def reload_config_and_reschedule_task(scheduler, *args):
    """
    Periodically reloads the configuration and reschedules jobs if the file has changed.
    """
    if config_manager.reload_if_changed():
        logger.info("检测到配置变更，正在重新加载所有定时任务...")
        for job in scheduler.get_jobs():
            if job.id != "reload_config":
                job.remove()
        schedule_jobs(scheduler, *args)

# --- Main Execution ---
if __name__ == "__main__":
    # Initialize all our modules
    db = Database()
    dedup_db = DeduplicationDB()
    fetcher = DataFetcher(dedup_db)
    processor = LLMProcessor()
    vector_store = VectorStore() # <-- 初始化
    notifier = Notifier()
    cost_estimator = CostEstimator()

    db.initialize_db()

    scheduler = BlockingScheduler(timezone="Asia/Shanghai")

    # --- Schedule the Tasks ---
    job_args = [fetcher, db, processor, notifier, dedup_db, vector_store, cost_estimator]
    schedule_jobs(scheduler, *job_args)

    scheduler.add_job(
        reload_config_and_reschedule_task, 
        'interval', 
        minutes=1, 
        args=[scheduler] + job_args,
        id="reload_config"
    )

    logger.info("SmartBrief Agent 已启动。")

    try:
        # Run the main task once immediately on startup
        process_new_articles_task(fetcher, db, processor, dedup_db, vector_store)
        log_db_stats_task(db)
        
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("SmartBrief Agent 已关闭。")