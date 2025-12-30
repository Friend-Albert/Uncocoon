import json
import os
import pickle
from datetime import datetime
from typing import List

import numpy as np
from sklearn.cluster import DBSCAN

from uncocoon.config import get_config_manager
from uncocoon.exceptions import (
    ArticleProcessingError,
    DatabaseError,
    LLMConnectionError,
    TrendAnalysisError,
)
from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.llm.processor import LLMProcessor
from uncocoon.logger_config import logger
from uncocoon.memory.store import MemoryStore
from uncocoon.metrics import metrics
from uncocoon.repositories.factory import RepositoryFactory
from uncocoon.repositories.models import Article, Importance
from uncocoon.services.data_fetcher import DataFetcher
from uncocoon.services.notifier import Notifier
from uncocoon.services.trend_analyzer import UNMATCHED_ENTITIES_PATH, TrendAnalyzer
from uncocoon.storage.database import Database
from uncocoon.storage.deduplication_db import DeduplicationService, LinkDeduplicator
from uncocoon.storage.langchain_vector_store import LangChainVectorStore

# --- 孤儿实体聚类任务的常量 ---
MIN_ENTITIES_FOR_CLUSTERING = 100
MIN_CLUSTER_SIZE = 10
DBSCAN_EPS = 0.1
TREND_SIMILARITY_THRESHOLD = 0.8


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
        completion_cost = (completion_tokens / 1_000_000) * model_costs.get("completion_cost", 0)
        return prompt_cost + completion_cost


