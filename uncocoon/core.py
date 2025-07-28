# smartbrief/core.py

from datetime import datetime

from uncocoon.config import get_config_manager
from uncocoon.data_fetcher import DataFetcher
from uncocoon.database import Database
from uncocoon.deduplication_db import DeduplicationDB
from uncocoon.llm_processor import LLMConnectionError, LLMProcessor
from uncocoon.logger_config import logger
from uncocoon.notifier import Notifier
from uncocoon.reporting import Reporting
from uncocoon.retriever import HybridRetriever
from uncocoon.trend_analyzer import TrendAnalyzer  # 导入 TrendAnalyzer
from uncocoon.vector_store import VectorStore  # 重新添加导入


class CostEstimator:
    """计算LLM操作的成本。"""

    def calculate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        config_manager_instance = get_config_manager()
        costs = config_manager_instance.get("costs", {})
        llm_config = config_manager_instance.get("text_model", {})
        model = llm_config.get("model_name")

        if not model or model not in costs:
            return 0.0

        model_costs = costs[model]
        prompt_cost = (prompt_tokens / 1_000_000) * model_costs.get("prompt_cost", 0)
        completion_cost = (completion_tokens / 1_000_000) * model_costs.get(
            "completion_cost", 0
        )
        return prompt_cost + completion_cost


class SmartBriefCore:
    """
    SmartBrief的核心业务逻辑处理类，不包含调度器。
    """

    def __init__(self):
        self.config_manager = get_config_manager()
        self.db = Database()
        self.dedup_db = DeduplicationDB()
        self.fetcher = DataFetcher(self.dedup_db)
        self.processor = LLMProcessor()

        # 首先实例化VectorStore，它负责连接和创建表
        self.vector_store = VectorStore()

        # 然后将VectorStore中已经准备好的table对象注入到HybridRetriever
        self.retriever = HybridRetriever(table=self.vector_store.table)

        # 实例化报告模块，并注入依赖
        self.reporting = Reporting(self.db, self.retriever, self.processor)

        self.notifier = Notifier()
        self.cost_estimator = CostEstimator()
        self.trend_analyzer = TrendAnalyzer(db=self.db)  # 实例化 TrendAnalyzer
        logger.info("SmartBriefCore 初始化完成。")

    def process_new_articles_task(self):
        """
        获取、处理、存储和向量化新文章的主要任务。
        """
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
                    total_tokens = usage_data.get("prompt_tokens", 0) + usage_data.get(
                        "completion_tokens", 0
                    )
                    article_id = self.db.save_processed_article(
                        article, llm_result, usage_data, full_content
                    )

                    if article_id:
                        processed_in_this_run += 1
                        # 启用文章摘要的向量化存储
                        summary_for_embedding = llm_result.get("summary")
                        if summary_for_embedding:
                            self.vector_store.add_article(
                                article_id, summary_for_embedding
                            )

                        # 将提取的实体传递给 TrendAnalyzer
                        entities = llm_result.get("entities", [])
                        for entity in entities:
                            self.trend_analyzer.add_entity(entity)

                        logger.info(
                            f"已处理文章: {article['title']}-"
                            f"{llm_result.get('importance')}-"
                            f"{total_tokens} tokens-DB_ID{article_id}"
                        )
                    else:
                        logger.warning(
                            f"文章保存失败: {article['title']}-"
                            f"{llm_result.get('importance')}-"
                            f"{total_tokens} tokens"
                        )

            except LLMConnectionError as e:
                logger.error(f"LLM连接错误，跳过文章: {article['title']} - {e}")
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

    def _generate_and_send_briefing_from_db(self):
        """
        仅从数据库中获取未发送的文章，生成并发送简报。
        这是一个核心的、可独立调用的业务逻辑单元。
        """
        logger.info("--- [子任务开始] 从数据库生成并发送简报 ---")
        articles_for_briefing = self.db.get_unsent_articles_for_briefing()
        if not articles_for_briefing:
            logger.info("数据库中没有新文章可供生成简报。")
            logger.info("--- [子任务结束] ---")
            return

        logger.info(f"正在为 {len(articles_for_briefing)} 篇文章生成宏观分析...")
        analysis = self.processor.generate_briefing_analysis(articles_for_briefing)
        usage_data, processed_article_counts = self.processor.get_stat()

        if analysis:
            importance_score = (
                processed_article_counts.get("high", 0) * 5
                + processed_article_counts.get("medium", 0) * 2
                + processed_article_counts.get("low", 0) * 1
            )

            # 启用简报的向量化存储
            briefing_data_for_persistence = {
                "generation_date": datetime.now().isoformat(),
                "importance_score": importance_score,
                "token_usage": usage_data,
                "briefing": analysis,
            }
            try:
                self.vector_store.add_briefing(briefing_data_for_persistence)
            except Exception as e:
                logger.error(f"无法将简报持久化到 LanceDB: {e}", exc_info=True)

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
        logger.info("--- [子任务结束] ---")

    def run_scheduled_briefing_cycle(self):
        """
        执行完整的定时简报任务周期，这是一个高级的编排函数。
        """
        logger.info("--- [定时周期任务开始] ---")
        self.process_new_articles_task()  # 1. 获取新文章
        self._generate_and_send_briefing_from_db()  # 2. 从数据库生成简报
        logger.info("--- [定时周期任务结束] ---")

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
        """
        删除超过配置天数的旧文章。
        """
        retention_days = self.config_manager.get("database", {}).get(
            "retention_days", 90
        )
        logger.info(f"--- [任务开始] 删除 {retention_days} 天前的旧文章 ---")
        self.db.delete_old_articles(retention_days)
        logger.info("--- [任务结束] ---")

    def delete_old_dedup_links_task(self):
        """从去重数据库中删除旧链接。"""
        retention_days = self.config_manager.get("deduplication_db", {}).get(
            "retention_days", 7
        )
        logger.info(f"--- [任务开始] 删除 {retention_days} 天前的旧去重链接 ---")
        self.dedup_db.delete_old_links(retention_days)
        logger.info("--- [任务结束] ---")

    def generate_report_for_topic(self, topic: str):
        """
        根据给定主题生成报告，这是API的直接入口点。
        """
        logger.info(f"--- [API任务开始] 为主题 '{topic}' 生成报告 ---")
        try:
            # The core logic is now delegated to the reporting module
            report_content = self.reporting.generate_topic_report(topic)
            if report_content:
                logger.info(f"成功为主题 '{topic}' 生成并存储报告。")
                # We can add notifications here later
            else:
                logger.error(f"为主题 '{topic}' 生成报告失败。")
        except Exception as e:
            logger.error(f"生成报告任务发生严重错误: {e}", exc_info=True)
        finally:
            logger.info(f"--- [API任务结束] 为主题 '{topic}' 的报告生成 ---")

    def apply_trend_decay_task(self):
        """对所有行业的趋势分数应用时间衰减。"""
        decay_factor = self.config_manager.get("trends", {}).get("decay_factor", 0.75)
        logger.info(f"--- 应用趋势时间衰减 (因子: {decay_factor}) ---")
        self.db.apply_time_decay(decay_factor)
