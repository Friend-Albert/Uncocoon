"""仓储模块测试 - 接口定义

该模块测试仓储接口的定义和抽象方法的正确性，
确保接口契约的完整性。
"""

from abc import ABC
from datetime import datetime
from typing import List, Optional

import pytest

from uncocoon.repositories.interfaces import ArticleRepository, BriefingRepository, TrendRepository
from uncocoon.repositories.models import Article, Briefing, Trend


class TestArticleRepositoryInterface:
    """ArticleRepository接口测试"""

    def test_interface_is_abstract(self):
        """测试ArticleRepository是抽象基类"""
        assert issubclass(ArticleRepository, ABC)
        # 验证不能直接实例化抽象类
        with pytest.raises(TypeError):
            ArticleRepository()

    def test_interface_has_required_methods(self):
        """测试接口包含所有必需的抽象方法"""
        required_methods = [
            "save_article",
            "get_unsent_articles_for_briefing",
            "get_unsent_articles_for_report",
            "mark_article_as_sent",
            "get_article_by_id",
            "get_articles_by_importance",
            "get_articles_by_date_range",
            "delete_old_articles",
            "get_old_article_ids",
            "get_article_statistics",
        ]

        for method_name in required_methods:
            assert hasattr(ArticleRepository, method_name)
            method = getattr(ArticleRepository, method_name)
            assert getattr(method, "__isabstractmethod__", True), f"{method_name} 应该是抽象方法"

    def test_method_signatures(self):
        """测试方法的签名定义"""
        # 检查save_article方法签名
        save_article = ArticleRepository.save_article
        assert save_article.__annotations__["article"] is not None
        assert save_article.__annotations__.get("return") is int

        # 检查get_unsent_articles_for_briefing方法签名
        get_unsent = ArticleRepository.get_unsent_articles_for_briefing
        assert get_unsent.__annotations__.get("return") == List[Article]

        # 检查mark_article_as_sent方法签名
        mark_sent = ArticleRepository.mark_article_as_sent
        assert mark_sent.__annotations__["article_id"] is int
        assert mark_sent.__annotations__["send_type"] is str
        assert mark_sent.__annotations__.get("return") is bool

        # 检查get_article_by_id方法签名
        get_by_id = ArticleRepository.get_article_by_id
        assert get_by_id.__annotations__["article_id"] is int
        assert get_by_id.__annotations__.get("return") == Optional[Article]

        get_old_ids = ArticleRepository.get_old_article_ids
        assert get_old_ids.__annotations__["retention_days"] is int
        assert get_old_ids.__annotations__.get("return") == List[int]

    def test_interface_documentation(self):
        """测试接口方法有适当的文档字符串"""
        methods_to_check = [
            "save_article",
            "get_unsent_articles_for_briefing",
            "mark_article_as_sent",
            "get_article_by_id",
        ]

        for method_name in methods_to_check:
            method = getattr(ArticleRepository, method_name)
            docstring = method.__doc__
            assert docstring is not None, f"{method_name} 应该有文档字符串"
            assert len(docstring.strip()) > 10, f"{method_name} 的文档字符串应该有意义"


class TestTrendRepositoryInterface:
    """TrendRepository接口测试"""

    def test_interface_is_abstract(self):
        """测试TrendRepository是抽象基类"""
        assert issubclass(TrendRepository, ABC)
        # 验证不能直接实例化抽象类
        with pytest.raises(TypeError):
            TrendRepository()

    def test_interface_has_required_methods(self):
        """测试接口包含所有必需的抽象方法"""
        required_methods = [
            "save_trend",
            "get_all_trends",
            "update_trend_score",
            "apply_time_decay",
            "get_coldest_trends",
            "delete_trend",
        ]

        for method_name in required_methods:
            assert hasattr(TrendRepository, method_name)
            method = getattr(TrendRepository, method_name)
            assert getattr(method, "__isabstractmethod__", True), f"{method_name} 应该是抽象方法"

    def test_method_signatures(self):
        """测试方法的签名定义"""
        # 检查save_trend方法签名
        save_trend = TrendRepository.save_trend
        assert save_trend.__annotations__["name"] is str
        assert save_trend.__annotations__["score"] is float
        assert save_trend.__annotations__.get("return") is bool

        # 检查get_all_trends方法签名
        get_all = TrendRepository.get_all_trends
        assert get_all.__annotations__["sort_by"] is str
        assert get_all.__annotations__["limit"] is int
        assert get_all.__annotations__.get("return") == List[Trend]

        # 检查apply_time_decay方法签名
        apply_decay = TrendRepository.apply_time_decay
        assert apply_decay.__annotations__["decay_factor"] is float
        assert apply_decay.__annotations__.get("return") is int


