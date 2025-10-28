"""仓储模块测试 - 工厂类

该模块测试仓储工厂类的功能，包括仓储实例创建、
连接验证、类型支持等功能。
"""

from unittest.mock import Mock, patch

import pytest

from uncocoon.exceptions import ConnectionError
from uncocoon.repositories.factory import RepositoryFactory
from uncocoon.repositories.interfaces import ArticleRepository, BriefingRepository, TrendRepository
from uncocoon.storage.database import Database


class TestRepositoryFactory:
    """RepositoryFactory测试"""

    def test_create_article_repository(self):
        """测试创建文章仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            with patch("uncocoon.repositories.factory.SqliteArticleRepository") as mock_repo_class:
                mock_repo_instance = Mock(spec=ArticleRepository)
                mock_repo_class.return_value = mock_repo_instance

                result = RepositoryFactory.create_article_repository(mock_db)

                mock_repo_class.assert_called_once_with(mock_db)
                mock_logger.debug.assert_called_once_with("创建文章仓储实例")
                assert result == mock_repo_instance

    def test_create_trend_repository(self):
        """测试创建趋势仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            with patch("uncocoon.repositories.factory.SqliteTrendRepository") as mock_repo_class:
                mock_repo_instance = Mock(spec=TrendRepository)
                mock_repo_class.return_value = mock_repo_instance

                result = RepositoryFactory.create_trend_repository(mock_db)

                mock_repo_class.assert_called_once_with(mock_db)
                mock_logger.debug.assert_called_once_with("创建趋势仓储实例")
                assert result == mock_repo_instance

    def test_create_briefing_repository(self):
        """测试创建简报仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            with patch("uncocoon.repositories.factory.SqliteBriefingRepository") as mock_repo_class:
                mock_repo_instance = Mock(spec=BriefingRepository)
                mock_repo_class.return_value = mock_repo_instance

                result = RepositoryFactory.create_briefing_repository(mock_db)

                mock_repo_class.assert_called_once_with(mock_db)
                mock_logger.debug.assert_called_once_with("创建简报仓储实例")
                assert result == mock_repo_instance

    def test_create_all_repositories(self):
        """测试创建所有仓储实例"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            with patch("uncocoon.repositories.factory.SqliteArticleRepository") as mock_article_repo:
                with patch("uncocoon.repositories.factory.SqliteTrendRepository") as mock_trend_repo:
                    with patch("uncocoon.repositories.factory.SqliteBriefingRepository") as mock_briefing_repo:
                        # 设置模拟实例
                        mock_article_instance = Mock(spec=ArticleRepository)
                        mock_trend_instance = Mock(spec=TrendRepository)
                        mock_briefing_instance = Mock(spec=BriefingRepository)

                        mock_article_repo.return_value = mock_article_instance
                        mock_trend_repo.return_value = mock_trend_instance
                        mock_briefing_repo.return_value = mock_briefing_instance

                        result = RepositoryFactory.create_all_repositories(mock_db)

                        # 验证所有仓储都被创建
                        mock_article_repo.assert_called_once_with(mock_db)
                        mock_trend_repo.assert_called_once_with(mock_db)
                        mock_briefing_repo.assert_called_once_with(mock_db)

                        # 验证返回结果
                        assert "article" in result
                        assert "trend" in result
                        assert "briefing" in result
                        assert result["article"] == mock_article_instance
                        assert result["trend"] == mock_trend_instance
                        assert result["briefing"] == mock_briefing_instance

                        mock_logger.info.assert_called_once_with("创建所有仓储实例")

    def test_create_repository_by_type_article(self):
        """测试根据类型创建文章仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.SqliteArticleRepository") as mock_repo_class:
            mock_repo_instance = Mock(spec=ArticleRepository)
            mock_repo_class.return_value = mock_repo_instance

            result = RepositoryFactory.create_repository_by_type("article", mock_db)

            mock_repo_class.assert_called_once_with(mock_db)
            assert result == mock_repo_instance

    def test_create_repository_by_type_trend(self):
        """测试根据类型创建趋势仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.SqliteTrendRepository") as mock_repo_class:
            mock_repo_instance = Mock(spec=TrendRepository)
            mock_repo_class.return_value = mock_repo_instance

            result = RepositoryFactory.create_repository_by_type("trend", mock_db)

            mock_repo_class.assert_called_once_with(mock_db)
            assert result == mock_repo_instance

    def test_create_repository_by_type_briefing(self):
        """测试根据类型创建简报仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.SqliteBriefingRepository") as mock_repo_class:
            mock_repo_instance = Mock(spec=BriefingRepository)
            mock_repo_class.return_value = mock_repo_instance

            result = RepositoryFactory.create_repository_by_type("briefing", mock_db)

            mock_repo_class.assert_called_once_with(mock_db)
            assert result == mock_repo_instance

    def test_create_repository_by_type_invalid(self):
        """测试根据无效类型创建仓储"""
        mock_db = Mock(spec=Database)

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            result = RepositoryFactory.create_repository_by_type("invalid_type", mock_db)

            assert result is None
            mock_logger.warning.assert_called_once_with("不支持的仓储类型: invalid_type")

    def test_validate_database_connection_success(self):
        """测试数据库连接验证 - 成功"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            result = RepositoryFactory.validate_database_connection(mock_db)

            assert result is True
            mock_db.conn.execute.assert_called_once_with("SELECT 1")
            mock_logger.debug.assert_called_once_with("数据库连接验证成功")

    def test_validate_database_connection_failure(self):
        """测试数据库连接验证 - 失败"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.side_effect = Exception("连接失败")

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            result = RepositoryFactory.validate_database_connection(mock_db)

            assert result is False
            mock_logger.error.assert_called_once()

    def test_factory_method_return_types(self):
        """测试工厂方法返回类型正确性"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        # 测试各个创建方法的返回类型
        with patch("uncocoon.repositories.factory.SqliteArticleRepository") as mock_article_class:
            mock_article_class.return_value = Mock(spec=ArticleRepository)
            article_repo = RepositoryFactory.create_article_repository(mock_db)
            assert hasattr(article_repo, "save_article")  # ArticleRepository接口的方法

        with patch("uncocoon.repositories.factory.SqliteTrendRepository") as mock_trend_class:
            mock_trend_class.return_value = Mock(spec=TrendRepository)
            trend_repo = RepositoryFactory.create_trend_repository(mock_db)
            assert hasattr(trend_repo, "save_trend")  # TrendRepository接口的方法

        with patch("uncocoon.repositories.factory.SqliteBriefingRepository") as mock_briefing_class:
            mock_briefing_class.return_value = Mock(spec=BriefingRepository)
            briefing_repo = RepositoryFactory.create_briefing_repository(mock_db)
            assert hasattr(briefing_repo, "save_briefing")  # BriefingRepository接口的方法

    def test_factory_singleton_behavior(self):
        """测试工厂不维护单例状态"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        with patch("uncocoon.repositories.factory.SqliteArticleRepository") as mock_repo_class:
            # 每次调用都应该创建新实例
            mock_repo_class.return_value = Mock(spec=ArticleRepository)

            RepositoryFactory.create_article_repository(mock_db)
            RepositoryFactory.create_article_repository(mock_db)

            # 验证每次都调用构造函数
            assert mock_repo_class.call_count == 2
            # 验证调用参数正确
            mock_repo_class.assert_called_with(mock_db)

    def test_factory_error_handling(self):
        """测试工厂错误处理"""
        mock_db = Mock(spec=Database)

        # 模拟仓储创建失败
        with patch("uncocoon.repositories.factory.SqliteArticleRepository") as mock_repo_class:
            mock_repo_class.side_effect = Exception("创建失败")

            with pytest.raises(Exception):
                RepositoryFactory.create_article_repository(mock_db)

    def test_factory_parameter_validation(self):
        """测试工厂参数验证"""
        # 测试None参数会被BaseRepository转换为ConnectionError
        with pytest.raises(ConnectionError):
            RepositoryFactory.create_article_repository(None)

    def test_factory_logging_levels(self):
        """测试工厂日志级别"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        with patch("uncocoon.repositories.factory.logger") as mock_logger:
            # 创建单个仓储应该使用debug级别
            RepositoryFactory.create_article_repository(mock_db)
            mock_logger.debug.assert_called()

            mock_logger.reset_mock()

            # 创建所有仓储应该使用info级别
            RepositoryFactory.create_all_repositories(mock_db)
            mock_logger.info.assert_called()

    def test_factory_integration_with_interfaces(self):
        """测试工厂与接口的集成"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        # 创建所有仓储
        repositories = RepositoryFactory.create_all_repositories(mock_db)

        # 验证返回的仓储都实现了正确的接口
        assert isinstance(repositories["article"], ArticleRepository)
        assert isinstance(repositories["trend"], TrendRepository)
        assert isinstance(repositories["briefing"], BriefingRepository)

        # 验证接口的完整性
        article_repo = repositories["article"]
        assert hasattr(article_repo, "save_article")
        assert hasattr(article_repo, "get_unsent_articles_for_briefing")
        assert hasattr(article_repo, "mark_article_as_sent")

        trend_repo = repositories["trend"]
        assert hasattr(trend_repo, "save_trend")
        assert hasattr(trend_repo, "get_all_trends")
        assert hasattr(trend_repo, "apply_time_decay")

        briefing_repo = repositories["briefing"]
        assert hasattr(briefing_repo, "save_briefing")
        assert hasattr(briefing_repo, "get_latest_briefing")
        assert hasattr(briefing_repo, "delete_expired_briefings")
