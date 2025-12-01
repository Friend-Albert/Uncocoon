import sqlite3
from collections import deque
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import jieba
from pytz import timezone
from simhash import Simhash

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger

if TYPE_CHECKING:
    from uncocoon.storage.database import Database


class LinkDeduplicator:
    """
    一个基于独立SQLite数据库的、持久化的链接去重器。
    """

    def __init__(self, config_manager=None):
        if config_manager is None:
            config_manager = get_config_manager()
        dedup_config = config_manager.get("database", {})
        self.db_path = dedup_config.get("dedup_path", "dedup.db")
        self._create_connection()
        self.initialize_db()

    def _create_connection(self):
        try:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
        except sqlite3.Error as e:
            logger.error(f"链接去重数据库 ({self.db_path}) 连接错误: {e}")
            raise

    def initialize_db(self):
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
        except sqlite3.Error as e:
            logger.error(f"链接去重数据库初始化时出错: {e}")

    def add_link_if_not_exists(self, link: str) -> bool:
        """
        尝试将链接添加到数据库。如果链接已存在，则不添加。

        Args:
            link: 要添加的文章链接。

        Returns:
            bool: 如果链接是新的并成功添加，返回 True；如果链接已存在，返回 False。
        """
        sql = "INSERT OR IGNORE INTO processed_links(link, processed_at) VALUES(?,?)"
        try:
            with self.conn:
                beijing_tz = timezone("Asia/Shanghai")
                now_beijing = datetime.now(beijing_tz)
                cursor = self.conn.execute(sql, (link, now_beijing.strftime("%Y-%m-%d %H:%M:%S")))
                if cursor.rowcount > 0:
                    logger.debug(f"新链接已添加到持久化去重数据库: {link}")
                    return True  # 插入了新行
                else:
                    return False  # 链接已存在
        except sqlite3.Error as e:
            logger.error(f"添加或检查链接到去重数据库时出错: {e}")
            return False  # 出错时，保守地认为链接已存在，避免重复处理

    def has_link(self, link: str) -> bool:
        """仅检查链接是否已存在，不写入。"""
        try:
            cursor = self.conn.execute("SELECT 1 FROM processed_links WHERE link = ? LIMIT 1", (link,))
            return cursor.fetchone() is not None
        except sqlite3.Error as e:
            logger.error(f"检查链接去重数据库时出错: {e}")
            return True  # 保守处理：认为已存在，防止重复

    def delete_old_links(self, days: int):
        try:
            beijing_tz = timezone("Asia/Shanghai")
            cutoff_date = datetime.now(beijing_tz) - timedelta(days=days)
            cutoff_date_str = cutoff_date.strftime("%Y-%m-%d %H:%M:%S")
            with self.conn:
                cursor = self.conn.execute("DELETE FROM processed_links WHERE processed_at < ?", (cutoff_date_str,))
                logger.info(f"已从链接去重数据库删除 {cursor.rowcount} 条 {days} 天前的旧链接。")
        except sqlite3.Error as e:
            logger.error(f"删除链接去重数据库旧链接时出错: {e}")

    def close(self):
        if self.conn:
            self.conn.close()


class _DeduplicationCache:
    """
    一个基于内存的、固定大小的Simhash指纹缓存（内部实现）。
    """

    def __init__(self, database: "Database", size: int = 100, f: int = 64):
        self.database = database
        self.size = size
        self.f = f
        self.hash_queue = deque(maxlen=self.size)
        self._initialize_hashes()

    def _calculate_hash(self, content: str) -> Simhash:
        """统一的Simhash计算方法。"""
        words = jieba.lcut(content)
        return Simhash(words, f=self.f)

    def _initialize_hashes(self):
        logger.info(f"正在初始化内容去重缓存，从主数据库加载最新的 {self.size} 篇文章...")
        try:
            latest_articles = self.database.get_latest_articles_for_dedupe(limit=self.size)
            if not latest_articles:
                logger.warning("主数据库中没有文章可用于初始化内容去重缓存。")
                return
            for article in latest_articles:
                content = f"{article.get('title', '')} {article.get('summary', '')}"
                if content.strip():
                    self.hash_queue.append(self._calculate_hash(content))
            logger.info(f"内容去重缓存初始化成功，已加载 {len(self.hash_queue)} 个指纹。")
        except Exception as e:
            logger.error(f"初始化内容去重缓存时发生错误: {e}", exc_info=True)

    def is_duplicate(self, content: str, threshold: int = 3) -> bool:
        """接收原始内容，计算并比对Simhash。"""
        new_hash = self._calculate_hash(content)
        for existing_hash in self.hash_queue:
            if new_hash.distance(existing_hash) <= threshold:
                return True
        return False

    def add(self, content: str):
        """接收原始内容，计算并添加Simhash到队列。"""
        new_hash = self._calculate_hash(content)
        self.hash_queue.append(new_hash)


class DeduplicationService:
    """
    统一的去重服务（外观类）。
    """

    def __init__(self, database: "Database", link_deduplicator: LinkDeduplicator, cache_size: int = 100):
        logger.info("统一去重服务 (DeduplicationService) 正在初始化...")
        self.database = database
        self.link_deduplicator = link_deduplicator
        self.content_cache = _DeduplicationCache(database, size=cache_size)
        logger.info("统一去重服务初始化完成。")

    def is_duplicate(self, link: str, content: str) -> bool:
        # 阶段一: 链接去重 (仅检查，不写入)
        if self.link_deduplicator.has_link(link):
            logger.debug(f"链接去重命中: {link}")
            return True

        # 阶段二: 内容去重
        if self.content_cache.is_duplicate(content):
            logger.debug(f"内容去重命中: {content[:50]}...")
            return True

        return False

    def mark_processed(self, link: str, content: str):
        """处理成功后，持久化链接并更新内容缓存。"""
        self.link_deduplicator.add_link_if_not_exists(link)
        self.content_cache.add(content)
        logger.debug(f"已标记处理成功，链接持久化并缓存内容: {link}")

    def add_to_cache(self, content: str):
        """保持向后兼容：仅更新内容缓存，不写数据库。"""
        self.content_cache.add(content)
        logger.debug("新内容已添加到去重缓存: %s...", content[:50])
