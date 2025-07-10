# /Users/carpediem/project/SmartBrief/tests/test_data_fetcher.py

import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime
from time import mktime, struct_time
import os

from smartbrief.data_fetcher import DataFetcher

# --- Helper Functions for Mocks --- #

def create_mock_feed(feed_data):
    """Creates a MagicMock object that simulates a parsed feedparser feed."""
    feed = MagicMock()
    feed.bozo = feed_data.get("bozo", 0)
    feed.bozo_exception = feed_data.get("bozo_exception", None)
    feed.feed = feed_data.get("feed", {})
    
    entries = []
    for entry_data in feed_data.get("entries", []):
        entry = MagicMock()
        # Allow both attribute and dictionary-style access
        entry.get.side_effect = entry_data.get
        for key, value in entry_data.items():
            setattr(entry, key, value)
            if key == 'published_parsed' and value:
                entry.published_parsed = struct_time(value)
            elif key == 'published_parsed':
                entry.published_parsed = None
        entries.append(entry)
    
    feed.entries = entries
    return feed

# --- Mock Data --- #

MOCK_FEEDS_DATA = {
    "http://test.com/success_feed": {
        "bozo": 0,
        "feed": {"title": "Successful Feed"},
        "entries": [
            {
                "title": "Test Title 1",
                "link": "http://test.com/article1",
                "summary": "This is a summary with <b>HTML</b> tags.",
                "description": "",
                "published_parsed": (2023, 1, 1, 12, 0, 0, 6, 1, 0),
            },
            {
                "title": "Another Test Title 2",
                "link": "http://test.com/article2",
                "summary": "",
                "description": "This is a description for an article about AI.",
                "published_parsed": (2023, 1, 2, 12, 0, 0, 0, 2, 0),
            },
        ],
    },
    "http://test.com/keyword_feed": {
        "bozo": 0,
        "feed": {"title": "Keyword Feed"},
        "entries": [
            {
                "title": "Article about Python",
                "link": "http://test.com/python-article",
                "summary": "This article discusses the benefits of Python.",
                "description": "",
                "published_parsed": (2023, 1, 3, 12, 0, 0, 1, 3, 0),
            },
        ],
    },
    "http://test.com/malformed_feed": {
        "bozo": 1,
        "bozo_exception": "It's not XML.",
        "feed": {},
        "entries": [],
    },
    "http://test.com/empty_feed": {
        "bozo": 0,
        "feed": {"title": "Empty Feed"},
        "entries": [],
    },
}

# --- Mock Request Response --- #

class MockResponse:
    def __init__(self, content, status_code=200, encoding='utf-8'):
        self.content = content.encode(encoding)
        self.status_code = status_code
        self.encoding = encoding

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP Error {self.status_code}")

# --- Test Cases --- #

