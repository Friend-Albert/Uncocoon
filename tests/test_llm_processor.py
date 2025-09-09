# tests/test_llm_processor.py

import json
import unittest
from unittest.mock import MagicMock, patch

import pytest

from uncocoon.llm_processor import LLMConnectionError, LLMProcessor


@pytest.fixture(scope="function")
def processor_instance_and_mock_side_effect():
    """创建一个用于测试的 LLMProcessor 实例，并模拟其所有外部依赖。"""
    mock_config_manager = MagicMock()

    def mock_get_side_effect(key, default=None):
        configs = {
            "text_model": {
                "api_key": "test_key",
                "base_url": "https://test.com",
                "model_name": "test_model",
                "concurrent_requests": 3,
            },
        }
        return configs.get(key, default)

    mock_config_manager.get.side_effect = mock_get_side_effect

    with (
        patch(
            "uncocoon.llm_processor.get_config_manager",
            return_value=mock_config_manager,
        ),
        patch("uncocoon.llm_processor.requests.get") as mock_requests_get,
        patch("uncocoon.llm_processor.trafilatura.extract") as mock_trafilatura_extract,
    ):
        # 配置 requests.get 的模拟
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.text = "<html><body>Mocked HTML</body></html>"
        mock_requests_get.return_value = mock_response

        # 配置 trafilatura.extract 的模拟
        mock_trafilatura_extract.return_value = (
            "This is the mocked full text of the article."
        )

        with patch("builtins.open", unittest.mock.mock_open(read_data="dummy prompt")):
            processor = LLMProcessor()
            processor.reset_stat()

            call_count = 0

            def mock_create_side_effect(
                model, messages, response_format=None, extra_body=None, temperature=None
            ):
                nonlocal call_count
                current_mock_result = mock_create_side_effect.results[call_count]
                call_count += 1

                if current_mock_result.get("status") == "error":
                    raise LLMConnectionError(
                        current_mock_result.get("error", "Unknown LLM Error")
                    )

                mock_response = MagicMock()
                mock_response.choices = [MagicMock()]
                mock_response.choices[0].message.content = json.dumps(
                    current_mock_result["result"]
                )
                mock_response.usage = MagicMock()
                mock_response.usage.prompt_tokens = current_mock_result["usage"][
                    "prompt_tokens"
                ]
                mock_response.usage.completion_tokens = current_mock_result["usage"][
                    "completion_tokens"
                ]
                return mock_response

            mock_client_instance = MagicMock()
            mock_client_instance.chat.completions.create.side_effect = (
                mock_create_side_effect
            )
            processor.client = mock_client_instance

            yield processor, mock_create_side_effect


@pytest.mark.parametrize(
    (
        "test_id",
        "mock_articles",
        "mock_single_results",
        "expected_processed_len",
        "expected_usage",
        "expected_stats",
    ),
    [
        (
            "perfect_path",
            [
                {
                    "title": f"Article {i}",
                    "summary": f"Summary for {i}",
                    "link": f"http://example.com/{i}",
                }
                for i in range(3)
            ],
            [  # 3篇文章，前两篇高/中重要性（2次LLM调用），
                # 第三篇低重要性（1次LLM调用） = 5次调用
                # Article 0 (High) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "高"},
                    "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                },
                # Article 0 (High) -> Stage 2
                {
                    "status": "processed",
                    "result": {"importance": "高", "summary": "..."},
                    "usage": {"prompt_tokens": 15, "completion_tokens": 25},
                },
                # Article 1 (Medium) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "中"},
                    "usage": {"prompt_tokens": 11, "completion_tokens": 21},
                },
                # Article 1 (Medium) -> Stage 2
                {
                    "status": "processed",
                    "result": {"importance": "中", "summary": "..."},
                    "usage": {"prompt_tokens": 16, "completion_tokens": 26},
                },
                # Article 2 (Low) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "低"},
                    "usage": {"prompt_tokens": 12, "completion_tokens": 22},
                },
            ],
            3,  # 预期返回3篇文章 (高, 中, 低)
            {
                "prompt_tokens": 64,
                "completion_tokens": 114,
            },  # (10+15+11+16+12), (20+25+21+26+22)
            {"ignore": 0, "low": 1, "medium": 1, "high": 1},
        ),
        (
            "mixed_results",
            [
                {
                    "title": f"Article {i}",
                    "summary": f"Summary for {i}",
                    "link": f"http://example.com/{i}",
                }
                for i in range(5)
            ],
            [  # 5篇文章: 低(1), 忽略(1), 错误(1), 高(2), 忽略(1) = 6次调用
                # Article 0 (Low) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "低"},
                    "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                },
                # Article 1 (Ignore) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "不重要"},
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5},
                },
                # Article 2 (Error) -> Stage 1
                {"status": "error", "error": Exception("LLM API Error")},
                # Article 3 (High) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "高"},
                    "usage": {"prompt_tokens": 12, "completion_tokens": 22},
                },
                # Article 3 (High) -> Stage 2
                {
                    "status": "processed",
                    "result": {"importance": "高", "summary": "..."},
                    "usage": {"prompt_tokens": 18, "completion_tokens": 28},
                },
                # Article 4 (Ignore) -> Stage 1
                {
                    "status": "processed",
                    "result": {"importance": "不重要"},
                    "usage": {"prompt_tokens": 6, "completion_tokens": 6},
                },
            ],
            2,  # 预期返回2篇文章 (Low, High)
            {
                "prompt_tokens": 51,
                "completion_tokens": 81,
            },  # (10+5+12+18+6), (20+5+22+28+6)
            {"ignore": 2, "low": 1, "medium": 0, "high": 1},
        ),
        (
            "all_fail",
            [
                {
                    "title": f"Article {i}",
                    "summary": f"Summary for {i}",
                    "link": f"http://example.com/{i}",
                }
                for i in range(2)
            ],
            [  # 2篇文章，全部在阶段1失败
                {"status": "error", "error": Exception("Timeout")},
                {"status": "error", "error": Exception("Invalid Response")},
            ],
            0,  # 预期返回0篇
            {"prompt_tokens": 0, "completion_tokens": 0},
            {"ignore": 0, "low": 0, "medium": 0, "high": 0},
        ),
        (
            "empty_list",
            [],
            [],
            0,
            {"prompt_tokens": 0, "completion_tokens": 0},
            {"ignore": 0, "low": 0, "medium": 0, "high": 0},
        ),
    ],
)
def test_process_batch_scenarios(
    processor_instance_and_mock_side_effect,
    test_id,
    mock_articles,
    mock_single_results,
    expected_processed_len,
    expected_usage,
    expected_stats,
):
    (
        processor_instance,
        mock_create_side_effect,
    ) = processor_instance_and_mock_side_effect
    mock_create_side_effect.results = mock_single_results

    processed_articles = []
    for article in mock_articles:
        try:
            result, usage, content = processor_instance.process_single_article(article)
            if result:
                processed_articles.append(result)
        except LLMConnectionError:
            pass

    assert len(processed_articles) == expected_processed_len

    total_usage, article_stats = processor_instance.get_stat()
    assert total_usage == expected_usage
    assert article_stats == expected_stats