class TestBriefingRepositoryInterface:
    """BriefingRepository接口测试"""

    def test_interface_is_abstract(self):
        """测试BriefingRepository是抽象基类"""
        assert issubclass(BriefingRepository, ABC)
        # 验证不能直接实例化抽象类
        with pytest.raises(TypeError):
            BriefingRepository()

    def test_interface_has_required_methods(self):
        """测试接口包含所有必需的抽象方法"""
        required_methods = [
            "save_briefing",
            "get_latest_briefing",
            "get_briefing_by_id",
            "get_briefing_by_topic",
            "delete_expired_briefings",
            "get_briefings_by_date_range",
        ]

        for method_name in required_methods:
            assert hasattr(BriefingRepository, method_name)
            method = getattr(BriefingRepository, method_name)
            assert getattr(method, "__isabstractmethod__", True), f"{method_name} 应该是抽象方法"

    def test_method_signatures(self):
        """测试方法的签名定义"""
        # 检查save_briefing方法签名
        save_briefing = BriefingRepository.save_briefing
        assert save_briefing.__annotations__["briefing"] is not None
        assert save_briefing.__annotations__.get("return") is int

        # 检查get_latest_briefing方法签名
        get_latest = BriefingRepository.get_latest_briefing
        assert get_latest.__annotations__.get("return") == Optional[Briefing]

        # 检查get_briefing_by_id方法签名
        get_by_id = BriefingRepository.get_briefing_by_id
        assert get_by_id.__annotations__["briefing_id"] is int
        assert get_by_id.__annotations__.get("return") == Optional[Briefing]

        # 检查delete_expired_briefings方法签名
        delete_expired = BriefingRepository.delete_expired_briefings
        assert delete_expired.__annotations__["days"] is int
        assert delete_expired.__annotations__.get("return") is int


class TestInterfaceConsistency:
    """接口一致性测试"""

    def test_interface_naming_consistency(self):
        """测试接口命名的一致性"""
        # 所有仓储接口都应该以Repository结尾
        interfaces = [ArticleRepository, TrendRepository, BriefingRepository]

        for interface in interfaces:
            assert interface.__name__.endswith("Repository"), f"{interface.__name__} 应该以Repository结尾"

    def test_method_return_type_consistency(self):
        """测试方法返回类型的一致性"""
        # 保存方法通常返回bool或ID
        article_save = ArticleRepository.save_article
        trend_save = TrendRepository.save_trend
        briefing_save = BriefingRepository.save_briefing

        assert article_save.__annotations__.get("return") in [int, bool]
        assert trend_save.__annotations__.get("return") == bool
        assert briefing_save.__annotations__.get("return") in [int, bool]

        # 获取单个对象的方法通常返回Optional[T]
        get_article = ArticleRepository.get_article_by_id
        get_briefing = BriefingRepository.get_briefing_by_id
        get_latest = BriefingRepository.get_latest_briefing

        assert get_article.__annotations__.get("return") == Optional[Article]
        assert get_briefing.__annotations__.get("return") == Optional[Briefing]
        assert get_latest.__annotations__.get("return") == Optional[Briefing]

    def test_delete_method_consistency(self):
        """测试删除方法的一致性"""
        article_delete = ArticleRepository.delete_old_articles
        briefing_delete = BriefingRepository.delete_expired_briefings
        trend_delete = TrendRepository.delete_trend

        # 删除方法通常返回删除的数量或成功状态
        assert article_delete.__annotations__.get("return") is int
        assert briefing_delete.__annotations__.get("return") is int
        assert trend_delete.__annotations__.get("return") is bool

    def test_query_method_parameter_consistency(self):
        """测试查询方法参数的一致性"""
        # 分页查询通常有limit参数
        get_all_trends = TrendRepository.get_all_trends
        get_articles = ArticleRepository.get_articles_by_importance

        assert get_all_trends.__annotations__["limit"] is int
        assert get_articles.__annotations__["limit"] is int

        # 日期范围查询通常有开始和结束日期参数
        get_articles_by_date = ArticleRepository.get_articles_by_date_range
        get_briefings_by_date = BriefingRepository.get_briefings_by_date_range

        get_articles_by_date_annotations = get_articles_by_date.__annotations__
        get_briefings_by_date_annotations = get_briefings_by_date.__annotations__

        assert get_articles_by_date_annotations["start_date"] == datetime
        assert get_articles_by_date_annotations["end_date"] == datetime
        assert get_briefings_by_date_annotations["start_date"] == datetime
        assert get_briefings_by_date_annotations["end_date"] == datetime
