"""仓储模块

该模块提供了数据访问的抽象层，实现了仓储模式（Repository Pattern）。
主要组件：
- 领域模型：定义业务实体对象
- 仓储接口：定义数据访问契约
- 基础仓储：提供通用功能
- SQLite实现：具体的仓储实现
- 工厂类：管理仓储实例创建

使用方式：
# 通过工厂创建仓储
from uncocoon.repositories import RepositoryFactory
from uncocoon.storage.database import Database

db = Database()
article_repo = RepositoryFactory.create_article_repository(db)

# 使用仓储进行数据操作
articles = article_repo.get_unsent_articles_for_briefing()
"""

# 导出领域模型
# 导出基础仓储类
from .base_repository import BaseRepository

# 导出工厂类
from .factory import RepositoryFactory

# 导出仓储接口
from .interfaces import ArticleRepository, BriefingRepository, TrendRepository
from .models import Article, Briefing, Importance, Trend

__all__ = [
    # 领域模型
    "Article",
    "Trend",
    "Briefing",
    "Importance",
    # 仓储接口
    "ArticleRepository",
    "TrendRepository",
    "BriefingRepository",
    # 工厂和基础类
    "RepositoryFactory",
    "BaseRepository",
]
