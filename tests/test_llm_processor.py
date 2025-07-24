# tests/test_llm_processor.py

import unittest
from unittest.mock import MagicMock, patch

import pytest

from uncocoon.llm_processor import LLMProcessor


# 使用 pytest 的 fixture 来创建一个可复用的 LLMProcessor 实例
# scope="function" 意味着每个测试函数都会得到一个全新的实例
@pytest.fixture(scope="function")
def processor_instance():
    """创建一个用于测试的 LLMProcessor 实例，并模拟其所有外部依赖。"""
    with patch("uncocoon.config.config_manager") as mock_config_manager:
        mock_config_manager.get.return_value = {
            "api_key": "test_key",
            "base_url": "https://test.com",
            "model_name": "test_model",
            "concurrent_requests": 3,
        }
        with patch("builtins.open", unittest.mock.mock_open(read_data="dummy prompt")):
            processor = LLMProcessor()
            # 在测试期间重置统计数据，确保测试隔离性
            processor.reset_stat()
            yield processor


# 定义测试场景和预期结果
# 这是 pytest.mark.parametrize 的强大之处，可以用一套代码测试多种情况
@pytest.mark.parametrize(
    """test_id, mock_articles, mock_single_results, expected_processed_len,
    expected_usage, expected_stats""",
    [
        # --- 测试场景 1: 完美路径 ---
        (
            "perfect_path",
            [{"title": f"Article {i}"} for i in range(3)],  # 3篇输入文章
            [  # 3个成功的返回结果
                {
                    "status": "processed",
                    "result": {"importance": "高"},
                    "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                },
                {
                    "status": "processed",
                    "result": {"importance": "中"},
                    "usage": {"prompt_tokens": 11, "completion_tokens": 21},
                },
                {
                    "status": "processed",
                    "result": {"importance": "高"},
                    "usage": {"prompt_tokens": 12, "completion_tokens": 22},
                },
            ],
            3,  # 预期返回3篇处理过的文章
            {"prompt_tokens": 33, "completion_tokens": 63},  # 预期的token总数
            {"ignore": 0, "low": 0, "medium": 1, "high": 2},  # 预期的分类统计
        ),
        # --- 测试场景 2: 混合结果 ---
        (
            "mixed_results",
            [{"title": f"Article {i}"} for i in range(5)],  # 5篇输入文章
            [  # 5个混合的返回结果
                {
                    "status": "processed",
                    "result": {"importance": "低"},
                    "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                },
                {
                    "status": "ignored",
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5},
                },
                {"status": "error", "error": Exception("LLM API Error")},
                {
                    "status": "processed",
                    "result": {"importance": "高"},
                    "usage": {"prompt_tokens": 12, "completion_tokens": 22},
                },
                {
                    "status": "ignored",
                    "usage": {"prompt_tokens": 6, "completion_tokens": 6},
                },
            ],
            2,  # 预期只返回2篇成功处理的文章
            {
                "prompt_tokens": 33,
                "completion_tokens": 53,
            },  # 预期token总数 (error的不算)
            {"ignore": 2, "low": 1, "medium": 0, "high": 1},  # 预期的分类统计
        ),
        # --- 测试场景 3: 全部失败 ---
        (
            "all_fail",
            [{"title": f"Article {i}"} for i in range(2)],  # 2篇输入文章
            [  # 2个失败的返回结果
                {"status": "error", "error": Exception("Timeout")},
                {"status": "error", "error": Exception("Invalid Response")},
            ],
            0,  # 预期返回0篇
            {"prompt_tokens": 0, "completion_tokens": 0},  # 预期token总数为0
            {"ignore": 0, "low": 0, "medium": 0, "high": 0},  # 预期分类统计为0
        ),
        # --- 测试场景 4: 空列表输入 ---
        (
            "empty_list",
            [],  # 空的文章列表
            [],  # mock结果也为空
            0,  # 预期返回0篇
            {"prompt_tokens": 0, "completion_tokens": 0},
            {"ignore": 0, "low": 0, "medium": 0, "high": 0},
        ),
    ],
)
def test_process_batch_scenarios(
    processor_instance,
    test_id,
    mock_articles,
    mock_single_results,
    expected_processed_len,
    expected_usage,
    expected_stats,
):
    """
    一个参数化的测试函数，覆盖多种处理场景。
    """
    # 1. 准备 (Arrange)
    # 使用 MagicMock 的 side_effect 来模拟 process_single_article 的多次调用
    processor_instance.process_single_article = MagicMock(
        side_effect=mock_single_results
    )

    # 2. 执行 (Act)
    processed_articles = processor_instance.process_batch(mock_articles)

    # 3. 验证 (Assert)
    # 使用简单的 assert 语句，这是 pytest 的风格
    assert len(processed_articles) == expected_processed_len

    total_usage, article_stats = processor_instance.get_stat()
    assert total_usage == expected_usage
    assert article_stats == expected_stats
