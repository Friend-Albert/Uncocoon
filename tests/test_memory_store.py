import tempfile

import lancedb

from uncocoon.memory.retriever import MemoryRetriever
from uncocoon.memory.store import MemoryStore


class FakeEmbeddings:
    def __init__(self, dim: int = 4):
        self.dim = dim

    def embed_documents(self, texts):
        return [[float(i % self.dim) for i in range(self.dim)] for _ in texts]

    def embed_query(self, text):
        return [1.0] * self.dim


def test_memory_store_add_and_search():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = MemoryStore(
            connection=lancedb.connect(tmpdir),
            embeddings=FakeEmbeddings(dim=4),
            embedding_dim=4,
            table_name="mem_test",
        )
        store.add_entry("L0", "hello world", tags=["a"])
        results = store.search("hello", levels=["L0"], k=1)
        assert len(results) == 1
        assert results[0]["content"] == "hello world"
        assert results[0]["level"] == "L0"


def test_memory_store_cleanup():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = MemoryStore(
            connection=lancedb.connect(tmpdir),
            embeddings=FakeEmbeddings(dim=3),
            embedding_dim=3,
            table_name="mem_test",
        )
        store.add_entry("L0", "expired", ttl_days=-1)
        store.cleanup_expired()
        results = store.search("expired", levels=["L0"], k=1)
        assert results == []


def test_memory_retriever_wraps_store():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = MemoryStore(
            connection=lancedb.connect(tmpdir),
            embeddings=FakeEmbeddings(dim=2),
            embedding_dim=2,
            table_name="mem_test",
        )
        store.add_entry("L1", "foo bar", tags=["x"])
        retriever = MemoryRetriever(store, levels=["L1"], k=1)
        docs = retriever.get_relevant_documents("foo")
        assert len(docs) == 1
        assert docs[0].page_content == "foo bar"
        assert docs[0].metadata["layer"] == "L1"
