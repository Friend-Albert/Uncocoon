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


class Importance24hCounter:
    """按照重要性统计近 24h 处理文章数。"""

    def __init__(self, window_seconds: int = 86400):
        self.window = window_seconds
        self.events: Deque[Tuple[float, str]] = deque()
        self.lock = Lock()
        self.allowed = {"高", "中", "低", "不重要"}

    def record(self, importance: Optional[str], now: Optional[float] = None):
        now = now or time.time()
        label = importance if importance in self.allowed else None
        with self.lock:
            self.events.append((now, label))
            self._prune(now)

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
        self.degradation: Dict[str, int] = defaultdict(int)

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
        self.degradation[name] += 1

    # --- snapshot ---
    def snapshot(self) -> Dict[str, Dict]:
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

        return {
            "articles": {
                "latency": self.article_lat.snapshot(),
                "processed_24h": self.article_importance.snapshot(),
            },
            "llm": llm_snapshot,
            "briefing": {"latency": self.briefing_lat.snapshot()},
            "vector_store": vector_snapshot,
            "api": api_snapshot,
            "degradation": dict(self.degradation),
        }


# 单例实例
metrics = MetricsRegistry()
