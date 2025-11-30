"""HybridRetriever 测试"""

import pytest

from uncocoon.services.retriever import HybridRetriever
from uncocoon.storage.vector_store import VectorStore


class DummyVectorStore(VectorStore):
    def __init__(self, docs):
        self.docs = docs
        self.table = SimpleTable(docs)
        self.model_name = "dummy"

    def get_embedding(self, text: str):
        return [len(text)]

    def query_similar_articles(self, query_text: str, n_results: int = 5):
        return [doc["article_id"] for doc in self.docs[:n_results]]


class SimpleTable:
    def __init__(self, docs):
        self.docs = docs
        self.name = "articles"

    def create_fts_index(self, *args, **kwargs):
        pass


@pytest.fixture()
def retriever(monkeypatch):
    docs = [
        {"article_id": 1, "summary": "人工智能发展", "title": "AI", "content": "内容"},
        {"article_id": 2, "summary": "医疗科技进步", "title": "医疗", "content": "内容"},
    ]
    vector_store = DummyVectorStore(docs)
    monkeypatch.setattr("uncocoon.services.retriever.Database", lambda config: FakeDB(docs))
    return HybridRetriever(vector_store=vector_store)


class FakeDB:
    def __init__(self, docs):
        self.docs = docs

    def get_all_articles_for_indexing(self):
        return self.docs

    def close(self):
        pass


def test_search_returns_results(retriever):
    results = retriever.search("人工智能", k=1)
    assert len(results) == 1
    assert results[0]["article_id"] == 1
