"""VectorStore 模块测试"""

from types import SimpleNamespace

import numpy as np
import pytest

from uncocoon.storage.vector_store import VectorStore


class DummyEmbeddingResponse:
    def __init__(self, vectors):
        self.data = [SimpleNamespace(embedding=v.tolist()) for v in vectors]


class DummyOpenAIClient:
    def __init__(self):
        self.embeddings = SimpleNamespace(create=self._create)
        self._vectors = []

    def _create(self, input, model):
        # 将字符串长度编码为一个简单向量
        vectors = [np.array([len(text)]) for text in input]
        self._vectors.extend(vectors)
        return DummyEmbeddingResponse(vectors)


class DummyConfig:
    def __init__(self, path, embedding_dim=1):
        self.path = path
        self.embedding_dim = embedding_dim

    def get(self, key, default=None):
        if key == "lancedb":
            return {"path": self.path, "collection_name": "articles"}
        if key == "embedding_model":
            return {
                "api_key": "fake",
                "base_url": "http://fake",
                "model_name": "dummy",
                "embedding_dim": self.embedding_dim,
            }
        return default


@pytest.fixture()
def temp_vector_store(monkeypatch, tmp_path):
    dummy_client = DummyOpenAIClient()

    def fake_openai(*args, **kwargs):
        return SimpleNamespace(embeddings=dummy_client.embeddings)

    monkeypatch.setattr("uncocoon.storage.vector_store.OpenAI", lambda api_key, base_url: fake_openai())

    config = DummyConfig(str(tmp_path / "lancedb"))
    store = VectorStore(config_manager=config)
    store.openai_client = fake_openai()
    yield store


def test_add_and_query_article(temp_vector_store):
    store = temp_vector_store
    store.add_article(1, "短摘要")
    store.add_article(2, "更长一些的摘要")

    results = store.query_similar_articles("摘要", n_results=2)
    assert results


def test_delete_articles(temp_vector_store):
    store = temp_vector_store
    store.add_article(1, "第一条")
    store.add_article(2, "第二条")
    store.delete_articles([1])
    results = store.query_similar_articles("第二条", n_results=5)
    assert results
