import tempfile
import uuid
from types import SimpleNamespace

import lancedb

from uncocoon.memory.manager import MemoryManager
from uncocoon.memory.store import MemoryStore


class FakeEmbeddings:
    def __init__(self, dim: int = 3):
        self.dim = dim

    def embed_documents(self, texts):
        return [[1.0] + [0.0] * (self.dim - 1) for _ in texts]

    def embed_query(self, text):
        return [1.0] + [0.0] * (self.dim - 1)


class FakeLLM:
    def __init__(self, valid: bool = True):
        self.valid = valid

    def chat_completion(self, *_, **__):
        content = '{"valid": true, "content": "summarized memory"}' if self.valid else '{"valid": false}'
        return SimpleNamespace(content=content)


def make_store(tmpdir: str):
    conn = lancedb.connect(tmpdir)
    table_name = f"mem_test_{uuid.uuid4().hex}"
    return MemoryStore(
        connection=conn,
        embeddings=FakeEmbeddings(dim=3),
        embedding_dim=3,
        table_name=table_name,
    )


def test_process_cluster_promotes_and_deletes_lower():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)
        ids = []
        for i in range(5):
            ids.append(store.add_entry("L0", f"news {i}"))

        mgr = MemoryManager(store, FakeLLM(valid=True))
        items = store.get_active_entries()

        mgr._process_cluster(items)

        active = store.get_active_entries()
        levels = {item["level"] for item in active}
        assert "L1" in levels
        # 原有 L0 条目已删除
        assert all(item["level"] != "L0" for item in active)


def test_process_cluster_llm_rejects_cluster():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)
        for i in range(5):
            store.add_entry("L0", f"noise {i}")

        mgr = MemoryManager(store, FakeLLM(valid=False))
        items = store.get_active_entries()

        mgr._process_cluster(items)

        active = store.get_active_entries()
        levels = {item["level"] for item in active}
        # 未升档，仍保留 L0
        assert levels == {"L0"}


def test_run_daily_respects_min_samples():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)
        for i in range(5):  # 小于 min_samples=8 (全 L0 簇)
            store.add_entry("L0", f"short {i}")

        mgr = MemoryManager(store, FakeLLM(valid=True))
        mgr.run_daily()

        active = store.get_active_entries()
        levels = {item["level"] for item in active}
        assert levels == {"L0"}  # 无升档


def test_run_daily_promotes_l0_to_l1_when_threshold_met():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)
        for i in range(10):  # 满足样本数与 min_samples
            store.add_entry("L0", f"news {i}")

        mgr = MemoryManager(store, FakeLLM(valid=True))
        mgr.run_daily()

        active = store.get_active_entries()
        levels = {item["level"] for item in active}
        assert "L1" in levels
        assert "L0" not in levels


def test_run_daily_promotes_to_l2_when_cluster_has_l1():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)
        store.add_entry("L1", "existing L1")
        for i in range(9):  # 满足总样本>=10
            store.add_entry("L0", f"news {i}")

        mgr = MemoryManager(store, FakeLLM(valid=True))
        mgr.run_daily()

        active = store.get_active_entries()
        levels = {item["level"] for item in active}
        assert levels == {"L2"}


def test_run_daily_llm_rejects_cluster_no_deletion():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)
        for i in range(8):
            store.add_entry("L0", f"noise {i}")

        mgr = MemoryManager(store, FakeLLM(valid=False))
        mgr.run_daily()

        active = store.get_active_entries()
        levels = {item["level"] for item in active}
        assert levels == {"L0"}  # 保留原数据，无升档删除
