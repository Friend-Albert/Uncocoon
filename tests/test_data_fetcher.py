import unittest
from unittest.mock import MagicMock, patch

import requests  # 修复 NameError

from uncocoon.services.data_fetcher import DataFetcher
from uncocoon.storage.deduplication_db import DeduplicationService

# --- 模拟数据 ---
# 修复了第二篇文章的标题，使其不包含 "important"
FAKE_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>Test Feed</title>
  <item>
    <title>Article 1: An Important Story</title>
    <link>http://test.com/article1</link>
    <summary>Summary of the important story.</summary>
    <pubDate>Fri, 12 Sep 2025 00:00:00 GMT</pubDate>
  </item>
  <item>
    <title>Article 2: A Different Story</title>
    <link>http://test.com/article2</link>
    <summary>Summary of other news.</summary>
    <pubDate>Fri, 12 Sep 2025 01:00:00 GMT</pubDate>
  </item>
</channel>
</rss>"""

FAKE_RSS_XML_WITH_DUPLICATES = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>Test Feed</title>
  <item>
    <title>Article 1: An Important Story</title>
    <link>http://test.com/article1</link>
    <summary>Summary of the important story.</summary>
  </item>
  <item>
    <title>Article 1 Repeated</title>
    <link>http://test.com/article1</link>
    <summary>This is a duplicate link.</summary>
  </item>
</channel>
</rss>"""


def mock_config_side_effect(config_data):
    """一个辅助函数，用于创建更智能的 get_config_manager 模拟"""

    def side_effect(key, default=None):
        return config_data.get(key, default)

    return side_effect


class TestDataFetcher(unittest.TestCase):
    """DataFetcher 的单元测试"""

    def setUp(self):
        self.mock_dedup_service = MagicMock(spec=DeduplicationService)
        self.fetcher = DataFetcher(deduplication_service=self.mock_dedup_service)

    @patch("uncocoon.services.data_fetcher.requests.get")
    @patch("uncocoon.services.data_fetcher.get_config_manager")
    def test_fetch_and_parse_articles_successfully(self, mock_get_config, mock_requests_get):
        """测试：成功获取并解析一个全新的RSS源"""
        # 安排
        mock_config_manager = MagicMock()
        mock_config_manager.get.side_effect = mock_config_side_effect(
            {"rss_feeds": ["http://fake-rss.com/feed"], "filter_keywords": []}
        )
        mock_get_config.return_value = mock_config_manager

        mock_response = MagicMock()
        mock_response.content = FAKE_RSS_XML.encode("utf-8")
        mock_response.encoding = "utf-8"
        mock_requests_get.return_value = mock_response
        self.mock_dedup_service.is_duplicate.return_value = False

        # 动作
        articles = self.fetcher.get_new_articles()

        # 断言
        self.assertEqual(len(articles), 2)
        self.assertEqual(articles[0]["title"], "Article 1: An Important Story")
        self.assertEqual(self.mock_dedup_service.is_duplicate.call_count, 2)
        self.assertEqual(self.mock_dedup_service.add_to_cache.call_count, 2)

    @patch("uncocoon.services.data_fetcher.requests.get")
    @patch("uncocoon.services.data_fetcher.get_config_manager")
    def test_duplicate_article_is_skipped(self, mock_get_config, mock_requests_get):
        """测试：如果去重服务判定为重复，则跳过文章"""
        # 安排
        mock_config_manager = MagicMock()
        mock_config_manager.get.side_effect = mock_config_side_effect(
            {"rss_feeds": ["http://fake-rss.com/feed"], "filter_keywords": []}
        )
        mock_get_config.return_value = mock_config_manager

        mock_response = MagicMock()
        mock_response.content = FAKE_RSS_XML.encode("utf-8")
        mock_response.encoding = "utf-8"
        mock_requests_get.return_value = mock_response
        self.mock_dedup_service.is_duplicate.side_effect = [True, False]

        # 动作
        articles = self.fetcher.get_new_articles()

        # 断言
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["title"], "Article 2: A Different Story")
        self.assertEqual(self.mock_dedup_service.is_duplicate.call_count, 2)
        self.assertEqual(self.mock_dedup_service.add_to_cache.call_count, 1)

    @patch("uncocoon.services.data_fetcher.requests.get")
    @patch("uncocoon.services.data_fetcher.get_config_manager")
    def test_keyword_filter_works(self, mock_get_config, mock_requests_get):
        """测试：关键词过滤正常工作"""
        # 安排
        mock_config_manager = MagicMock()
        mock_config_manager.get.side_effect = mock_config_side_effect(
            {"rss_feeds": ["http://fake-rss.com/feed"], "filter_keywords": ["Important"]}
        )
        mock_get_config.return_value = mock_config_manager

        mock_response = MagicMock()
        mock_response.content = FAKE_RSS_XML.encode("utf-8")
        mock_response.encoding = "utf-8"
        mock_requests_get.return_value = mock_response
        self.mock_dedup_service.is_duplicate.return_value = False

        # 动作
        articles = self.fetcher.get_new_articles()

        # 断言
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["title"], "Article 1: An Important Story")

    @patch("uncocoon.services.data_fetcher.requests.get")
    @patch("uncocoon.services.data_fetcher.get_config_manager")
    def test_intra_batch_duplicate_is_skipped(self, mock_get_config, mock_requests_get):
        """测试：批次内的重复链接文章被跳过"""
        # 安排
        mock_config_manager = MagicMock()
        mock_config_manager.get.side_effect = mock_config_side_effect(
            {"rss_feeds": ["http://fake-rss.com/feed"], "filter_keywords": []}
        )
        mock_get_config.return_value = mock_config_manager

        mock_response = MagicMock()
        mock_response.content = FAKE_RSS_XML_WITH_DUPLICATES.encode("utf-8")
        mock_response.encoding = "utf-8"
        mock_requests_get.return_value = mock_response
        self.mock_dedup_service.is_duplicate.return_value = False

        # 动作
        articles = self.fetcher.get_new_articles()

        # 断言
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["title"], "Article 1: An Important Story")
        self.mock_dedup_service.is_duplicate.assert_called_once()

    @patch("uncocoon.services.data_fetcher.requests.get")
    @patch("uncocoon.services.data_fetcher.get_config_manager")
    def test_network_error_is_handled(self, mock_get_config, mock_requests_get):
        """测试：当某个源发生网络错误时，程序能继续处理下一个源"""
        # 安排
        mock_config_manager = MagicMock()
        mock_config_manager.get.side_effect = mock_config_side_effect(
            {"rss_feeds": ["http://error.com", "http://ok.com"], "filter_keywords": []}
        )
        mock_get_config.return_value = mock_config_manager

        mock_ok_response = MagicMock()
        mock_ok_response.content = FAKE_RSS_XML.encode("utf-8")
        mock_ok_response.encoding = "utf-8"
        mock_requests_get.side_effect = [requests.exceptions.RequestException, mock_ok_response]
        self.mock_dedup_service.is_duplicate.return_value = False

        # 动作
        articles = self.fetcher.get_new_articles()

        # 断言
        self.assertEqual(len(articles), 2)
        self.assertEqual(mock_requests_get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
