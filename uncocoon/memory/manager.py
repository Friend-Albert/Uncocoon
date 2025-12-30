import logging
import os
from datetime import datetime, timezone
from typing import List

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import normalize

from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.logger_config import logger
from uncocoon.memory.store import MemoryStore


class MemoryManager:
    """
    负责定时聚类、升档、清理。
    - 聚类：DBSCAN (cosine, eps 根据动态相似度阈值转换)，min_samples=5，簇上限50
    - 升档：低阶簇→上阶记忆；含高阶簇→补充/重生成上阶并重置 TTL；升档后下层直接删除
    - LLM 具有最终裁决权，返回 valid/content；若本轮所有簇都无法升阶，则上调相似度阈值以收紧下一轮
    """

    def __init__(self, store: MemoryStore, llm_client: LangChainLLMClient):
        self.store = store
        self.llm_client = llm_client
        self.logger = logging.getLogger("uncocoon.memory")
        self.similarity_threshold = 0.75  # 聚类相似度下限（全簇未升阶时上调）
        self.max_similarity_threshold = 0.95
        self.min_cluster_size = 5
        if not self.logger.handlers:
            os.makedirs("logs", exist_ok=True)
            handler = logging.FileHandler("logs/memory.log")
            formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
        self.prompt_template = self._load_prompt("prompt_memory_cluster_summary.txt")

    def run_daily(self):
        """每日 0 点调用：聚类+升档+清理。"""
        active = self.store.get_active_entries(levels=["L0", "L1", "L2"])
        if not active:
            self.logger.info("memory: 无活动记录，跳过聚类")
            self.store.cleanup_expired()
            return

        vectors, meta = self._prepare_vectors(active)
        if len(vectors) < 10:
            self.logger.info("memory: 样本不足(<10)，直接清理过期")
            self.store.cleanup_expired()
            return

        labels = self._cluster(vectors, meta)
        clusters = self._collect_clusters(labels, meta)
        if not clusters:
            self.logger.info("memory: 无有效簇，清理过期后结束")
            self.store.cleanup_expired()
            return

        cluster_statuses = []
        for cluster in clusters:
            status = self._process_cluster(cluster)
            cluster_statuses.append(status)

        self._adjust_threshold_after_batch(cluster_statuses)

        self.store.cleanup_expired()

    def _load_prompt(self, file_name: str) -> str:
        prompts_dir = os.path.join(os.path.dirname(__file__), "..", "prompts")
        prompt_path = os.path.normpath(os.path.join(prompts_dir, file_name))
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            logger.error(f"记忆提示词缺失: {prompt_path}")
            raise

    # --- helpers ---
    def _prepare_vectors(self, records: List[dict]):
        vectors = []
        meta = []
        for rec in records:
            vec = rec.get("vector")
            if vec is None:
                continue
            vec_arr = np.array(vec, dtype=np.float32).reshape(1, -1)
            if vec_arr.size == 0:
                continue
            vectors.append(vec_arr.flatten())
            meta.append(rec)
        vectors_np = normalize(np.array(vectors), axis=1)
        return vectors_np, meta

    def _cluster(self, vectors: np.ndarray, meta: List[dict]) -> List[int]:
        eps = max(1 - self.similarity_threshold, 0.001)
        db = DBSCAN(eps=eps, min_samples=self.min_cluster_size, metric="cosine")
        labels = db.fit_predict(vectors)
        return labels.tolist()

    def _collect_clusters(self, labels: List[int], meta: List[dict]) -> List[List[dict]]:
        clusters = []
        by_label = {}
        for idx, label in enumerate(labels):
            if label == -1:
                continue
            by_label.setdefault(label, []).append(meta[idx])
        for items in by_label.values():
            # 最小簇大小检查
            if len(items) < self.min_cluster_size:
                continue
            # 簇上限
            if len(items) > 50:
                items = items[:50]
            clusters.append(items)
        return clusters

    def _process_cluster(self, items: List[dict]) -> str:
        levels = {m.get("level") for m in items}
        target_level = "L2" if ("L1" in levels or "L2" in levels) else "L1"
        ttl_days = 30 if target_level == "L2" else 15

        # 组装提示
        now_str = datetime.now(timezone.utc).isoformat()
        level_label = "30天长期记忆" if target_level == "L2" else "15天中期记忆"
        content_list = []
        for m in items:
            created = m.get("created_at") or ""
            expires = m.get("expires_at") or ""
            content_list.append(f"- [created:{created} | expires:{expires}] {m.get('content')}")
        joined = "\n".join(content_list)
        max_len = 400 if target_level == "L2" else 200
        system_prompt = self.prompt_template
        user_prompt = (
            f"目标层级: {level_label}\n当前时间: {now_str}\n最大长度: {max_len}\n聚类条目（含创建/过期时间）:\n{joined}"
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        try:
            resp = self.llm_client.chat_completion(messages=messages, response_format={"type": "json_object"})
            result = resp.content
            payload = {}
            try:
                import json

                payload = json.loads(result)
            except Exception:
                self.logger.error("memory: LLM 返回非 JSON，跳过本簇")
                return "error"
            if not payload.get("valid"):
                self.logger.info("memory: LLM 否决升档，簇跳过")
                return "vetoed"
            content = (payload.get("content") or "").strip()
            if not content:
                self.logger.info("memory: 升档内容为空，跳过")
                return "skipped"
            new_id = self.store.add_entry(target_level, content=content, ttl_days=ttl_days)
            self.logger.info("memory: 新增 %s 记忆 id=%s content=%s", target_level, new_id, content)
            source_ids = [int(m.get("id")) for m in items if m.get("id") is not None]
            self.store.delete_entries(source_ids)
            self.logger.info(
                "memory: 升档生成 %s id=%s, 删除下层 %s",
                target_level,
                new_id,
                source_ids,
            )
            return "upgraded"
        except Exception:
            self.logger.error("memory: 处理簇失败", exc_info=True)
            return "error"

    def _adjust_threshold_after_batch(self, cluster_statuses: List[str]):
        if not cluster_statuses:
            return
        if any(status == "upgraded" for status in cluster_statuses):
            return
        new_threshold = min(self.similarity_threshold + 0.01, self.max_similarity_threshold)
        if new_threshold == self.similarity_threshold:
            return
        self.similarity_threshold = new_threshold
        self.logger.info("memory: 本轮全部簇未升档，上调聚类相似度下限至 %.2f", self.similarity_threshold)
