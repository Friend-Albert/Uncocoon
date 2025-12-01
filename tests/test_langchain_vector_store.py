import tempfile

import lancedb
import numpy as np
import pytest

from uncocoon.storage.langchain_vector_store import LangChainVectorStore


class DummyEmbeddings:
    def __init__(self, dim=4):
        self.dim = dim

    def embed_documents(self, texts):
        return [np.ones(self.dim).tolist() for _ in texts]

    def embed_query(self, text):
        return np.ones(self.dim).tolist()


@pytest.fixture()
def temp_store():
    with tempfile.TemporaryDirectory() as tmpdir:
        connection = lancedb.connect(tmpdir)
        embeddings = DummyEmbeddings()
        store = LangChainVectorStore(
            config_manager={},
            embeddings=embeddings,
            connection=connection,
            db_path=tmpdir,
            article_table="test_articles",
        )
        store.briefing_table = "test_briefings"
        yield store


def test_add_query_delete_article(temp_store):
    store = temp_store
    store.add_article(1, "hello")
    ids = store.query_similar_articles("hello", n_results=1)
    assert ids == [1]
    store.delete_articles([1])
    ids_after = store.query_similar_articles("hello", n_results=1)
    assert ids_after == []


def test_add_briefing(temp_store):
    store = temp_store
    data = {
        "generation_date": "2024-01-01T00:00:00",
        "importance_score": 1,
        "token_usage": {"prompt_tokens": 1, "completion_tokens": 1},
        "briefing": {"review": "r", "focus_points": [{"point": "p", "reason": "r"}]},
    }
    store.add_briefing(data)
    rows = store.list_all_briefings()
    assert rows and rows[0]["importance_score"] == 1


def test_bulk_add_articles(temp_store):
    store = temp_store
    items = [(1, "hello"), (2, "world")]
    store.add_articles_bulk(items)
    ids = store.query_similar_articles("hello", n_results=2)
    assert set(ids) == {1, 2}
