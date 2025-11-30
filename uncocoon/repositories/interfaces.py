"""仓储接口定义

该模块定义了数据访问的抽象接口，遵循仓储模式（Repository Pattern）。
所有具体的仓储实现都应该实现这些接口，确保数据访问行为的一致性。
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional

from uncocoon.repositories.models import Article, Briefing, Trend


class ArticleRepository(ABC):
    """文章仓储接口"""

    @abstractmethod
    def save_article(self, article: Article) -> int:
        """
        保存文章，返回文章ID

        Args:
            article: 文章对象

        Returns:
            int: 保存的文章ID

        Raises:
            DatabaseError: 数据库操作失败时抛出
        """
        pass

    @abstractmethod
    def get_unsent_articles_for_briefing(self) -> List[Article]:
        """
        获取未发送简报的文章列表

        Returns:
            List[Article]: 未发送简报的文章列表
        """
        pass

    @abstractmethod
    def get_unsent_articles_for_report(self) -> List[Article]:
        """
        获取未发送报告的文章列表

        Returns:
            List[Article]: 未发送报告的文章列表
        """
        pass

    @abstractmethod
    def mark_article_as_sent(self, article_id: int, send_type: str) -> bool:
        """
        标记文章为已发送

        Args:
            article_id: 文章ID
            send_type: 发送类型 ("briefing" 或 "report")

        Returns:
            bool: 标记是否成功
        """
        pass

    @abstractmethod
    def get_article_by_id(self, article_id: int) -> Optional[Article]:
        """
        根据ID获取文章

        Args:
            article_id: 文章ID

        Returns:
            Optional[Article]: 文章对象，如果不存在则返回None
        """
        pass

    @abstractmethod
    def get_articles_by_importance(self, importance: str, limit: int = 10) -> List[Article]:
        """
        根据重要性获取文章

        Args:
            importance: 重要性级别
            limit: 返回数量限制

        Returns:
            List[Article]: 指定重要性的文章列表
        """
        pass

    @abstractmethod
    def get_articles_by_date_range(self, start_date: datetime, end_date: datetime) -> List[Article]:
        """
        根据日期范围获取文章

        Args:
            start_date: 开始日期
            end_date: 结束日期

        Returns:
            List[Article]: 指定日期范围内的文章列表
        """
        pass

    @abstractmethod
    def delete_old_articles(self, retention_days: int) -> int:
        """
        删除旧文章

        Args:
            retention_days: 保留天数

        Returns:
            int: 删除的文章数量
        """
        pass

    @abstractmethod
    def get_old_article_ids(self, retention_days: int) -> List[int]:
        """
        获取即将被删除的旧文章ID列表

        Args:
            retention_days: 保留天数

        Returns:
            List[int]: 旧文章ID列表
        """
        pass

    @abstractmethod
    def get_article_statistics(self) -> Dict[str, Any]:
        """
        获取文章统计信息

        Returns:
            Dict[str, Any]: 统计信息字典
        """
        pass


class TrendRepository(ABC):
    """趋势仓储接口"""

    @abstractmethod
    def save_trend(self, name: str, score: float) -> bool:
        """
        保存或更新趋势

        Args:
            name: 趋势名称
            score: 趋势分数

        Returns:
            bool: 保存是否成功
        """
        pass

    @abstractmethod
    def get_all_trends(self, sort_by: str = "score", limit: int = 20) -> List[Trend]:
        """
        获取所有趋势

        Args:
            sort_by: 排序字段 ("score" 或 "last_updated")
            limit: 返回数量限制

        Returns:
            List[Trend]: 趋势列表
        """
        pass

    @abstractmethod
    def update_trend_score(self, name: str, delta_score: float) -> bool:
        """
        更新趋势分数

        Args:
            name: 趋势名称
            delta_score: 分数增量

        Returns:
            bool: 更新是否成功
        """
        pass

    @abstractmethod
    def apply_time_decay(self, decay_factor: float) -> int:
        """
        应用时间衰减

        Args:
            decay_factor: 衰减因子 (0 < decay_factor < 1)

        Returns:
            int: 影响的行数
        """
        pass

    @abstractmethod
    def get_coldest_trends(self, limit: int) -> List[str]:
        """
        获取最冷的趋势名称列表

        Args:
            limit: 返回数量限制

        Returns:
            List[str]: 趋势名称列表
        """
        pass

    @abstractmethod
    def delete_trend(self, name: str) -> bool:
        """
        删除趋势

        Args:
            name: 趋势名称

        Returns:
            bool: 删除是否成功
        """
        pass


class BriefingRepository(ABC):
    """简报仓储接口"""

    @abstractmethod
    def save_briefing(self, briefing: Briefing) -> int:
        """
        保存简报

        Args:
            briefing: 简报对象

        Returns:
            int: 保存的简报ID
        """
        pass

    @abstractmethod
    def get_latest_briefing(self) -> Optional[Briefing]:
        """
        获取最新简报

        Returns:
            Optional[Briefing]: 最新简报，如果不存在则返回None
        """
        pass

    @abstractmethod
    def get_briefing_by_id(self, briefing_id: int) -> Optional[Briefing]:
        """
        根据ID获取简报

        Args:
            briefing_id: 简报ID

        Returns:
            Optional[Briefing]: 简报对象，如果不存在则返回None
        """
        pass

    @abstractmethod
    def get_briefing_by_topic(self, topic: str) -> Optional[Briefing]:
        """
        根据主题获取简报

        Args:
            topic: 简报主题

        Returns:
            Optional[Briefing]: 简报对象，如果不存在则返回None
        """
        pass

    @abstractmethod
    def delete_expired_briefings(self, days: int) -> int:
        """
        删除过期简报

        Args:
            days: 保留天数

        Returns:
            int: 删除的简报数量
        """
        pass

    @abstractmethod
    def get_briefings_by_date_range(self, start_date: datetime, end_date: datetime) -> List[Briefing]:
        """
        根据日期范围获取简报

        Args:
            start_date: 开始日期
            end_date: 结束日期

        Returns:
            List[Briefing]: 指定日期范围内的简报列表
        """
        pass
