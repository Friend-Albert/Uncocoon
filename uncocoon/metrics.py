"""
轻量级的内存指标聚合器，用于生成 `/metrics-lite` 数据。
不依赖外部存储，控制窗口大小以降低内存/CPU 占用。
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict, List, Optional, Tuple


def _quantile(sorted_values: List[float], q: float) -> Optional[float]:
    """在已有排序数组上计算分位数。"""
    if not sorted_values:
        return None
    idx = q * (len(sorted_values) - 1)
    lower = int(idx)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = idx - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


class SlidingLatency:
    """保存最近 N 条耗时样本与成功标记，方便计算分位与错误率。"""

    def __init__(self, max_samples: int = 200):
        self.max_samples = max_samples
        self.samples: Deque[Tuple[float, bool]] = deque(maxlen=max_samples)
        self.lock = Lock()

    def record(self, duration_ms: float, success: bool = True):
        with self.lock:
            self.samples.append((duration_ms, success))

    def snapshot(self) -> Dict[str, Optional[float]]:
        with self.lock:
            data = list(self.samples)
        if not data:
            return {"p50_ms": None, "p90_ms": None, "error_rate": None, "count": 0}

        durations = sorted(d for d, _ in data)
        errors = sum(1 for _, s in data if not s)
        total = len(data)
        return {
            "p50_ms": round(_quantile(durations, 0.5), 2),
            "p90_ms": round(_quantile(durations, 0.9), 2),
            "error_rate": round(errors / total, 4),
            "count": total,
        }


class RollingCounter:
    """滚动窗口计数，用于 API 吞吐等。"""

    def __init__(self, window_seconds: int):
        self.window = window_seconds
        self.events: Deque[float] = deque()
        self.lock = Lock()

    def record(self, now: Optional[float] = None):
        now = now or time.time()
        with self.lock:
            self.events.append(now)
            cutoff = now - self.window
            while self.events and self.events[0] < cutoff:
                self.events.popleft()

    def count(self, now: Optional[float] = None) -> int:
        now = now or time.time()
        cutoff = now - self.window
        with self.lock:
            while self.events and self.events[0] < cutoff:
                self.events.popleft()
            return len(self.events)


class DegradationCounter:
    """按名称统计降级事件，使用时间窗口。"""

    def __init__(self, window_seconds: int = 86400):
        self.window = window_seconds
        self.events: Dict[str, Deque[float]] = defaultdict(deque)
        self.lock = Lock()

    def record(self, name: str, now: Optional[float] = None):
        now = now or time.time()
        with self.lock:
            dq = self.events[name]
            dq.append(now)
            self._prune_single(dq, now)

    def _prune_single(self, dq: Deque[float], now: float):
        cutoff = now - self.window
        while dq and dq[0] < cutoff:
            dq.popleft()

    def _prune_all(self, now: float):
        for dq in self.events.values():
            self._prune_single(dq, now)

    def snapshot(self, total_24h: int = 0) -> Dict[str, Dict[str, float]]:
        now = time.time()
        with self.lock:
            self._prune_all(now)
            result: Dict[str, Dict[str, float]] = {}
            for name, dq in self.events.items():
                count = len(dq)
                rate_24h = round(count / total_24h, 4) if total_24h > 0 else 0.0
                result[name] = {"count_24h": count, "rate_24h": rate_24h}
            return result


class Importance24hCounter:
    """按照重要性统计近 24h 处理文章数。"""

    def __init__(self, window_seconds: int = 86400):
        self.window = window_seconds
        self.events: Deque[Tuple[float, str]] = deque()
        self.lock = Lock()
        self.allowed = {"高", "中", "低", "不重要"}
        # 兼容早期代码里使用的英文标签
        self.aliases = {"high": "高", "medium": "中", "low": "低", "ignore": "不重要"}

    def record(self, importance: Optional[str], now: Optional[float] = None):
        now = now or time.time()
        label = self._normalize_label(importance)
        with self.lock:
            self.events.append((now, label))
            self._prune(now)

    def _normalize_label(self, importance: Optional[str]) -> Optional[str]:
        """将重要性标签统一为中文，无法识别时返回 None。"""
        if importance is None:
            return None
        label = str(importance).strip()
        if label in self.allowed:
            return label
        return self.aliases.get(label.lower())

    def _prune(self, now: float):
        cutoff = now - self.window
        while self.events and self.events[0][0] < cutoff:
            self.events.popleft()

    def snapshot(self) -> Dict[str, int]:
        now = time.time()
        with self.lock:
            self._prune(now)
            counts = {"高": 0, "中": 0, "低": 0, "不重要": 0, "未知": 0}
            for _, label in self.events:
                if label is None:
                    counts["未知"] += 1
                else:
                    counts[label] += 1
        return counts


class MetricsRegistry:
    """集中管理各类指标。"""

    def __init__(self):
        self.article_lat = SlidingLatency()
        self.article_importance = Importance24hCounter()

        self.llm_lat: Dict[str, SlidingLatency] = defaultdict(SlidingLatency)
        self.briefing_lat = SlidingLatency()
        self.vector_lat: Dict[str, SlidingLatency] = defaultdict(SlidingLatency)
        self.degradation = DegradationCounter()
        self.memory_counts: Dict[str, int] = {}
        self.memory_lock = Lock()

        self.api_lat: Dict[Tuple[str, str], SlidingLatency] = defaultdict(SlidingLatency)
        self.api_throughput: Dict[Tuple[str, str], List[RollingCounter]] = defaultdict(
            lambda: [RollingCounter(60), RollingCounter(300), RollingCounter(900)]
        )

    # --- record apis ---
    def record_article_process(self, duration_ms: float, importance: Optional[str], success: bool):
        self.article_lat.record(duration_ms, success)
        self.article_importance.record(importance)

    def record_llm_call(self, endpoint: str, duration_ms: float, success: bool):
        self.llm_lat[endpoint].record(duration_ms, success)

    def record_briefing_generate(self, duration_ms: float, success: bool):
        self.briefing_lat.record(duration_ms, success)

    def record_vector_store(self, op: str, duration_ms: float, success: bool):
        self.vector_lat[op].record(duration_ms, success)

    def record_api_request(self, path_template: str, method: str, status_code: int, duration_ms: float):
        success = 200 <= status_code < 500
        key = (path_template, method)
        self.api_lat[key].record(duration_ms, success)
        for counter in self.api_throughput[key]:
            counter.record()

    def record_degradation(self, name: str):
        self.degradation.record(name)

    def set_memory_counts(self, counts: Dict[str, int]):
        """更新分级记忆条目数（近实时获取）。"""
        with self.memory_lock:
            self.memory_counts = dict(counts or {})

    # --- snapshot ---
    def snapshot(self, localized: bool = False) -> Dict[str, Dict]:
        api_snapshot = {}
        for (path, method), lat in self.api_lat.items():
            throughput = self.api_throughput[(path, method)]
            api_snapshot[f"{method} {path}"] = {
                "latency": lat.snapshot(),
                "throughput_per_min": {
                    "1m": throughput[0].count(),
                    "5m": throughput[1].count(),
                    "15m": throughput[2].count(),
                },
            }

        llm_snapshot = {endpoint: lat.snapshot() for endpoint, lat in self.llm_lat.items()}
        vector_snapshot = {op: lat.snapshot() for op, lat in self.vector_lat.items()}
        article_count_snapshot = self.article_importance.snapshot()
        total_articles_24h = sum(article_count_snapshot.values())
        degradation_snapshot = self.degradation.snapshot(total_articles_24h)

        snapshot = {
            "articles": {
                "latency": self.article_lat.snapshot(),
                "processed_24h": article_count_snapshot,
            },
            "llm": llm_snapshot,
            "briefing": {"latency": self.briefing_lat.snapshot()},
            "vector_store": vector_snapshot,
            "api": api_snapshot,
            "degradation": degradation_snapshot,
            "memory": self.memory_counts,
        }
        if localized:
            return self._localize_snapshot(snapshot)
        return snapshot

    def _localize_snapshot(self, data: Dict[str, Dict]) -> Dict[str, Dict]:
        lat_key_map = {"p50_ms": "p50秒", "p90_ms": "p90秒", "error_rate": "错误率", "count": "样本数"}
        top_key_map = {
            "articles": "文章",
            "llm": "大模型",
            "briefing": "简报生成",
            "vector_store": "向量库",
            "api": "API",
            "degradation": "降级",
            "memory": "记忆",
        }
        llm_name_map = {"chat_langchain": "请求链路", "embedding_langchain": "嵌入链路"}
        vector_name_map = {"lc_add_articles_bulk": "文章写入", "lc_add_briefing": "简报写入"}
        degradation_key_map = {"count_24h": "24小时次数", "rate_24h": "24小时降级率"}

        def map_latency(lat: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
            mapped = {}
            for k, v in lat.items():
                new_key = lat_key_map.get(k, k)
                if k in {"p50_ms", "p90_ms"} and v is not None:
                    mapped[new_key] = round(v / 1000, 2)
                else:
                    mapped[new_key] = v
            return mapped

        localized_articles = {
            "耗时": map_latency(data["articles"]["latency"]),
            "近24小时处理数": data["articles"]["processed_24h"],
        }

        localized_llm = {llm_name_map.get(name, name): map_latency(lat) for name, lat in data["llm"].items()}

        localized_briefing = {"耗时": map_latency(data["briefing"]["latency"])}

        localized_vector = {
            vector_name_map.get(name, name): map_latency(lat) for name, lat in data["vector_store"].items()
        }

        localized_api = {}
        for name, snapshot in data["api"].items():
            localized_api[name] = {
                "耗时": map_latency(snapshot.get("latency", {})),
                "每分钟吞吐": snapshot.get("throughput_per_min", {}),
            }

        localized = {
            top_key_map["articles"]: localized_articles,
            top_key_map["llm"]: localized_llm,
            top_key_map["briefing"]: localized_briefing,
            top_key_map["vector_store"]: localized_vector,
            top_key_map["api"]: localized_api,
            top_key_map["degradation"]: {
                name: {degradation_key_map.get(k, k): v for k, v in detail.items()}
                for name, detail in data["degradation"].items()
            },
            top_key_map["memory"]: data.get("memory", {}),
        }
        return localized

    def format_snapshot_markdown(self, snapshot: Dict[str, Dict]) -> str:
        """将本地化快照转换为 Markdown 文本（无代码块）。"""
        lines: List[str] = []

        def fmt(v: Optional[float]) -> str:
            return "-" if v is None else f"{v}"

        articles = snapshot.get("文章", {})
        art_lat = articles.get("耗时", {})
        art_cnt = articles.get("近24小时处理数", {})
        lines.append("- 文章")
        lines.append(
            f"  - 耗时: p50秒 {fmt(art_lat.get('p50秒'))}; p90秒 {fmt(art_lat.get('p90秒'))}; "
            f"错误率 {fmt(art_lat.get('错误率'))}; 样本数 {fmt(art_lat.get('样本数'))}"
        )
        lines.append(
            "  - 近24小时处理数: 高 {高}，中 {中}，低 {低}，不重要 {不重要}，未知 {未知}".format(
                高=art_cnt.get("高", 0),
                中=art_cnt.get("中", 0),
                低=art_cnt.get("低", 0),
                不重要=art_cnt.get("不重要", 0),
                未知=art_cnt.get("未知", 0),
            )
        )

        llm = snapshot.get("大模型", {})
        lines.append("- 大模型")
        if llm:
            for name, lat in llm.items():
                lines.append(
                    f"  - {name}: p50秒 {fmt(lat.get('p50秒'))}; p90秒 {fmt(lat.get('p90秒'))}; "
                    f"错误率 {fmt(lat.get('错误率'))}; 样本数 {fmt(lat.get('样本数'))}"
                )
        else:
            lines.append("  - 空")

        briefing = snapshot.get("简报生成", {})
        br_lat = briefing.get("耗时", {})
        lines.append("- 简报生成")
        lines.append(
            f"  - 耗时: p50秒 {fmt(br_lat.get('p50秒'))}; p90秒 {fmt(br_lat.get('p90秒'))}; "
            f"错误率 {fmt(br_lat.get('错误率'))}; 样本数 {fmt(br_lat.get('样本数'))}"
        )

        vector = snapshot.get("向量库", {})
        lines.append("- 向量库")
        if vector:
            for name, lat in vector.items():
                lines.append(
                    f"  - {name}: p50秒 {fmt(lat.get('p50秒'))}; p90秒 {fmt(lat.get('p90秒'))}; "
                    f"错误率 {fmt(lat.get('错误率'))}; 样本数 {fmt(lat.get('样本数'))}"
                )
        else:
            lines.append("  - 空")

        api = snapshot.get("API", {})
        lines.append("- API")
        if api:
            for name, detail in api.items():
                lat = detail.get("耗时", {})
                tp = detail.get("每分钟吞吐", {})
                lines.append(
                    f"  - {name}: p50秒 {fmt(lat.get('p50秒'))}; p90秒 {fmt(lat.get('p90秒'))}; "
                    f"错误率 {fmt(lat.get('错误率'))}; 样本数 {fmt(lat.get('样本数'))}"
                )
                lines.append(f"    - 每分钟吞吐: 1m {tp.get('1m', 0)}, 5m {tp.get('5m', 0)}, 15m {tp.get('15m', 0)}")
        else:
            lines.append("  - 空")

        degrades = snapshot.get("降级", {})
        lines.append("- 降级")
        if degrades:
            for name, detail in degrades.items():
                lines.append(
                    f"  - {name}: 24小时 {detail.get('24小时次数', 0)} 次；降级率 {detail.get('24小时降级率', 0)}"
                )
        else:
            lines.append("  - 空")

        memory_counts = snapshot.get("记忆", {})
        lines.append("- 记忆")
        if memory_counts:
            l0 = memory_counts.get("L0", 0)
            l1 = memory_counts.get("L1", 0)
            l2 = memory_counts.get("L2", 0)
            lines.append(f"  - L0 {l0}，L1 {l1}，L2 {l2}")
        else:
            lines.append("  - 空")

        return "\n".join(lines)


# 单例实例
metrics = MetricsRegistry()
