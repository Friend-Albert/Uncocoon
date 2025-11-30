# /Users/carpediem/project/Uncocoon/smartbrief/database.py

import json
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pytz import timezone

from uncocoon.config import get_config_manager
from uncocoon.exceptions import ConnectionError

# 导入共享的 logger
from uncocoon.logger_config import logger


# --- 新增：解决 DeprecationWarning 的适配器和转换器 ---
def adapt_datetime_format(dt_obj):
    """将 datetime 对象转换为 'YYYY-MM-DD HH:MM:SS' 格式的字符串。"""
    return dt_obj.strftime("%Y-%m-%d %H:%M:%S")


def convert_datetime_format(dt_str_bytes):
    """将 'YYYY-MM-DD HH:MM:S' 格式的字符串转换回 datetime 对象。"""
    return datetime.strptime(dt_str_bytes.decode("utf-8"), "%Y-%m-%d %H:%M:%S")


# 注册适配器和转换器
sqlite3.register_adapter(datetime, adapt_datetime_format)
sqlite3.register_converter("DATETIME", convert_datetime_format)


class Database:
    """
    负责所有与 SQLite 数据库的交互。
    """

    def __init__(self, config_manager: Optional[Any] = None):
        """
        初始化 Database 实例，并确保数据库已初始化。

        Args:
            config_manager (Optional[Any]): 配置管理器实例。
                如果为 None，则会获取全局实例。主要用于测试中的依赖注入。
        """
        # 如果没有提供 config_manager，则获取全局实例
        if config_manager is None:
            config_manager = get_config_manager()

        db_config = config_manager.get("database", {})
        self.db_path = db_config.get("db_path", "uncocoon.db")

        # 检查数据库文件是否存在
        db_existed = os.path.exists(self.db_path)

        # 确保数据库文件所在的目录存在
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir)
            logger.info(f"数据库目录不存在，已创建: {db_dir}")

        self._create_connection()

        # 如果数据库是新创建的，则初始化表结构
        if not db_existed:
            logger.info(f"数据库文件不存在，正在初始化表结构: {self.db_path}")
            self.initialize_db()

    def _create_connection(self):
        """
        创建到 SQLite 数据库的连接，并启用外键支持。
        """
        try:
            # 使用 detect_types 来启用类型检测
            self.conn = sqlite3.connect(
                self.db_path,
                detect_types=sqlite3.PARSE_DECLTYPES,
                check_same_thread=False,
            )
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.conn.row_factory = sqlite3.Row
        except sqlite3.Error as e:
            db_error = ConnectionError(f"数据库连接失败: {e}", database_path=self.db_path, original_error=e)
            logger.error(db_error.get_detailed_message())
            raise db_error

    def initialize_db(self):
        """
        初始化数据库，创建所有需要的表。
        """
        try:
            with self.conn:
                # ... (articles, article_contents, usage_stats 表的创建语句保持不变) ...
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS articles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL,
                        link TEXT NOT NULL UNIQUE,
                        published_time DATETIME NOT NULL,
                        importance TEXT,
                        summary TEXT,
                        entities TEXT,
                        prompt_tokens INTEGER DEFAULT 0,
                        completion_tokens INTEGER DEFAULT 0,
                        is_sent_in_briefing BOOLEAN DEFAULT 0,
                        is_sent_as_alert BOOLEAN DEFAULT 0,
                        created_at DATETIME
                    )
                """
                )
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS article_contents (
                        article_id INTEGER PRIMARY KEY,
                        full_content TEXT NOT NULL,
                        fetched_at DATETIME,
                        FOREIGN KEY(article_id)
                        REFERENCES articles(id) ON DELETE CASCADE
                    )
                """
                )
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS usage_stats (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_type TEXT NOT NULL,
                        prompt_tokens INTEGER NOT NULL,
                        completion_tokens INTEGER NOT NULL,
                        created_at DATETIME
                    )
                """
                )
                # --- 新增：analysis_reports 表 ---
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS analysis_reports (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        topic TEXT NOT NULL,
                        report_content TEXT NOT NULL,
                        source_article_ids TEXT NOT NULL, -- 存储为 JSON 字符串
                        created_at DATETIME
                    )
                """
                )
                # --- 新增：trend_scores 表 ---
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS trend_scores (
                        industry_name TEXT PRIMARY KEY,
                        score REAL NOT NULL,
                        last_updated DATETIME NOT NULL
                    )
                    """
                )
            logger.info(f"数据库 '{self.db_path}' 初始化成功。")
        except sqlite3.Error as e:
            logger.error(f"数据库初始化时出错: {e}")

    def save_analysis_report(self, topic: str, report_content: str, source_article_ids: List[int]) -> Optional[int]:
        """
        将生成的分析报告保存到数据库。

        Args:
            topic (str): 报告的主题。
            report_content (str): 生成的报告全文。
            source_article_ids (List[int]): 用于生成报告的源文章ID列表。

        Returns:
            Optional[int]: 如果成功，返回新报告的ID，否则返回None。
        """
        sql = """ INSERT INTO analysis_reports(
                    topic, report_content, source_article_ids, created_at
                  ) VALUES(?,?,?,?)"""
        try:
            with self.conn:
                source_ids_json = json.dumps(source_article_ids)
                beijing_tz = timezone("Asia/Shanghai")
                now_beijing = datetime.now(beijing_tz)
                cursor = self.conn.execute(
                    sql,
                    (
                        topic,
                        report_content,
                        source_ids_json,
                        now_beijing,
                    ),
                )
                return cursor.lastrowid
        except sqlite3.Error as e:
            logger.error(f"保存分析报告时出错: {e}")
            return None

    def get_analysis_report_by_id(self, report_id: int) -> Optional[Dict[str, Any]]:
        """
        根据ID获取单个分析报告。

        Args:
            report_id (int): 报告的唯一ID。

        Returns:
            Optional[Dict[str, Any]]: 包含报告信息的字典，如果未找到则返回None。
        """
        sql = "SELECT * FROM analysis_reports WHERE id = ?"
        try:
            cursor = self.conn.execute(sql, (report_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
        except sqlite3.Error as e:
            logger.error(f"根据ID获取分析报告时出错: {e}")
            return None

    def get_latest_analysis_report(self) -> Optional[Dict[str, Any]]:
        """
        获取最新的一份分析报告。

        Returns:
            Optional[Dict[str, Any]]: 包含最新报告信息的字典，
                如果表中没有报告则返回None。
        """
        sql = "SELECT * FROM analysis_reports ORDER BY created_at DESC LIMIT 1"
        try:
            cursor = self.conn.execute(sql)
            row = cursor.fetchone()
            return dict(row) if row else None
        except sqlite3.Error as e:
            logger.error(f"获取最新分析报告时出错: {e}")
            return None

    def get_report_by_topic(self, topic: str) -> Optional[Dict[str, Any]]:
        """
        根据其精确主题查找最新的报告。

        Args:
            topic (str): 要查找的报告的精确主题。

        Returns:
            Optional[Dict[str, Any]]: 如果找到，则返回包含报告信息的字典，否则返回None。
        """
        sql = """
            SELECT * FROM analysis_reports WHERE topic = ?
            ORDER BY created_at DESC LIMIT 1
        """
        try:
            cursor = self.conn.execute(sql, (topic,))
            row = cursor.fetchone()
            return dict(row) if row else None
        except sqlite3.Error as e:
            logger.error(f"根据主题获取分析报告时出错: {e}")
            return None

    def find_recent_report_by_topic(self, topic: str, hours: int = 24) -> Optional[Dict[str, Any]]:
        """
        根据主题查找在指定小时内生成的最新报告。

        Args:
            topic (str): 要查找的报告主题。
            hours (int): 时间窗口，以小时为单位。

        Returns:
            Optional[Dict[str, Any]]: 如果找到，返回报告信息的字典，
                否则返回None。
        """
        sql = """
            SELECT * FROM analysis_reports
            WHERE topic = ? AND created_at >= ?
            ORDER BY created_at DESC LIMIT 1
        """
        try:
            beijing_tz = timezone("Asia/Shanghai")
            cutoff_time = datetime.now(beijing_tz) - timedelta(hours=hours)

            cursor = self.conn.execute(sql, (topic, cutoff_time))
            row = cursor.fetchone()
            return dict(row) if row else None
        except sqlite3.Error as e:
            logger.error(f"根据主题查找近期报告时出错: {e}")
            return None

    # ... (其他方法保持不变) ...
    def save_processed_article(
        self,
        article_data: Dict[str, Any],
        llm_result: Dict[str, Any],
        usage_data: Dict[str, int],
        full_content: Optional[str] = None,
    ) -> Optional[int]:
        sql_articles = """ INSERT INTO articles(
                               title, link, published_time, importance, summary,
                               entities, prompt_tokens, completion_tokens, created_at
                           ) VALUES(?,?,?,?,?,?,?,?,?)"""
        sql_contents = """INSERT INTO article_contents(
                            article_id, full_content
                        ) VALUES(?,?)"""
        try:
            with self.conn:
                cursor = self.conn.cursor()
                entities_json = json.dumps(llm_result.get("entities", []), ensure_ascii=False)
                beijing_tz = timezone("Asia/Shanghai")
                now_beijing = datetime.now(beijing_tz)
                cursor.execute(
                    sql_articles,
                    (
                        article_data["title"],
                        article_data["link"],
                        article_data["published_date"],
                        llm_result.get("importance"),
                        llm_result.get("summary"),
                        entities_json,
                        usage_data.get("prompt_tokens", 0),
                        usage_data.get("completion_tokens", 0),
                        now_beijing,
                    ),
                )
                article_id = cursor.lastrowid
                if not article_id:
                    raise sqlite3.Error("插入后获取最后一行ID失败。")
                if full_content:
                    cursor.execute(sql_contents, (article_id, full_content))
            return article_id
        except sqlite3.IntegrityError:
            logger.warning(f"文章已存在 (IntegrityError): {article_data['link']}")
            return None
        except sqlite3.Error as e:
            logger.error(f"保存已处理文章时出错 (事务已回滚): {e}")
            return None

    def get_articles_with_content(self, article_ids: List[int]) -> List[Dict[str, Any]]:
        if not article_ids:
            return []
        placeholders = ", ".join("?" for _ in article_ids)
        sql = f"""
            SELECT a.*, ac.full_content
            FROM articles a
            LEFT JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.id IN ({placeholders})
        """
        try:
            cursor = self.conn.execute(sql, article_ids)
            articles = [dict(row) for row in cursor.fetchall()]
            return articles
        except sqlite3.Error as e:
            logger.error(f"获取文章及其内容时出错: {e}")
            return []

    def article_exists(self, link: str) -> bool:
        try:
            cursor = self.conn.execute("SELECT 1 FROM articles WHERE link = ?", (link,))
            return cursor.fetchone() is not None
        except sqlite3.Error as e:
            logger.error(f"检查文章是否存在时出错: {e}")
            return False

    def save_usage_stats(self, task_type: str, prompt_tokens: int, completion_tokens: int):
        sql = """ INSERT INTO usage_stats(
                    task_type, prompt_tokens, completion_tokens, created_at
                  ) VALUES(?,?,?,?)"""
        try:
            with self.conn:
                beijing_tz = timezone("Asia/Shanghai")
                now_beijing = datetime.now(beijing_tz)
                self.conn.execute(
                    sql,
                    (
                        task_type,
                        prompt_tokens,
                        completion_tokens,
                        now_beijing,
                    ),
                )
        except sqlite3.Error as e:
            logger.error(f"保存 token 使用情况时出错: {e}")

    def get_latest_high_importance_articles(self, n: int = 10) -> List[Dict[str, Any]]:
        """
        返回最近n条重要性为高的新闻的标题、发布时间、链接和摘要。

        Args:
            n (int): 要返回的文章数量。

        Returns:
            List[Dict[str, Any]]: 包含文章信息的字典列表。
        """
        sql = """
            SELECT title, published_time, link, summary
            FROM articles
            WHERE importance = '高'
            ORDER BY published_time DESC
            LIMIT ?
        """
        try:
            cursor = self.conn.execute(sql, (n,))
            articles = [dict(row) for row in cursor.fetchall()]
            return articles
        except sqlite3.Error as e:
            logger.error(f"获取最近 {n} 条重要性为高的文章时出错: {e}")
            return []

    def get_article_stats(self) -> Dict[str, int]:
        stats = {"total_articles": 0, "sent_articles": 0, "unsent_articles": 0}
        try:
            cursor = self.conn.execute("SELECT COUNT(*) FROM articles")
            stats["total_articles"] = cursor.fetchone()[0]
            cursor = self.conn.execute(
                "SELECT COUNT(*) FROM articles WHERE is_sent_in_briefing = 1 OR is_sent_as_alert = 1"
            )
            stats["sent_articles"] = cursor.fetchone()[0]
            stats["unsent_articles"] = stats["total_articles"] - stats["sent_articles"]
        except sqlite3.Error as e:
            logger.error(f"获取文章统计信息时出错: {e}")
        return stats

    def increment_trend_score(self, industry_name: str, delta_score: float) -> bool:
        """
        在 trend_scores 表中累加行业得分（若不存在则创建）。
        """
        sql = """
            INSERT INTO trend_scores (industry_name, score, last_updated)
            VALUES (?, ?, ?)
            ON CONFLICT(industry_name)
            DO UPDATE SET
                score = trend_scores.score + excluded.score,
                last_updated = excluded.last_updated
        """
        try:
            with self.conn:
                beijing_tz = timezone("Asia/Shanghai")
                now_beijing = datetime.now(beijing_tz)
                self.conn.execute(sql, (industry_name, delta_score, now_beijing))
            return True
        except sqlite3.Error as e:
            logger.error(
                "更新趋势分数时出错: industry_name=%s, delta_score=%s, error=%s",
                industry_name,
                delta_score,
                e,
            )
            return False

    def get_all_articles_for_indexing(self) -> List[Dict[str, Any]]:
        """
        获取所有文章的核心信息，用于构建检索索引。
        """
        sql = """
            SELECT
                a.id,
                a.title,
                a.summary,
                a.importance,
                a.published_time,
                ac.full_content AS content
            FROM articles a
            JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.summary IS NOT NULL AND ac.full_content IS NOT NULL
        """
        try:
            cursor = self.conn.execute(sql)
            articles = [dict(row) for row in cursor.fetchall()]
            # 将 id 重命名为 article_id 以匹配 retriever 的期望
            for article in articles:
                article["article_id"] = article.pop("id")
            return articles
        except sqlite3.Error as e:
            logger.error(f"获取所有文章用于索引时出错: {e}")
            return []

    def get_old_article_ids(self, days: int) -> List[int]:
        """
        获取超过指定天数的旧文章的ID列表。
        """
        try:
            beijing_tz = timezone("Asia/Shanghai")
            cutoff_date = datetime.now(beijing_tz) - timedelta(days=days)
            with self.conn:
                cursor = self.conn.execute("SELECT id FROM articles WHERE published_time < ?", (cutoff_date,))
                # fetchall() 返回的是元组列表，例如 [(1,), (2,)]
                ids = [row[0] for row in cursor.fetchall()]
                return ids
        except sqlite3.Error as e:
            logger.error(f"获取旧文章ID时出错: {e}")
            return []

    def delete_old_articles(self, days: int):
        conn = self.conn
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            cursor = conn.execute("DELETE FROM articles WHERE published_time < ?", (cutoff_date,))
            conn.commit()
            logger.info(f"成功删除 {cursor.rowcount} 篇 {days} 天前的旧文章。")
        except sqlite3.Error as e:
            logger.error(f"删除旧文章时发生数据库错误: {e}")

    def delete_expired_reports(self, days: int):
        conn = self.conn
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            cursor = conn.execute("DELETE FROM analysis_reports WHERE created_at < ?", (cutoff_date,))
            conn.commit()
            logger.info(f"成功删除 {cursor.rowcount} 份 {days} 天前的过期报告。")
        except sqlite3.Error as e:
            logger.error(f"删除过期报告时发生数据库错误: {e}")

    def get_latest_articles_for_dedupe(self, limit: int) -> List[Dict[str, Any]]:
        """
        获取最新的N篇文章的标题和摘要，用于去重缓存初始化。
        """
        sql = "SELECT title, summary FROM articles WHERE summary IS NOT NULL ORDER BY published_time DESC LIMIT ?"
        try:
            cursor = self.conn.execute(sql, (limit,))
            articles = [dict(row) for row in cursor.fetchall()]
            return articles
        except sqlite3.Error as e:
            logger.error(f"获取最新 {limit} 篇文章用于去重时出错: {e}")
            return []

    def reconnect(self):
        """
        关闭当前连接并重新建立，用于在长时间运行后释放 SQLite 缓存。
        """
        try:
            if getattr(self, "conn", None):
                self.conn.close()
                logger.info("SQLite 连接已关闭，准备重新建立。")
        except sqlite3.Error as e:
            logger.warning(f"关闭 SQLite 连接时出错: {e}")
        self._create_connection()
        logger.info("SQLite 连接已重新建立。")

    def close(self):
        if self.conn:
            self.conn.close()
