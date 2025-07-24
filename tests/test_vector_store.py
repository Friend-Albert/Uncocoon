# tests/test_vector_store.py


from unittest.mock import MagicMock

from uncocoon.vector_store import VectorStore


def test_vector_store_operations(tmp_path, monkeypatch):
    """
    对 VectorStore 的核心功能进行全面的单元测试。

    测试将覆盖：
    1. 初始化和数据库/表的创建。
    2. 对 OpenAI 客户端的模拟 (Mocking)。
    3. 文章的添加和向量化。
    4. 相似文章的查询。
    5. 简报的添加。
    """

    # 1. 准备 (Arrange)
    # 使用 tmp_path 创建临时数据库路径
    lancedb_path = tmp_path / "lancedb_db"
    lancedb_path.mkdir()

    # 伪造一个 embedding 向量，维度为 10
    fake_embedding = [0.1] * 10

    # 模拟 config_manager 返回我们的测试配置
    mock_config_manager = MagicMock()

    def mock_get_side_effect(key, default=None):
        if key == "lancedb":
            return {
                "path": str(lancedb_path),
                "collection_name": "test_articles",
            }
        if key == "embedding_model":
            return {
                "api_key": "fake_api_key",
                "base_url": "http://fake-url.com",
                "model_name": "fake-model",
                "embedding_dim": 10,  # 必须与 fake_embedding 的维度匹配
            }
        return default

    mock_config_manager.get.side_effect = mock_get_side_effect

    # 模拟 OpenAI 客户端
    class MockEmbeddingData:
        def __init__(self, embedding):
            self.embedding = embedding

    class MockEmbeddingResponse:
        def __init__(self, embedding):
            self.data = [MockEmbeddingData(embedding)]

    class MockEmbeddings:
        def create(self, input, model):
            return MockEmbeddingResponse(fake_embedding)

    class MockOpenAI:
        def __init__(self, api_key, base_url):
            self.embeddings = MockEmbeddings()

    # 使用 monkeypatch 来替换真实的 OpenAI 客户端
    monkeypatch.setattr("uncocoon.vector_store.OpenAI", MockOpenAI)

    # 2. 执行与验证 (阶段一): 初始化 VectorStore
    vector_store = VectorStore(config_manager=mock_config_manager)
    assert (lancedb_path / "test_articles.lance").exists()

    # 3. 执行与验证 (阶段二): 添加文章
    article_id = 1
    summary = "This is a test summary."
    vector_store.add_article(article_id, summary)

    # 验证数据是否已添加
    table_df = vector_store.table.to_pandas()
    assert len(table_df) == 1
    assert table_df.iloc[0]["id"] == article_id
    assert table_df.iloc[0]["summary"] == summary
    assert len(table_df.iloc[0]["vector"]) == 10

    # 4. 执行与验证 (阶段三): 查询相似文章
    query_text = "find similar text"
    similar_ids = vector_store.query_similar_articles(query_text, n_results=1)
    assert similar_ids == [article_id]

    # 5. 执行与验证 (阶段四): 添加简报
    briefing_data = {
        "generation_date": "2025-07-22T12:00:00",
        "importance_score": 10,
        "token_usage": {"prompt_tokens": 200, "completion_tokens": 100},
        "briefing": {
            "review": "Test review",
            "focus_points": [{"point": "p1", "reason": "r1"}],
        },
    }
    vector_store.add_briefing(briefing_data)

    # 验证简报表是否创建，数据是否添加
    briefing_table = vector_store.db.open_table("briefings")
    briefing_df = briefing_table.to_pandas()
    assert len(briefing_df) == 1
    assert briefing_df.iloc[0]["importance_score"] == 10
    assert "vector" in briefing_df.columns