class TestDataFetcher(unittest.TestCase):

    def setUp(self):
        self.mock_dedup_db = MagicMock()
        self.config = {
            "rss_feeds": list(MOCK_FEEDS_DATA.keys()) + ["http://test.com/failed_request"],
            "filter_keywords": [],
        }
        self.fetcher = DataFetcher(self.config, self.mock_dedup_db)

    def test_init(self):
        self.assertEqual(self.fetcher.rss_feeds, self.config["rss_feeds"])
        self.assertEqual(self.fetcher.filter_keywords, [])
        self.assertEqual(self.fetcher.deduplication_db, self.mock_dedup_db)

    def test_clean_html_content(self):
        self.assertEqual(self.fetcher._clean_html_content("<p>Hello</p>"), "Hello")
        self.assertEqual(self.fetcher._clean_html_content("Text with &nbsp; &amp; &lt;"), "Text with   & <")
        self.assertEqual(self.fetcher._clean_html_content("No HTML here."), "No HTML here.")
        self.assertEqual(self.fetcher._clean_html_content(""), "")
        self.assertEqual(self.fetcher._clean_html_content(None), "")

    def test_article_passes_filter(self):
        self.assertTrue(self.fetcher._article_passes_filter("any content"))
        self.fetcher.filter_keywords = ["Python", "AI"]
        self.assertTrue(self.fetcher._article_passes_filter("An article about python programming."))
        self.assertTrue(self.fetcher._article_passes_filter("The future of Ai."))
        self.assertFalse(self.fetcher._article_passes_filter("A story about Java."))

    @patch('requests.get')
    @patch('feedparser.parse')
    def test_check_feeds(self, mock_parse, mock_get):
        def get_side_effect(url, **kwargs):
            if url == "http://test.com/failed_request":
                raise Exception("Network Error")
            return MockResponse("<rss></rss>")

        def parse_side_effect(content):
            url = mock_get.call_args[0][0]
            if url in MOCK_FEEDS_DATA:
                 return create_mock_feed(MOCK_FEEDS_DATA[url])
            return create_mock_feed({}) # Default for successful request but no data

        mock_get.side_effect = get_side_effect
        mock_parse.side_effect = parse_side_effect

        successful, failed = self.fetcher.check_feeds()

        self.assertEqual(len(successful), 3)
        self.assertEqual(len(failed), 2)
        self.assertIn("http://test.com/success_feed", successful)
        self.assertIn("http://test.com/malformed_feed", failed)
        self.assertIn("http://test.com/failed_request", failed)

    @patch('requests.get')
    @patch('feedparser.parse')
    def test_get_new_articles_success_no_filter(self, mock_parse, mock_get):
        def get_side_effect(url, **kwargs):
            if url == "http://test.com/failed_request":
                raise Exception("Connection Error")
            return MockResponse(f"content for {url}")

        mock_get.side_effect = get_side_effect
        mock_parse.side_effect = lambda content: create_mock_feed(MOCK_FEEDS_DATA[content.replace("content for ", "")])
        self.mock_dedup_db.link_exists.return_value = False

        articles = self.fetcher.get_new_articles()

        self.assertEqual(len(articles), 3)
        self.assertEqual(articles[0]['title'], "Test Title 1")
        self.assertEqual(articles[0]['link'], "http://test.com/article1")
        self.assertEqual(articles[0]['summary'], "This is a summary with HTML tags.")
        self.assertEqual(articles[0]['published_date'], datetime.fromtimestamp(mktime(struct_time((2023, 1, 1, 12, 0, 0, 6, 1, 0)))))

    @patch('requests.get')
    @patch('feedparser.parse')
    def test_get_new_articles_with_filtering(self, mock_parse, mock_get):
        def get_side_effect(url, **kwargs):
            if url == "http://test.com/failed_request":
                raise Exception("Connection Error")
            return MockResponse(f"content for {url}")

        mock_get.side_effect = get_side_effect
        mock_parse.side_effect = lambda content: create_mock_feed(MOCK_FEEDS_DATA[content.replace("content for ", "")])
        self.mock_dedup_db.link_exists.return_value = False
        self.fetcher.filter_keywords = ["Python", "AI"]

        articles = self.fetcher.get_new_articles()

        self.assertEqual(len(articles), 2)
        titles = {a['title'] for a in articles}
        self.assertIn("Article about Python", titles)
        self.assertIn("Another Test Title 2", titles)

    @patch('requests.get')
    @patch('feedparser.parse')
    def test_get_new_articles_with_deduplication(self, mock_parse, mock_get):
        def get_side_effect(url, **kwargs):
            if url == "http://test.com/failed_request":
                raise Exception("Connection Error")
            return MockResponse(f"content for {url}")

        mock_get.side_effect = get_side_effect
        mock_parse.side_effect = lambda content: create_mock_feed(MOCK_FEEDS_DATA[content.replace("content for ", "")])
        self.mock_dedup_db.link_exists.side_effect = lambda link: link == "http://test.com/article1"

        articles = self.fetcher.get_new_articles()

        self.assertEqual(len(articles), 2)
        self.assertNotIn("http://test.com/article1", [a['link'] for a in articles])

    @patch('requests.get')
    def test_get_new_articles_request_fails(self, mock_get):
        mock_get.side_effect = Exception("Connection Error")
        articles = self.fetcher.get_new_articles()
        self.assertEqual(len(articles), 0)

    # --- Integration Test --- #
    @unittest.skipIf(os.environ.get("NO_INTEGRATION_TESTS"), "Skipping integration tests")
    def test_get_new_articles_with_real_feed(self):
        """
        Integration test: Fetches articles from a real, live RSS feed.
        This test makes a real network request and should be used cautiously.
        """
        # --- Arrange ---
        real_feed_config = {
            "rss_feeds": ["https://feedx.net/rss/thepaper.xml"],
            "filter_keywords": []
        }
        # We need a real deduplication_db mock for this test
        dedup_db_mock = MagicMock()
        dedup_db_mock.link_exists.return_value = False

        fetcher = DataFetcher(real_feed_config, dedup_db_mock)

        # --- Act ---
        try:
            fetcher.check_feeds()
            articles = fetcher.get_new_articles()
        except Exception as e:
            self.fail(f"Fetching from real RSS feed failed with an exception: {e}")

        # --- Assert ---
        self.assertIsInstance(articles, list)
        if articles:
            first_article = articles[0]
            self.assertIn("title", first_article)
            self.assertIn("link", first_article)
            self.assertIn("content", first_article)
            self.assertIn("published_date", first_article)
            self.assertIsInstance(first_article["title"], str)
            self.assertIsInstance(first_article["link"], str)
            self.assertIsInstance(first_article["published_date"], datetime)
            print(f"Successfully fetched {len(articles)} articles from the live feed.")
        else:
            print("Live feed was empty or could not be parsed, which is a valid state.")

if __name__ == '__main__':
    import os
    unittest.main(argv=['first-arg-is-ignored'], exit=False)
