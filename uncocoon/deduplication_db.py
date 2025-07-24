import sqlite3
from datetime import datetime, timedelta

from pytz import timezone

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger


class DeduplicationDB:
    """
    负责所有与去重 SQLite 数据库的交互。
    该数据库仅用于存储已处理文章的链接，以防止重复处理。
    """

    def __init__(self, config_manager=None):
        """
        初始化 DeduplicationDB 实例。

        Args:
            config_manager: 配置管理器实例。主要用于测试中的依赖注入。
        """
        if config_manager is None:
            config_manager = get_config_manager()

        dedup_config = config_manager.get("deduplication_db", {})
        self.db_path = dedup_config.get("path", "dedup.db")
        self._create_connection()
        self.initialize_db()

    def _create_connection(self):
        """
        创建到 SQLite 数据库的连接。
        """
        try:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
        except sqlite3.Error as e:
            logger.error(f"去重数据库连接错误: {e}")
            raise

    def initialize_db(self):
        """
        初始化去重数据库，如果 'processed_links' 表不存在，则创建它。
        """
        try:
            with self.conn:
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS processed_links (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        link TEXT NOT NULL UNIQUE,
                        processed_at DATETIME
                    )
                """
                )
            logger.info(f"去重数据库 '{self.db_path}' 初始化成功。")
        except sqlite3.Error as e:
            logger.error(f"去重数据库初始化时出错: {e}")

    def add_link(self, link: str) -> bool:
        """
        将文章链接添加到去重数据库。
        Args:
            link (str): 要添加的文章链接。
        Returns:
            bool: 如果成功添加，返回 True，如果链接已存在，返回 False。
        """
        sql = "INSERT INTO processed_links(link, processed_at) VALUES(?,?)"
        try:
            with self.conn:
                beijing_tz = timezone("Asia/Shanghai")
                now_beijing = datetime.now(beijing_tz)
                self.conn.execute(
                    sql, (link, now_beijing.strftime("%Y-%m-%d %H:%M:%S"))
                )
            return True
        except sqlite3.IntegrityError:
            # 链接已存在
            return False
        except sqlite3.Error as e:
            logger.error(f"添加链接到去重数据库时出错: {e}")
            return False

    def link_exists(self, link: str) -> bool:
        """
        检查链接是否已存在于去重数据库中。
        Args:
            link (str): 要检查的文章链接。
        Returns:
            bool: 如果链接存在，则返回 True，否则返回 False。
        """
        try:
            cursor = self.conn.execute(
                "SELECT 1 FROM processed_links WHERE link = ?", (link,)
            )
            return cursor.fetchone() is not None
        except sqlite3.Error as e:
            logger.error(f"检查链接是否存在于去重数据库时出错: {e}")
            return False

    def delete_old_links(self, days: int):
        """
        删除指定天数之前的所有链接。
        Args:
            days (int): 要删除的天数阈值。例如，如果为 30，则删除 30 天前的链接。
        """
        try:
            beijing_tz = timezone("Asia/Shanghai")
            cutoff_date = datetime.now(beijing_tz) - timedelta(days=days)
            cutoff_date_str = cutoff_date.strftime("%Y-%m-%d %H:%M:%S")

            with self.conn:
                cursor = self.conn.execute(
                    "DELETE FROM processed_links WHERE processed_at < ?",
                    (cutoff_date_str,),
                )
                deleted_count = cursor.rowcount
                logger.info(
                    f"已从去重数据库删除 {deleted_count} 条 {days} 天前的旧链接。"
                )
        except sqlite3.Error as e:
            logger.error(f"删除去重数据库旧链接时出错: {e}")

    def close(self):
        """
        关闭去重数据库连接。
        """
        if self.conn:
            self.conn.close()
