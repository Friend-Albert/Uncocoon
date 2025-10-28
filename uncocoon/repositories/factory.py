"""仓储工厂

该模块提供了仓储实例的创建和管理功能，使用工厂模式来统一
仓储的创建过程，确保依赖注入的一致性和可配置性。
"""

from typing import Any, Dict, Optional

from uncocoon.logger_config import logger
from uncocoon.repositories.interfaces import ArticleRepository, BriefingRepository, TrendRepository
from uncocoon.repositories.sqlite_repository import (
    SqliteArticleRepository,
    SqliteBriefingRepository,
    SqliteTrendRepository,
)
from uncocoon.storage.database import Database


class RepositoryFactory:
    """仓储工厂类，负责创建和配置仓储实例"""

    @staticmethod
    def create_article_repository(database: Database) -> ArticleRepository:
        """
        创建文章仓储实例

        Args:
            database: 数据库实例

        Returns:
            ArticleRepository: 文章仓储实例
        """
        logger.debug("创建文章仓储实例")
        return SqliteArticleRepository(database)

    @staticmethod
    def create_trend_repository(database: Database) -> TrendRepository:
        """
        创建趋势仓储实例

        Args:
            database: 数据库实例

        Returns:
            TrendRepository: 趋势仓储实例
        """
        logger.debug("创建趋势仓储实例")
        return SqliteTrendRepository(database)

    @staticmethod
    def create_briefing_repository(database: Database) -> BriefingRepository:
        """
        创建简报仓储实例

        Args:
            database: 数据库实例

        Returns:
            BriefingRepository: 简报仓储实例
        """
        logger.debug("创建简报仓储实例")
        return SqliteBriefingRepository(database)

    @staticmethod
    def create_all_repositories(database: Database) -> Dict[str, Any]:
        """
        创建所有仓储实例

        Args:
            database: 数据库实例

        Returns:
            Dict[str, Any]: 包含所有仓储实例的字典
        """
        logger.info("创建所有仓储实例")
        return {
            "article": RepositoryFactory.create_article_repository(database),
            "trend": RepositoryFactory.create_trend_repository(database),
            "briefing": RepositoryFactory.create_briefing_repository(database),
        }

    @staticmethod
    def create_repository_by_type(repository_type: str, database: Database) -> Optional[Any]:
        """
        根据类型创建仓储实例

        Args:
            repository_type: 仓储类型 ("article", "trend", "briefing")
            database: 数据库实例

        Returns:
            Optional[Any]: 仓储实例，如果类型不支持则返回None
        """
        repository_map = {
            "article": RepositoryFactory.create_article_repository,
            "trend": RepositoryFactory.create_trend_repository,
            "briefing": RepositoryFactory.create_briefing_repository,
        }

        creator = repository_map.get(repository_type)
        if creator:
            return creator(database)
        else:
            logger.warning(f"不支持的仓储类型: {repository_type}")
            return None

    @staticmethod
    def validate_database_connection(database: Database) -> bool:
        """
        验证数据库连接

        Args:
            database: 数据库实例

        Returns:
            bool: 连接是否有效
        """
        try:
            # 尝试执行简单查询验证连接
            database.conn.execute("SELECT 1")
            logger.debug("数据库连接验证成功")
            return True
        except Exception as e:
            logger.error(f"数据库连接验证失败: {e}")
            return False
