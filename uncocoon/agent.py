# /Users/carpediem/project/Uncocoon/smartbrief/agent.py

import os
import pickle

import numpy as np
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sklearn.cluster import DBSCAN

from uncocoon.config import get_config_manager
from uncocoon.core import SmartBriefCore  # 导入 SmartBriefCore
from uncocoon.logger_config import logger

# --- 孤儿实体聚类任务的常量 ---
UNMATCHED_ENTITIES_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "orphan_embeddings.pkl"
)
PENDING_REVIEW_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "pending_review.json"
)
MIN_ENTITIES_FOR_CLUSTERING = 100  # 触发聚类的最小实体数
MIN_CLUSTER_SIZE = 5  # 形成一个有效趋势簇的最小实体数
DBSCAN_EPS = 0.5  # DBSCAN 的邻域半径参数，需要调优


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

    def delete_old_articles_task(self):
        """
        删除超过配置天数的旧文章。
        """
        self.core.delete_old_articles_task()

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
        logger.info("--- [任务开始] 检查孤儿实体以发现新趋势 ---")

        # 1. 检查孤儿实体文件是否存在
        if not os.path.exists(UNMATCHED_ENTITIES_PATH):
            logger.info("孤儿实体文件不存在，跳过本次任务。")
            return

        # 2. 加载孤儿实体数据
        try:
            with open(UNMATCHED_ENTITIES_PATH, "rb") as f:
                orphan_data = pickle.load(f)
        except (IOError, pickle.UnpicklingError) as e:
            logger.error(f"加载孤儿实体文件失败: {e}")
            return

        # 3. 检查实体数量是否达到阈值
        if len(orphan_data) < MIN_ENTITIES_FOR_CLUSTERING:
            logger.info(
                f"孤儿实体数量 ({len(orphan_data)}) 未达到聚类阈值 "
                f"({MIN_ENTITIES_FOR_CLUSTERING})，跳过。"
            )
            return

        logger.info(
            f"孤儿实体数量达到阈值，开始执行聚类分析 ({len(orphan_data)} 个实体)。"
        )
        entities = list(orphan_data.keys())
        vectors = np.array(list(orphan_data.values()))

        # 4. 执行DBSCAN聚类
        try:
            clustering = DBSCAN(eps=DBSCAN_EPS, min_samples=MIN_CLUSTER_SIZE).fit(
                vectors
            )
            labels = clustering.labels_
            unique_labels = set(labels) - {-1}  # 移除噪声点

            if not unique_labels:
                logger.info("聚类完成，但未能形成任何有效的新趋势簇。")
                self._cleanup_orphan_file()  # 清理已处理的文件
                return

            logger.info(f"聚类完成，发现了 {len(unique_labels)} 个潜在的新趋势簇。")

            # 5. 加载现有的主趋势向量
            # 注意：这里直接访问 core 内部的 trend_analyzer 的向量，
            # 因为这是当前内存中最新的状态。
            industry_vectors = self.core.trend_analyzer.industry_vectors
            if industry_vectors is None:
                logger.error("无法从 TrendAnalyzer 获取行业向量，任务中止。")
                return

            new_trends_added = 0
            for label in unique_labels:
                cluster_indices = [
                    i
                    for i, current_label in enumerate(labels)
                    if current_label == label
                ]
                cluster_entities = [entities[i] for i in cluster_indices]

                logger.info(
                    f"  - 正在为簇 {label} (包含 {len(cluster_entities)} 个实体) "
                    f"进行AI分析..."
                )
                analysis_result = self.core.processor.get_trend_analysis_for_cluster(
                    cluster_entities
                )

                if not analysis_result or not analysis_result.get("proposed_name"):
                    logger.warning(
                        f"    > AI分析失败或未返回有效名称，跳过簇 {label}。"
                    )
                    continue

                new_trend_name = analysis_result["proposed_name"]
                if new_trend_name in industry_vectors:
                    logger.info(f"    > AI生成的趋势 '{new_trend_name}' 已存在，跳过。")
                    continue

                # 计算新趋势的平均向量
                cluster_vectors = vectors[cluster_indices]
                average_vector = np.mean(cluster_vectors, axis=0)

                # 更新内存中的主趋势字典
                industry_vectors[new_trend_name] = average_vector
                new_trends_added += 1
                logger.info(f"    > 成功发现并添加新趋势: '{new_trend_name}'")

            if new_trends_added == 0:
                logger.info("所有潜在趋势均已存在或分析失败，未添加新趋势。")
                self._cleanup_orphan_file()
                return

            # 6. 检查是否需要驱逐旧趋势
            trends_config = get_config_manager().get("trends", {})
            max_trends = trends_config.get("max_total_trends", 100)
            current_trend_count = len(industry_vectors)

            if current_trend_count > max_trends:
                num_to_evict = current_trend_count - max_trends
                logger.info(
                    f"趋势总数 ({current_trend_count}) 已超过上限 ({max_trends})，"
                    f"开始驱逐 {num_to_evict} 个最冷趋势。"
                )

                coldest_trends = self.core.db.get_coldest_trends(limit=num_to_evict)
                if not coldest_trends:
                    logger.warning("需要驱逐趋势，但无法从数据库获取最冷趋势列表。")
                else:
                    for trend_name in coldest_trends:
                        if trend_name in industry_vectors:
                            del industry_vectors[trend_name]
                            self.core.db.delete_trend(trend_name)
                            logger.info(f"已驱逐趋势: {trend_name}")
                        else:
                            logger.warning(
                                f"尝试驱逐趋势 '{trend_name}'，但在向量字典中未找到，"
                                f"可能已被删除。"
                            )

            # 7. 持久化更新后的主趋势向量文件
            self.core.trend_analyzer.save_industry_vectors(industry_vectors)
            logger.info("已将更新后的主趋势向量保存到文件。")

        except Exception as e:
            logger.error(f"执行孤儿实体聚类任务时发生未知错误: {e}", exc_info=True)
        finally:
            # 8. 清理已处理过的孤儿实体文件
            self._cleanup_orphan_file()
            logger.info("--- [任务结束] ---")

    def _cleanup_orphan_file(self):
        """重命名或删除已处理的孤儿实体文件。"""
        if not os.path.exists(UNMATCHED_ENTITIES_PATH):
            return
        try:
            # 选择重命名而不是直接删除，便于调试和追溯
            mtime = int(os.path.getmtime(UNMATCHED_ENTITIES_PATH))
            processed_filename = f"{UNMATCHED_ENTITIES_PATH}.processed_{mtime}"
            os.rename(UNMATCHED_ENTITIES_PATH, processed_filename)
            logger.info(f"已处理的孤儿实体文件已重命名为: {processed_filename}")
        except OSError as e:
            logger.error(f"重命名已处理的孤儿实体文件时出错: {e}")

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
            self.delete_old_articles_task,
            CronTrigger(hour=7, minute=0),
            id="delete_old_articles",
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
            "interval",
            hours=4,  # 每4小时执行一次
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
