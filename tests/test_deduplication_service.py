import unittest
from unittest.mock import MagicMock, patch

from uncocoon.storage.database import Database
from uncocoon.storage.deduplication_db import DeduplicationService, LinkDeduplicator


class TestDeduplicationService(unittest.TestCase):
    """
    为 DeduplicationService 及其组件编写的单元测试。
    """

    @patch("uncocoon.storage.deduplication_db._DeduplicationCache._initialize_hashes")
    def setUp(self, mock_initialize_hashes):
        """在每个测试用例运行前，设置模拟对象和被测试实例。"""
        # 阻止 _DeduplicationCache 在初始化时真的去调用数据库
        mock_initialize_hashes.return_value = None

        self.mock_db = MagicMock(spec=Database)
        self.mock_link_dedup = MagicMock(spec=LinkDeduplicator)

        self.dedup_service = DeduplicationService(database=self.mock_db, link_deduplicator=self.mock_link_dedup)

    def test_duplicate_by_link(self):
        """测试：当链接已存在时，应立即判定为重复。"""
        self.mock_link_dedup.link_exists.return_value = True

        is_dup = self.dedup_service.is_duplicate(link="http://exists.com", content="any content")

        self.assertTrue(is_dup)
        self.mock_link_dedup.link_exists.assert_called_once_with("http://exists.com")
        # 确认内容检查逻辑未被执行
        self.assertEqual(len(self.dedup_service.content_cache.hash_queue), 0)

    def test_duplicate_by_content_exact_match(self):
        """测试：链接是新的，但内容完全相同时，应判定为重复。"""
        self.mock_link_dedup.link_exists.return_value = False

        original_content = "这是一条关于中国经济的重要新闻"
        self.dedup_service.add_to_cache(original_content)

        # 使用完全相同的内容进行检查
        is_dup = self.dedup_service.is_duplicate(link="http://new-link.com", content=original_content)

        self.assertTrue(is_dup, "Expected True for exact content match")

    def test_new_article_is_not_duplicate(self):
        """测试：当链接和内容都是全新的，应判定为不重复。"""
        self.mock_link_dedup.link_exists.return_value = False
        self.dedup_service.add_to_cache("关于美国科技股的报道")

        is_dup = self.dedup_service.is_duplicate(link="http://new-link.com", content="欧洲天气异常炎热")

        self.assertFalse(is_dup)

    def test_add_to_cache(self):
        """测试：add_to_cache 方法能成功将新内容添加到缓存。"""
        self.mock_link_dedup.link_exists.return_value = False
        self.assertEqual(len(self.dedup_service.content_cache.hash_queue), 0)

        new_content = "一条将被缓存的新闻"
        self.dedup_service.add_to_cache(new_content)

        self.assertEqual(len(self.dedup_service.content_cache.hash_queue), 1)
        # 验证添加进去的内容是否能被匹配到
        is_dup = self.dedup_service.is_duplicate(link="http://another-new-link.com", content=new_content)
        self.assertTrue(is_dup)

    def test_cache_initialization(self):
        """测试：服务在启动时，能从数据库正确加载文章并初始化缓存。"""
        # 安排：模拟数据库返回一篇初始文章
        initial_articles = [{"title": "数据库里的老新闻", "summary": "这是初始化时就该加载的内容"}]
        self.mock_db.get_latest_articles_for_dedupe.return_value = initial_articles

        # 动作：手动调用初始化方法
        # 我们不再创建一个新实例，而是直接在现有的 service 上测试初始化逻辑
        self.dedup_service.content_cache._initialize_hashes()

        # 断言：缓存中应该已经有1个指纹了
        self.assertEqual(len(self.dedup_service.content_cache.hash_queue), 1)

        # 断言：用完全相同的内容去检查，应该立即命中缓存
        self.mock_link_dedup.link_exists.return_value = False
        is_dup = self.dedup_service.is_duplicate(
            link="http://some-new-link.com", content="数据库里的老新闻 这是初始化时就该加载的内容"
        )
        self.assertTrue(is_dup, "Expected True after cache initialization")


if __name__ == "__main__":
    unittest.main()