class SmartBriefCore:
    """
    SmartBrief的核心业务逻辑处理类，不包含调度器。
    """

    def __init__(self):
        self.config_manager = get_config_manager()
        self.db = Database()

        # 创建仓储实例
        self.repositories = RepositoryFactory.create_all_repositories(self.db)
        self.article_repo = self.repositories["article"]
        self.trend_repo = self.repositories["trend"]
        self.briefing_repo = self.repositories["briefing"]

        self.link_deduplicator = LinkDeduplicator()
        self.dedup_service = DeduplicationService(database=self.db, link_deduplicator=self.link_deduplicator)
        self.fetcher = DataFetcher(self.dedup_service)

        # 在实例化 LLMProcessor 之前，从数据库加载初始统计信息
        initial_stats = self._get_initial_llm_stats()
        self.processor = LLMProcessor(initial_stats=initial_stats)

        self.vector_store = LangChainVectorStore()
        self.notifier = Notifier()
        self.cost_estimator = CostEstimator()
        self.trend_analyzer = TrendAnalyzer(db=self.db, trend_repo=self.trend_repo)
        self.memory_store = MemoryStore()
        self.memory_llm = LangChainLLMClient()
        logger.info("SmartBriefCore 初始化完成。")
        self.memory_store = MemoryStore()

    def _get_initial_llm_stats(self) -> dict:
        """从数据库获取未发送文章的统计信息，用于初始化 LLMProcessor。"""
        logger.debug("正在从数据库加载初始LLM统计数据...")
        initial_stats = {
            "total_usage": {"prompt_tokens": 0, "completion_tokens": 0},
            "article_stats": {"ignore": 0, "low": 0, "medium": 0, "high": 0},
        }
        try:
            # 使用仓储获取未发送的文章
            unsent_articles = self.article_repo.get_unsent_articles_for_briefing()

            for article in unsent_articles:
                initial_stats["total_usage"]["prompt_tokens"] += article.prompt_tokens
                initial_stats["total_usage"]["completion_tokens"] += article.completion_tokens

                # 统计各重要性级别的文章数量
                importance_mapping = {
                    Importance.HIGH: "high",
                    Importance.MEDIUM: "medium",
                    Importance.LOW: "low",
                    Importance.IGNORE: "ignore",
                }
                importance = importance_mapping[article.importance]
                if importance in initial_stats["article_stats"]:
                    initial_stats["article_stats"][importance] += 1

            logger.debug("初始统计数据: %s", initial_stats)

        except Exception as e:
            logger.error(f"加载初始统计数据时发生错误: {e}", exc_info=True)
            # 在出错的情况下，返回一个空的统计对象，以确保系统可以启动
            return {
                "total_usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "article_stats": {"ignore": 0, "low": 0, "medium": 0, "high": 0},
            }
        return initial_stats

    def _convert_article_data_to_model(
        self, article_data: dict, llm_result: dict, usage_data: dict, full_content: str = None
    ) -> Article:
        """将原始文章数据和LLM结果转换为Article模型"""
        return Article(
            title=article_data.get("title", ""),
            link=article_data.get("link", ""),
            content=full_content or "",
            summary=llm_result.get("summary", ""),
            importance=Importance.from_string(llm_result.get("importance", "低")),
            entities=llm_result.get("entities", []),
            published_time=article_data.get("published_date"),
            prompt_tokens=usage_data.get("prompt_tokens", 0),
            completion_tokens=usage_data.get("completion_tokens", 0),
        )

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
        to_vectorize: List[tuple[int, str]] = []
        for article in new_articles:
            start_ts = datetime.now()
            success = False
            importance_label = None
            try:
                (
                    llm_result,
                    usage_data,
                    full_content,
                    importance_label,
                ) = self.processor.process_single_article(article)
                # usage_data 可能为 None，统一为默认空数据以避免 NoneType 错误
                usage_data = usage_data or {"prompt_tokens": 0, "completion_tokens": 0}
                if not llm_result:
                    if importance_label == "ignore":
                        logger.info(f"文章标记为不重要，跳过: {article.get('title', '未知标题')}")
                        success = True  # 处理成功但无需保存
                    else:
                        logger.warning(f"LLM 返回空结果，跳过文章: {article.get('title', '未知标题')}")
                    continue

                # 如果模型返回中文重要性标签，则保留；否则回落到 None
                importance_label = importance_label or llm_result.get("importance")

                # 暂时保留save_usage_stats，因为仓储中没有对应方法
                self.db.save_usage_stats(
                    "article_processing",
                    usage_data.get("prompt_tokens", 0),
                    usage_data.get("completion_tokens", 0),
                )

                if llm_result:
                    total_tokens = usage_data.get("prompt_tokens", 0) + usage_data.get("completion_tokens", 0)

                    # 转换为Article模型并保存
                    article_model = self._convert_article_data_to_model(article, llm_result, usage_data, full_content)
                    article_id = self.article_repo.save_article(article_model)

                    if article_id:
                        # 标记去重：仅处理成功后才落库
                        try:
                            content_for_dedup = f"{article.get('title', '')} {article.get('summary', '')}"
                            self.dedup_service.mark_processed(article["link"], content_for_dedup)
                        except Exception:
                            logger.warning("处理去重标记失败: %s", article.get("link"), exc_info=True)

                        processed_in_this_run += 1
                        success = True
                        # 启用文章摘要的向量化存储
                        summary_for_embedding = llm_result.get("summary")
                        if summary_for_embedding:
                            to_vectorize.append((article_id, summary_for_embedding))

                        # 将提取的实体传递给 TrendAnalyzer
                        entities = llm_result.get("entities", [])
                        for entity in entities:
                            self.trend_analyzer.add_entity(entity)

                        # 如果重要性为"高"，则即时推送到飞书
                        if llm_result.get("importance") == "高":
                            logger.info(f"发现高重要性文章，即时推送到飞书: {article['title']}")
                            self.notifier.send_single_article_notification(
                                title=article["title"],
                                summary=llm_result.get("summary", ""),
                                link=article["link"],
                                importance=llm_result.get("importance", ""),
                            )

                        logger.info(
                            f"已处理文章: {article['title']}-{llm_result.get('importance')}-{total_tokens} tokens"
                        )
                    else:
                        logger.warning(f"文章保存失败: {article['title']}-{llm_result.get('importance')}")

            except LLMConnectionError as e:
                logger.error(f"LLM连接错误，跳过文章: {article['title']} - {e.get_detailed_message()}")
                continue
            except ArticleProcessingError as e:
                logger.error(f"文章处理失败，跳过文章: {e.get_detailed_message()}")
                continue
            except Exception as e:
                logger.error(
                    f"处理文章时发生未知错误: {article['title']} - {e}",
                    exc_info=True,
                )
                continue
            finally:
                duration_ms = (datetime.now() - start_ts).total_seconds() * 1000
                metrics.record_article_process(duration_ms, importance_label, success)

        if processed_in_this_run > 0:
            # 批量写入向量，降 IO；若不支持批量则逐条写
            if hasattr(self.vector_store, "add_articles_bulk"):
                try:
                    self.vector_store.add_articles_bulk(to_vectorize)
                except Exception:
                    logger.error("批量写入向量失败，回退逐条写入。", exc_info=True)
                    for aid, summary in to_vectorize:
                        self.vector_store.add_article(aid, summary)
            else:
                for aid, summary in to_vectorize:
                    self.vector_store.add_article(aid, summary)

            logger.info(f"已处理并保存 {processed_in_this_run} 篇新文章。")

        _, processed_article = self.processor.get_stat()
        logger.info(f"本周期总共分析文章数: {processed_article}")
        logger.debug("--- [任务结束 process_new_articles] ---")

    def _generate_and_send_briefing_from_db(self):
        """
        仅从数据库中获取未发送的文章，生成并发送简报。
        这是一个核心的、可独立调用的业务逻辑单元。
        """
        logger.debug("从数据库生成并发送简报")
        # 使用仓储获取未发送的文章
        articles_for_briefing = self.article_repo.get_unsent_articles_for_briefing()
        if not articles_for_briefing:
            logger.info("数据库中没有新文章可供生成简报。")
            logger.debug("--- [子任务结束 generate_briefing] ---")
            return

        logger.info(f"正在为 {len(articles_for_briefing)} 篇文章生成宏观分析...")
        start_ts = datetime.now()
        success = False

        # 转换Article模型为字典格式，以适配processor的接口
        articles_dict = [article.to_dict() for article in articles_for_briefing]
        analysis = self.processor.generate_briefing_analysis(articles_dict)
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
            self._save_briefing_json(briefing_data_for_persistence)

            briefing_cost = self.cost_estimator.calculate_cost(
                usage_data["prompt_tokens"],
                usage_data["completion_tokens"],
            )
            # 使用仓储获取重要文章
            important_5_articles = self.article_repo.get_unsent_articles_for_report()
            # 转换为字典格式以适配现有接口
            important_5 = [article.to_dict() for article in important_5_articles]

            # 将所有简报所需数据打包到一个字典中
            briefing_data = {
                "analysis": analysis,
                "articles": important_5,
                "usage_data": usage_data,
                "estimated_cost": briefing_cost,
                "processed_article_counts": processed_article_counts,
                "date": datetime.now().strftime("%m%d-%H"),
            }

            is_success = self.notifier.send_briefing_card(briefing_data)

            if is_success:
                success = True
                # 使用仓储标记文章为已发送
                for article in articles_for_briefing:
                    self.article_repo.mark_article_as_sent(article.id, "briefing")
                logger.info("简报已发送，数据库状态已更新。")
                self.processor.reset_stat()
            else:
                logger.error("发送简报失败，将在下次重试。")
            # 无论简报发送成功与否，发送一份指标快照便于监控
            self._send_metrics_snapshot(is_success)
            self._write_memory_l0()
        else:
            logger.error("生成简报分析失败。")
        duration_ms = (datetime.now() - start_ts).total_seconds() * 1000
        metrics.record_briefing_generate(duration_ms, success)
        logger.debug("--- [子任务结束 generate_briefing] ---")

    def run_scheduled_briefing_cycle(self):
        """
        执行完整的定时简报任务周期，这是一个高级的编排函数。
        """
        logger.debug("--- [定时周期任务开始] ---")
        self.process_new_articles_task()  # 1. 获取新文章
        self._generate_and_send_briefing_from_db()  # 2. 从数据库生成简报
        logger.debug("--- [定时周期任务结束] ---")

    def _write_memory_l0(self):
        """
        使用阶段一输入/输出调用 LLM 生成 L0 记忆列表（<=20 条，每条<=100 字），TTL=5 天。
        内容来源：阶段一的 article_summaries + thematic_insights。
        """
        try:
            payload = getattr(self.processor.briefing_agent, "get_last_stage1_payload", lambda: None)()
            if not payload:
                logger.debug("记忆写入跳过：无阶段一数据。")
                return
            article_summaries = payload.get("article_summaries") or ""
            thematic_insights = payload.get("thematic_insights") or []
            if not article_summaries and not thematic_insights:
                logger.debug("记忆写入跳过：阶段一内容为空。")
                return

            user_content = json.dumps(
                {
                    "thematic_insights": thematic_insights,
                    "original_news": article_summaries,
                    "max_items": 20,
                    "max_len": 100,
                },
                ensure_ascii=False,
                indent=2,
            )
            tmpl = self._load_prompt("prompt_memory_l0_generate.txt")
            prompt = tmpl.replace("{max_items}", str(20)).replace("{max_len}", str(100))
            resp = self.memory_llm.chat_completion(
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
            )
            try:
                data = json.loads(resp.content)
            except Exception:
                logger.error("记忆写入跳过：LLM 返回非 JSON。")
                return

            memories = data.get("memories")
            if not isinstance(memories, list):
                logger.error("记忆写入跳过：LLM 输出不含 memories 列表。")
                return

            added = 0
            for m in memories[:20]:
                if not isinstance(m, str):
                    continue
                text = m.strip()
                if not text:
                    continue
                if len(text) > 100:
                    text = text[:100]
                try:
                    self.memory_store.add_entry(level="L0", content=text, tags=["briefing_stage1"], ttl_days=5)
                    added += 1
                except Exception:
                    logger.error("写入单条记忆失败", exc_info=True)
            if added:
                logger.info("已写入 %s 条 L0 记忆 (TTL=5 天)。", added)
        except Exception:
            logger.error("写入 L0 记忆失败。", exc_info=True)

    def _load_prompt(self, file_name: str) -> str:
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", file_name)
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    def _save_briefing_json(self, briefing_data: dict):
        """
        将简报以 JSON 形式落地，便于人工检查（忽略 Git 跟踪）。
        路径：brief/{year}/{MMDD-HHMMSS}.json
        """
        try:
            ts_str = briefing_data.get("generation_date")
            try:
                ts = datetime.fromisoformat(ts_str) if ts_str else datetime.now()
            except Exception:
                ts = datetime.now()

            dir_path = os.path.join("brief", ts.strftime("%Y"), ts.strftime("%m"))
            os.makedirs(dir_path, exist_ok=True)
            file_path = os.path.join(dir_path, f"{ts.strftime('%m-%d-%H%M%S')}.json")

            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(briefing_data, f, ensure_ascii=False, indent=2)
            logger.info(f"简报已保存为 JSON：{file_path}")
        except Exception:
            logger.error("简报 JSON 持久化失败", exc_info=True)

    def _send_metrics_snapshot(self, briefing_sent_success: bool):
        """发送 metrics-lite 指标快照到飞书，用于人工监控。"""
        try:
            # 更新记忆条目数
            memory_records = (
                self.memory_store.get_active_entries(levels=["L0", "L1", "L2"]) if self.memory_store else []
            )
            memory_counts = {"L0": 0, "L1": 0, "L2": 0}
            for rec in memory_records:
                lvl = str(rec.get("level"))
                if lvl in memory_counts:
                    memory_counts[lvl] += 1
            metrics.set_memory_counts(memory_counts)

            snapshot = metrics.snapshot(localized=True)
            content = f"简报发送结果: {'成功' if briefing_sent_success else '失败'}\n"
            content += metrics.format_snapshot_markdown(snapshot)
            self.notifier.send_alert("简报后指标快照", content)
        except Exception:
            logger.error("发送指标快照失败", exc_info=True)

    def log_db_stats_task(self):
        """记录当前数据库统计信息。"""
        stats = self.article_repo.get_article_statistics()
        logger.info(
            f"数据库统计: 总数: {stats['total_articles']}, "
            f"已发送: {stats['sent_articles']}, "
            f"未发送: {stats['unsent_articles']}"
        )

    def run_cleanup_tasks(self, article_retention_days=30, report_retention_days=7):
        """
        运行所有清理任务，包括删除旧文章和过期报告。
        """
        logger.info("开始执行周期性数据清理任务...")
        logger.debug(f"开始清理超过 {article_retention_days} 天的旧文章。")
        try:
            outdated_ids = self.article_repo.get_old_article_ids(article_retention_days)
            if not outdated_ids:
                logger.info("没有找到需要删除的旧文章。")
            else:
                logger.info(f"即将删除 {len(outdated_ids)} 篇旧文章，并同步清理其向量。")
                self.vector_store.delete_articles(outdated_ids)
                deleted_count = self.article_repo.delete_old_articles(article_retention_days)
                logger.info(f"已删除 {deleted_count} 篇旧文章。")

        except Exception as e:
            logger.error(f"清理旧文章时发生错误: {e}", exc_info=True)

            logger.debug("旧文章清理任务结束。")

        # --- 2. 清理过期报告 ---
        logger.debug(f"开始清理超过 {report_retention_days} 天的过期报告。")
        try:
            # 使用简报仓储删除过期报告
            deleted_reports = self.briefing_repo.delete_expired_briefings(report_retention_days)
            logger.info(f"已删除 {deleted_reports} 份过期报告。")
        except Exception as e:
            logger.error(f"执行过期报告清理任务时发生错误: {e}", exc_info=True)

        logger.debug("过期报告清理任务结束。")
        logger.info("所有周期性数据清理任务已执行完毕。")
        self._refresh_storage_connections()

    def delete_old_dedup_links_task(self):
        """从去重数据库中删除旧链接。"""
        retention_days = self.config_manager.get("deduplication_db", {}).get("retention_days", 7)
        logger.debug("开始删除过期去重链接")
        self.link_deduplicator.delete_old_links(retention_days)
        logger.info("--- [任务结束] ---")

    def apply_trend_decay_task(self):
        """对所有行业的趋势分数应用时间衰减。"""
        decay_factor = self.config_manager.get("trends", {}).get("decay_factor", 0.75)
        logger.info(f"--- 应用趋势时间衰减 (因子: {decay_factor}) ---")
        # 使用趋势仓储应用时间衰减
        decayed_count = self.trend_repo.apply_time_decay(decay_factor)
        logger.info(f"已对 {decayed_count} 个趋势应用时间衰减。")

    def _refresh_storage_connections(self):
        """在重度清理后重启数据库/向量存储连接以释放缓存。"""
        logger.info("重启 SQLite 连接以释放缓存...")
        try:
            self.db.reconnect()
        except Exception as e:
            logger.error("重启 SQLite 连接失败: %s", e, exc_info=True)
            return

        # 重新实例化仓储对象以确保引用新的连接
        self.repositories = RepositoryFactory.create_all_repositories(self.db)
        self.article_repo = self.repositories["article"]
        self.trend_repo = self.repositories["trend"]
        self.briefing_repo = self.repositories["briefing"]
        logger.info("仓储引用已同步到新的数据库连接。")
        if hasattr(self, "trend_analyzer") and self.trend_analyzer:
            self.trend_analyzer.db = self.db
            self.trend_analyzer.trend_repo = self.trend_repo

        # 重新建立 LanceDB 连接，释放旧的 mmap
        try:
            self.vector_store = LangChainVectorStore(config_manager=self.config_manager)
            logger.info("LanceDB 连接已重新建立。")
        except Exception as e:
            logger.error("重建向量存储连接失败: %s", e, exc_info=True)

    def run_orphan_clustering_task(self):
        """定期的、独立的孤儿实体聚类任务。"""
        logger.debug("开始检查孤儿实体以发现新趋势")

        # 1. 检查孤儿实体文件是否存在
        if not os.path.exists(UNMATCHED_ENTITIES_PATH):
            logger.warning("孤儿实体文件不存在，跳过本次任务。")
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
            logger.info(f"孤儿实体数量 ({len(orphan_data)}) 未达到聚类阈值 ({MIN_ENTITIES_FOR_CLUSTERING})，跳过。")
            return

        logger.info(f"孤儿实体数量达到阈值，开始执行聚类分析 ({len(orphan_data)} 个实体)。")
        entities = list(orphan_data.keys())
        vectors = np.array(list(orphan_data.values()))

        # 用于存储本次运行中未被聚类的噪声点
        remaining_data = {}

        # 4. 执行DBSCAN聚类
        try:
            clustering = DBSCAN(eps=DBSCAN_EPS, min_samples=MIN_CLUSTER_SIZE, metric="cosine").fit(vectors)
            labels = clustering.labels_

            # --- 核心逻辑修改：识别噪声点并准备更新数据 ---
            noise_indices = np.where(labels == -1)[0]
            for i in noise_indices:
                remaining_data[entities[i]] = vectors[i]

            logger.info(f"{len(noise_indices)} 个实体被识别为噪声，将保留供下次使用。")

            unique_labels = set(labels) - {-1}  # 移除噪声点

            if not unique_labels:
                logger.info("聚类完成，但未能形成任何有效的新趋势簇。")
                self._update_orphan_file(remaining_data)  # 更新文件
                return

            logger.info(f"聚类完成，发现了 {len(unique_labels)} 个潜在的新趋势簇。")

            # 5. 加载现有的主趋势向量
            industry_vectors = self.trend_analyzer.industry_vectors
            if industry_vectors is None:
                logger.error("无法从 TrendAnalyzer 获取行业向量，任务中止。")
                # 即使中止，也要保留噪声点
                self._update_orphan_file(remaining_data)
                return

            new_trends_added = 0
            for label in unique_labels:
                cluster_indices = [i for i, current_label in enumerate(labels) if current_label == label]
                cluster_entities = [entities[i] for i in cluster_indices]

                # --- LLM预审，判断簇是否连贯 ---
                is_coherent, reason = self.processor.is_cluster_coherent(cluster_entities)
                if not is_coherent:
                    logger.info(f"簇 {label} 未通过连贯性预审，已跳过。原因: {reason}")
                    # 注意：即使跳过，这些实体也算被“处理”过了，不会放回 remaining_data
                    continue

                logger.info(f"簇 {label} 通过连贯性预审。原因: {reason}")
                analysis_result = self.processor.get_trend_analysis_for_cluster(cluster_entities)

                if not analysis_result or not analysis_result.get("proposed_name"):
                    logger.warning(f"AI分析失败或未返回有效名称，跳过簇 {label}。")
                    continue

                new_trend_name = analysis_result["proposed_name"]

                # --- 核心逻辑修改：为新的趋势概念生成专属的嵌入向量 ---
                logger.debug(f"为新趋势 '{new_trend_name}' 生成专属嵌入向量...")
                trend_description = f"{analysis_result['proposed_name']}: {analysis_result['insight_summary']}"
                new_vector = self.processor.get_embedding(trend_description)

                if new_vector is None:
                    logger.error(f"未能为新趋势 '{new_trend_name}' 生成嵌入向量，跳过。")
                    continue

                new_vector_np = np.array(new_vector, dtype=np.float32)

                # --- 语义去重：检查新趋势是否与现有趋势在语义上重复 ---
                is_semantically_duplicate = False
                for existing_name, existing_vector_np in industry_vectors.items():
                    # 计算余弦相似度
                    similarity = np.dot(new_vector_np, existing_vector_np) / (
                        np.linalg.norm(new_vector_np) * np.linalg.norm(existing_vector_np)
                    )
                    if similarity > TREND_SIMILARITY_THRESHOLD:
                        logger.info(
                            f" 新趋势 '{new_trend_name}' 与现有趋势 '{existing_name}' "
                            f"高度相似 (相似度: {similarity:.4f})，已跳过。"
                        )
                        is_semantically_duplicate = True
                        break  # 找到一个重复的就足够了

                if is_semantically_duplicate:
                    continue

                # 更新内存中的主趋势字典
                industry_vectors[new_trend_name] = new_vector_np
                new_trends_added += 1
                logger.warning(f"成功发现并添加新趋势: '{new_trend_name}'")

            if new_trends_added == 0:
                logger.info("所有潜在趋势均已存在或分析失败，未添加新趋势。")
                self._update_orphan_file(remaining_data)
                return

            # 6. 检查是否需要驱逐旧趋势
            trends_config = self.config_manager.get("trends", {})
            max_trends = trends_config.get("max_total_trends", 100)
            current_trend_count = len(industry_vectors)

            if current_trend_count > max_trends:
                num_to_evict = current_trend_count - max_trends
                logger.info(
                    f"趋势总数 ({current_trend_count}) 已超过上限 ({max_trends})，开始驱逐 {num_to_evict} 个最冷趋势。"
                )

                coldest_trends = self.trend_repo.get_coldest_trends(limit=num_to_evict)
                if not coldest_trends:
                    logger.warning("需要驱逐趋势，但无法从数据库获取最冷趋势列表。")
                else:
                    for trend_name in coldest_trends:
                        if trend_name in industry_vectors:
                            del industry_vectors[trend_name]
                            self.trend_repo.delete_trend(trend_name)
                            logger.warning(f"已驱逐趋势: {trend_name}")
                        else:
                            logger.warning(f"尝试驱逐趋势 '{trend_name}'，但在向量字典中未找到，可能已被删除。")

            # 7. 持久化更新后的主趋势向量文件
            self.trend_analyzer.save_industry_vectors(industry_vectors)
            logger.info("已将更新后的主趋势向量保存到文件。")

        except TrendAnalysisError as e:
            logger.error(f"趋势分析任务失败: {e.get_detailed_message()}")
        except DatabaseError as e:
            logger.error(f"孤儿实体聚类过程中数据库操作失败: {e.get_detailed_message()}")
        except Exception as e:
            logger.error(f"执行孤儿实体聚类任务时发生未知错误: {e}", exc_info=True)
        finally:
            # 8. 清理或更新孤儿实体文件
            self._update_orphan_file(remaining_data)
            logger.info("--- [任务结束] ---")

    def _update_orphan_file(self, remaining_data: dict):
        """用剩余的噪声点数据覆盖孤儿实体文件。"""
        if not remaining_data:
            # 如果没有剩余的噪声点，说明所有实体都参与了成簇，可以安全删除旧文件
            if os.path.exists(UNMATCHED_ENTITIES_PATH):
                try:
                    os.remove(UNMATCHED_ENTITIES_PATH)
                    logger.info("所有孤儿实体均已成簇，已清理孤儿文件。")
                except OSError as e:
                    logger.error(f"清理已成簇的孤儿文件时出错: {e}")
            return

        try:
            # 将剩余的噪声点写回文件，供下次使用
            with open(UNMATCHED_ENTITIES_PATH, "wb") as f:
                pickle.dump(remaining_data, f)
            logger.info(f"已将 {len(remaining_data)} 个噪声实体保存回孤儿文件，供下次聚类。")
        except IOError as e:
            logger.error(f"更新孤儿实体文件时出错: {e}")
