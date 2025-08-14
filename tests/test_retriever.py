from unittest.mock import MagicMock, patch

import pytest

from uncocoon.retriever import HybridRetriever
from uncocoon.vector_store import VectorStore

# 模拟的文章数据
MOCK_ARTICLES_FOR_INDEXING = [
    {"article_id": 1, "summary": "介绍苹果公司的最新技术和产品。", "content": "..."},
    {"article_id": 2, "summary": "谷歌发布了新的人工智能模型。", "content": "..."},
    {
        "article_id": 3,
        "summary": "讨论半导体行业的发展趋势和苹果的策略。",
        "content": "...",
    },
    {
        "article_id": 4,
        "summary": "英伟达发布H100芯片，苹果是其重要客户。",
        "content": "...",
    },
]

# 模拟的LanceDB向量检索结果
MOCK_VECTOR_RESULTS = [
    {
        "article_id": 3,
        "summary": "讨论半导体行业的发展趋势和苹果的策略。",
        "_distance": 0.1,
    },
    {
        "article_id": 4,
        "summary": "英伟达发布H100芯片，苹果是其重要客户。",
        "_distance": 0.15,
    },
    {"article_id": 1, "summary": "介绍苹果公司的最新技术和产品。", "_distance": 0.2},
]

# 模拟的重排模型分数 (分数越高越相关)
MOCK_RERANK_SCORES = [0.1, 0.9, 0.5]  # 假设输入的顺序是 [id=3, id=4, id=1]


@pytest.fixture
def mock_config_manager():
    """模拟配置管理器。"""
    with patch("uncocoon.retriever.get_config_manager") as mock_get_config:
        mock_config = MagicMock()
        # 默认禁用重排器
        mock_config.get.return_value = False
        mock_get_config.return_value = mock_config
        yield mock_config


@pytest.fixture
def mock_database_class():
    """模拟Database类。"""
    with patch("uncocoon.retriever.Database") as mock_db_class:
        mock_db_instance = MagicMock()
        mock_db_instance.get_all_articles_for_indexing.return_value = (
            MOCK_ARTICLES_FOR_INDEXING
        )
        mock_db_class.return_value = mock_db_instance
        yield mock_db_class


@pytest.fixture
def mock_lancedb_table():
    """模拟一个LanceDB的Table对象。"""
    mock_table = MagicMock()
    mock_table.name = "mock_table"
    mock_table.search.return_value.limit.return_value.to_list.return_value = (
        MOCK_VECTOR_RESULTS
    )
    return mock_table


@pytest.fixture
def mock_vector_store(mock_lancedb_table):
    """模拟一个VectorStore对象。"""
    mock_vs = MagicMock(spec=VectorStore)
    mock_vs.table = mock_lancedb_table
    # 模拟 query_similar_articles 返回文章ID列表
    mock_vs.query_similar_articles.return_value = [
        res["article_id"] for res in MOCK_VECTOR_RESULTS
    ]
    return mock_vs


@pytest.fixture
def mock_cross_encoder():
    """模拟CrossEncoder模型。"""
    with patch("uncocoon.retriever.CrossEncoder") as mock_encoder_class:
        mock_encoder_instance = MagicMock()
        mock_encoder_instance.predict.return_value = MOCK_RERANK_SCORES
        mock_encoder_class.return_value = mock_encoder_instance
        yield mock_encoder_class


def test_search_reranker_disabled(
    mock_config_manager, mock_database_class, mock_vector_store, mock_cross_encoder
):
    """测试当reranker被禁用时，返回的是混合检索的结果。"""
    retriever = HybridRetriever(vector_store=mock_vector_store)
    results = retriever.search("苹果 半导体", k=3)

    # 验证CrossEncoder没有被调用
    mock_cross_encoder.assert_not_called()

    # 验证返回结果数量为 k
    assert len(results) == 3

    # 验证返回的是融合后的结果，没有 rerank_score
    assert "rerank_score" not in results[0]
    assert "fusion_score" in results[0]


def test_search_reranker_enabled(
    mock_config_manager, mock_database_class, mock_vector_store, mock_cross_encoder
):
    """测试当reranker被启用时，返回的是重排后的结果。"""
    # 模拟启用reranker的配置
    mock_config_manager.get.side_effect = lambda key, default: {
        "retriever.reranker.enabled": True,
        "retriever.reranker.model": "dummy-model",
    }.get(key, default)

    retriever = HybridRetriever(vector_store=mock_vector_store)
    results = retriever.search("苹果 半导体", k=3, rerank_k=2)

    # 验证CrossEncoder被正确调用
    mock_cross_encoder.assert_called_once_with("dummy-model")
    mock_cross_encoder.return_value.predict.assert_called_once()

    # 验证返回结果数量为 rerank_k
    assert len(results) == 2

    # 验证结果是根据rerank_score排序的
    # MOCK_RERANK_SCORES = [0.1, 0.9, 0.5] -> 排序后应该是 [id=4, id=1, id=3]
    # 混合检索的结果顺序是 [id=3, id=4, id=1]
    # predict的输入pairs是 [[query, summary_of_3], [query, summary_of_4],
    # [query, summary_of_1]]
    # 对应的分数是 [0.1, 0.9, 0.5]
    # 所以重排后的顺序应该是 id=4, id=1, id=3
    result_ids = [res["article_id"] for res in results]
    assert result_ids[0] == 4  # 得分0.9
    assert result_ids[1] == 1  # 得分0.5

    # 验证结果包含rerank_score
    assert "rerank_score" in results[0]
    assert results[0]["rerank_score"] > results[1]["rerank_score"]


def test_retriever_initialization(
    mock_config_manager, mock_database_class, mock_vector_store
):
    """测试HybridRetriever的初始化过程。"""
    retriever = HybridRetriever(vector_store=mock_vector_store)

    # 验证数据库被调用以获取文档
    mock_database_class.assert_called_once()
    mock_database_class.return_value.get_all_articles_for_indexing.assert_called_once()

    # 验证BM25索引已经建立
    assert retriever.bm25_index is not None
    assert len(retriever.documents_map) == len(MOCK_ARTICLES_FOR_INDEXING)
    assert retriever.documents_map[1]["summary"] == "介绍苹果公司的最新技术和产品。"
