# /Users/carpediem/project/SmartBrief/database.py

import sqlite3
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

# Import the shared logger
from smartbrief.logger_config import logger
from smartbrief.config import config_manager

class Database:
    """
    负责所有与 SQLite 数据库的交互。

    该类封装了所有 SQL 查询，为应用程序的其余部分提供了一组
    清晰、易于使用的方法来持久化和检索新闻文章数据。
    """

    def __init__(self):
        """
        初始化 Database 实例。
        """
        db_config = config_manager.get("database", {})
        self.db_path = db_config.get("path", "smartbrief.db")
        self._create_connection()

    def _create_connection(self):
        """
        创建到 SQLite 数据库的连接。
        """
        try:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            # 设置 row_factory 以便将查询结果作为类似字典的对象访问
            self.conn.row_factory = sqlite3.Row
        except sqlite3.Error as e:
            logger.error(f"数据库连接错误: {e}")
            raise

    def initialize_db(self):
        """
        初始化数据库，如果 'articles' 表不存在，则创建它。
        """
        try:
            with self.conn:
                self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS articles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL,
                        link TEXT NOT NULL UNIQUE,
                        published_time DATETIME NOT NULL,
                        importance TEXT, -- Changed to allow NULL
                        summary TEXT,
                        entities TEXT, -- Stored as a JSON string
                        prompt_tokens INTEGER DEFAULT 0,
                        completion_tokens INTEGER DEFAULT 0,
                        is_sent_in_briefing BOOLEAN DEFAULT 0,
                        is_sent_as_alert BOOLEAN DEFAULT 0,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                # Create a new table for usage statistics
                self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS usage_stats (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_type TEXT NOT NULL, -- e.g., 'article_processing', 'briefing_analysis'
                        prompt_tokens INTEGER NOT NULL,
                        completion_tokens INTEGER NOT NULL,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            logger.info(f"数据库 '{self.db_path}' 初始化成功。")
        except sqlite3.Error as e:
            logger.error(f"数据库初始化时出错: {e}")

    def article_exists(self, link: str) -> bool:
        """
        检查具有给定链接的文章是否已存在于数据库中。

        Args:
            link (str): 要检查的文章链接。

        Returns:
            bool: 如果文章存在，则返回 True，否则返回 False。
        """
        try:
            cursor = self.conn.execute("SELECT 1 FROM articles WHERE link = ?", (link,))
            return cursor.fetchone() is not None
        except sqlite3.Error as e:
            logger.error(f"检查文章是否存在时出错: {e}")
            return False # Assume it doesn't exist on error

    def save_full_article(self, article_data: Dict[str, Any], llm_result: Dict[str, Any], usage_data: Dict[str, int]) -> Optional[int]:
        """
        将经过 LLM 处理的文章完整信息保存到数据库。
        Args:
            article_data (Dict[str, Any]): 包含文章基本信息的字典 (title, link, published_date, content)。
            llm_result (Dict[str, Any]): 包含 LLM 处理结果的字典 (importance, summary, entities)。
            usage_data (Dict[str, int]): 包含 token 使用情况的字典 (prompt_tokens, completion_tokens)。
        Returns:
            Optional[int]: 如果成功插入，返回新文章的 ID，否则返回 None。
        """
        sql = ''' INSERT INTO articles(title, link, published_time, importance, summary, entities, prompt_tokens, completion_tokens)
                  VALUES(?,?,?,?,?,?,?,?)'''
        try:
            entities_json = json.dumps(llm_result.get("entities", []), ensure_ascii=False)
            
            cursor = self.conn.cursor()
            cursor.execute(sql, (
                article_data['title'],
                article_data['link'],
                article_data['published_date'],
                llm_result['importance'],
                llm_result['summary'],
                entities_json,
                usage_data.get('prompt_tokens', 0),
                usage_data.get('completion_tokens', 0)
            ))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            logger.warning(f"文章已存在 (IntegrityError): {article_data['link']}")
            return None
        except sqlite3.Error as e:
            logger.error(f"保存完整文章时出错: {e}")
            return None

    def save_usage_stats(self, task_type: str, prompt_tokens: int, completion_tokens: int):
        """
        保存一次 API 调用的 token 使用情况。
        """
        sql = ''' INSERT INTO usage_stats(task_type, prompt_tokens, completion_tokens)
                  VALUES(?,?,?)'''
        try:
            with self.conn:
                self.conn.execute(sql, (task_type, prompt_tokens, completion_tokens))
        except sqlite3.Error as e:
            logger.error(f"保存 token 使用情况时出错: {e}")

    def get_unsent_articles_for_briefing(self) -> List[Dict[str, Any]]:
        """
        获取所有未在定时简报中发送过的重要性为高、中、低的文章。

        Returns:
            List[Dict[str, Any]]: 一个文章字典的列表。
        """
        try:
            cursor = self.conn.execute(
                "SELECT * FROM articles WHERE is_sent_in_briefing = 0 ORDER BY importance, published_time DESC",
            )
            # 将 sqlite3.Row 对象转换为标准的字典
            articles = []
            for row in cursor.fetchall():
                article = dict(row)
                if article.get('entities'):
                    try:
                        article['entities'] = json.loads(article['entities'])
                    except json.JSONDecodeError:
                        logger.warning(f"解码文章 ID {article['id']} 的实体时出错: {article['entities']}")
                        article['entities'] = [] # Fallback to empty list
                else:
                    article['entities'] = []
                articles.append(article)
            return articles
        except sqlite3.Error as e:
            logger.error(f"获取未发送文章时出错: {e}")
            return []

    def get_top_important_unsent_articles(self) -> List[Dict[str, Any]]:
        """
        获取未推送的所有新闻中，按重要性排序的前五条新闻。

        Returns:
            List[Dict[str, Any]]: 一个包含新闻标题、简介和链接的字典列表。
        """
        try:
            cursor = self.conn.execute("""
                SELECT title, summary, link
                FROM articles
                WHERE is_sent_in_briefing = 0 AND is_sent_as_alert = 0
                ORDER BY
                    CASE importance
                        WHEN '高' THEN 1
                        WHEN '中' THEN 2
                        WHEN '低' THEN 3
                        ELSE 4
                    END,
                    published_time DESC
                LIMIT 5
            """)
            # 将 sqlite3.Row 对象转换为标准的字典
            articles = [dict(row) for row in cursor.fetchall()]
            return articles
        except sqlite3.Error as e:
            logger.error(f"获取 top 5 重要未发送文章时出错: {e}")
            return []

    def mark_article_as_sent(self, article_id: int, sent_type: str):
        """
        根据发送类型（简报或即时提醒），将文章标记为已发送。

        Args:
            article_id (int): 要更新的文章的 ID。
            sent_type (str): 发送的类型, 必须是 'briefing' 或 'alert'。

        Raises:
            ValueError: 如果 sent_type 无效。
        """
        if sent_type == 'briefing':
            field_to_update = "is_sent_in_briefing"
        elif sent_type == 'alert':
            field_to_update = "is_sent_as_alert"
        else:
            raise ValueError("sent_type 必须是 'briefing' 或 'alert'")

        sql = f''' UPDATE articles
                  SET {field_to_update} = 1
                  WHERE id = ? '''
        try:
            with self.conn:
                self.conn.execute(sql, (article_id,))
        except sqlite3.Error as e:
            logger.error(f"标记文章为已发送时出错: {e}")

    def get_article_stats(self) -> Dict[str, int]:
        """
        获取数据库中文章的统计信息。

        Returns:
            Dict[str, int]: 包含总条目数、已推送条目数和未推送条目数的字典。
        """
        stats = {
            "total_articles": 0,
            "sent_articles": 0,
            "unsent_articles": 0
        }
        try:
            cursor = self.conn.execute("SELECT COUNT(*) FROM articles")
            stats["total_articles"] = cursor.fetchone()[0]

            cursor = self.conn.execute("SELECT COUNT(*) FROM articles WHERE is_sent_in_briefing = 1 OR is_sent_as_alert = 1")
            stats["sent_articles"] = cursor.fetchone()[0]

            stats["unsent_articles"] = stats["total_articles"] - stats["sent_articles"]

        except sqlite3.Error as e:
            logger.error(f"获取文章统计信息时出错: {e}")
        return stats

    def delete_old_articles(self, days: int):
        """
        删除指定天数之前的所有文章。

        Args:
            days (int): 要删除的天数阈值。例如，如果为 30，则删除 30 天前的文章。
        """
        try:
            # Calculate the cutoff date
            cutoff_date = datetime.now() - timedelta(days=days)
            # Convert to string format compatible with SQLite DATETIME
            cutoff_date_str = cutoff_date.strftime('%Y-%m-%d %H:%M:%S')

            with self.conn:
                cursor = self.conn.execute(
                    "DELETE FROM articles WHERE published_time < ?",
                    (cutoff_date_str,)
                )
                deleted_count = cursor.rowcount
                logger.info(f"已删除 {deleted_count} 篇 {days} 天前的旧文章。")
        except sqlite3.Error as e:
            logger.error(f"删除旧文章时出错: {e}")

    def close(self):
        """
        关闭数据库连接。
        """
        if self.conn:
            self.conn.close()
