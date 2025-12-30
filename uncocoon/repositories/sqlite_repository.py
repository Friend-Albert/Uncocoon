"""SQLite仓储实现

该模块提供了基于SQLite的仓储具体实现，包装现有的Database类
以提供类型安全的数据访问功能。
"""

import json
from datetime import datetime
from typing import Dict, List, Optional

from uncocoon.repositories.base_repository import BaseRepository
from uncocoon.repositories.interfaces import ArticleRepository, BriefingRepository, TrendRepository
from uncocoon.repositories.models import Article, Briefing, Importance, Trend


class SqliteArticleRepository(BaseRepository, ArticleRepository):
    """SQLite文章仓储实现"""

    def save_article(self, article: Article) -> int:
        """保存文章到数据库"""
        sql_articles = """
            INSERT INTO articles(
                title, link, published_time, importance, summary,
                entities, prompt_tokens, completion_tokens, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?)
        """
        sql_contents = """
            INSERT INTO article_contents(article_id, full_content, fetched_at)
            VALUES(?,?,?)
        """

        try:
            with self.db.conn:
                cursor = self.db.conn.cursor()
                entities_json = json.dumps(article.entities, ensure_ascii=False)

                cursor.execute(
                    sql_articles,
                    (
                        article.title,
                        article.link,
                        article.published_time,
                        article.importance.value,
                        article.summary,
                        entities_json,
                        article.prompt_tokens,
                        article.completion_tokens,
                        datetime.now(),
                    ),
                )
                article_id = cursor.lastrowid

                if article.content and article_id:
                    cursor.execute(sql_contents, (article_id, article.content, datetime.now()))

            return article_id or 0
        except Exception as e:
            self._handle_database_error("save_article", e, {"title": article.title})

    def get_unsent_articles_for_briefing(self) -> List[Article]:
        """获取未用于简报的文章"""
        sql = """
            SELECT a.*, ac.full_content
            FROM articles a
            LEFT JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.is_sent_in_briefing = 0
            ORDER BY
                CASE a.importance
                    WHEN '高' THEN 1
                    WHEN '中' THEN 2
                    WHEN '低' THEN 3
                    ELSE 4
                END,
                a.published_time DESC
        """

        try:
            cursor = self._execute_query(sql)
            articles = []
            for row in cursor.fetchall():
                article_data = dict(row)
                # 处理entities字段
                if article_data.get("entities"):
                    try:
                        article_data["entities"] = json.loads(article_data["entities"])
                    except json.JSONDecodeError:
                        article_data["entities"] = []
                else:
                    article_data["entities"] = []

                # 合并content字段
                if article_data.get("full_content"):
                    article_data["content"] = article_data.pop("full_content")

                articles.append(Article.from_dict(article_data))
            return articles
        except Exception as e:
            self._handle_database_error("get_unsent_articles_for_briefing", e)

    def get_unsent_articles_for_report(self) -> List[Article]:
        """获取未用于报告的文章"""
        sql = """
            SELECT a.*, ac.full_content
            FROM articles a
            LEFT JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.is_sent_as_alert = 0 AND a.importance = '高'
            ORDER BY a.published_time DESC
            LIMIT 5
        """

        try:
            cursor = self._execute_query(sql)
            articles = []
            for row in cursor.fetchall():
                article_data = dict(row)
                # 处理entities字段
                if article_data.get("entities"):
                    try:
                        article_data["entities"] = json.loads(article_data["entities"])
                    except json.JSONDecodeError:
                        article_data["entities"] = []
                else:
                    article_data["entities"] = []

                # 合并content字段
                if article_data.get("full_content"):
                    article_data["content"] = article_data.pop("full_content")

                articles.append(Article.from_dict(article_data))
            return articles
        except Exception as e:
            self._handle_database_error("get_unsent_articles_for_report", e)

    def mark_article_as_sent(self, article_id: int, send_type: str) -> bool:
        """标记文章为已发送"""
        if send_type not in ["briefing", "report"]:
            raise ValueError("send_type 必须是 'briefing' 或 'report'")

        field_to_update = "is_sent_in_briefing" if send_type == "briefing" else "is_sent_as_alert"
        sql = f"UPDATE articles SET {field_to_update} = 1 WHERE id = ?"

        try:
            self._execute_update(sql, (article_id,))
            return True
        except Exception as e:
            self._handle_database_error("mark_article_as_sent", e, {"article_id": article_id, "send_type": send_type})

    def get_article_by_id(self, article_id: int) -> Optional[Article]:
        """根据ID获取文章"""
        sql = """
            SELECT a.*, ac.full_content
            FROM articles a
            LEFT JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.id = ?
        """

        try:
            cursor = self._execute_query(sql, (article_id,))
            row = cursor.fetchone()
            if not row:
                return None

            article_data = dict(row)
            # 处理entities字段
            if article_data.get("entities"):
                try:
                    article_data["entities"] = json.loads(article_data["entities"])
                except json.JSONDecodeError:
                    article_data["entities"] = []
            else:
                article_data["entities"] = []

            # 合并content字段
            if article_data.get("full_content"):
                article_data["content"] = article_data.pop("full_content")

            return Article.from_dict(article_data)
        except Exception as e:
            self._handle_database_error("get_article_by_id", e, {"article_id": article_id})

    def get_articles_by_importance(self, importance: Importance, limit: int = 10) -> List[Article]:
        """根据重要性获取文章"""
        sql = """
            SELECT a.*, ac.full_content
            FROM articles a
            LEFT JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.importance = ?
            ORDER BY a.published_time DESC
            LIMIT ?
        """

        try:
            cursor = self._execute_query(sql, (importance.value, limit))
            articles = []
            for row in cursor.fetchall():
                article_data = dict(row)
                # 处理entities字段
                if article_data.get("entities"):
                    try:
                        article_data["entities"] = json.loads(article_data["entities"])
                    except json.JSONDecodeError:
                        article_data["entities"] = []
                else:
                    article_data["entities"] = []

                # 合并content字段
                if article_data.get("full_content"):
                    article_data["content"] = article_data.pop("full_content")

                articles.append(Article.from_dict(article_data))
            return articles
        except Exception as e:
            self._handle_database_error(
                "get_articles_by_importance", e, {"importance": importance.value, "limit": limit}
            )

    def get_articles_by_date_range(self, start_date: datetime, end_date: datetime) -> List[Article]:
        """根据日期范围获取文章"""
        sql = """
            SELECT a.*, ac.full_content
            FROM articles a
            LEFT JOIN article_contents ac ON a.id = ac.article_id
            WHERE a.published_time BETWEEN ? AND ?
            ORDER BY a.published_time DESC
        """

        try:
            cursor = self._execute_query(sql, (start_date, end_date))
            articles = []
            for row in cursor.fetchall():
                article_data = dict(row)
                # 处理entities字段
                if article_data.get("entities"):
                    try:
                        article_data["entities"] = json.loads(article_data["entities"])
                    except json.JSONDecodeError:
                        article_data["entities"] = []
                else:
                    article_data["entities"] = []

                # 合并content字段
                if article_data.get("full_content"):
                    article_data["content"] = article_data.pop("full_content")

                articles.append(Article.from_dict(article_data))
            return articles
        except Exception as e:
            self._handle_database_error(
                "get_articles_by_date_range", e, {"start_date": start_date, "end_date": end_date}
            )

    def delete_old_articles(self, days: int) -> int:
        """删除指定天数之前的旧文章"""
        # 使用SQLite的日期函数而不是Python的datetime
        sql = "DELETE FROM articles WHERE published_time < datetime('now', '-{} days')".format(days)

        try:
            cursor = self._execute_update(sql)
            return cursor.rowcount
        except Exception as e:
            self._handle_database_error("delete_old_articles", e, {"days": days})

    def get_old_article_ids(self, days: int) -> List[int]:
        """获取指定天数之前的旧文章ID列表"""
        sql = "SELECT id FROM articles WHERE published_time < datetime('now', '-{} days')".format(days)
        try:
            cursor = self._execute_query(sql)
            return [row["id"] for row in cursor.fetchall()]
        except Exception as e:
            self._handle_database_error("get_old_article_ids", e, {"days": days})

    def get_article_statistics(self) -> Dict[str, int]:
        """获取文章统计信息"""
        stats = {"total_articles": 0, "sent_articles": 0, "unsent_articles": 0}

        try:
            # 统计总数
            stats["total_articles"] = self._count_records("articles")

            # 统计已发送数
            stats["sent_articles"] = self._count_records("articles", "is_sent_in_briefing = 1 OR is_sent_as_alert = 1")

            # 计算未发送数
            stats["unsent_articles"] = stats["total_articles"] - stats["sent_articles"]

            return stats
        except Exception as e:
            self._handle_database_error("get_article_statistics", e)


class SqliteTrendRepository(BaseRepository, TrendRepository):
    """SQLite趋势仓储实现"""

    def save_trend(self, name: str, score: float) -> bool:
        """保存或更新趋势"""
        sql = """
            INSERT INTO trend_scores (industry_name, score, last_updated)
            VALUES (?, ?, ?)
            ON CONFLICT(industry_name)
            DO UPDATE SET
                score = score + excluded.score,
                last_updated = excluded.last_updated
        """

        try:
            self._execute_update(sql, (name, score, datetime.now()))
            return True
        except Exception as e:
            self._handle_database_error("save_trend", e, {"name": name, "score": score})

    def get_all_trends(self, sort_by: str = "score", limit: int = 20) -> List[Trend]:
        """获取所有趋势"""
        if sort_by not in ["score", "last_updated"]:
            sort_by = "score"

        sql = f"""
            SELECT industry_name, score, last_updated
            FROM trend_scores
            ORDER BY {sort_by} DESC
            LIMIT ?
        """

        try:
            cursor = self._execute_query(sql, (limit,))
            trends = []
            for row in cursor.fetchall():
                trend_data = {
                    "name": row["industry_name"],
                    "score": round(row["score"], 2),
                    "last_updated": row["last_updated"],
                }
                trends.append(Trend.from_dict(trend_data))
            return trends
        except Exception as e:
            self._handle_database_error("get_all_trends", e, {"sort_by": sort_by, "limit": limit})

    def update_trend_score(self, name: str, delta_score: float) -> bool:
        """更新趋势分数"""
        return self.save_trend(name, delta_score)

    def apply_time_decay(self, decay_factor: float) -> int:
        """应用时间衰减"""
        sql = "UPDATE trend_scores SET score = score * ?"

        try:
            cursor = self._execute_update(sql, (decay_factor,))
            return cursor.rowcount
        except Exception as e:
            self._handle_database_error("apply_time_decay", e, {"decay_factor": decay_factor})

    def get_coldest_trends(self, limit: int) -> List[str]:
        """获取分数最低的趋势"""
        sql = "SELECT industry_name FROM trend_scores ORDER BY score ASC LIMIT ?"

        try:
            cursor = self._execute_query(sql, (limit,))
            return [row["industry_name"] for row in cursor.fetchall()]
        except Exception as e:
            self._handle_database_error("get_coldest_trends", e, {"limit": limit})

    def delete_trend(self, name: str) -> bool:
        """删除趋势"""
        sql = "DELETE FROM trend_scores WHERE industry_name = ?"

        try:
            cursor = self._execute_update(sql, (name,))
            return cursor.rowcount > 0
        except Exception as e:
            self._handle_database_error("delete_trend", e, {"name": name})


class SqliteBriefingRepository(BaseRepository, BriefingRepository):
    """SQLite简报仓储实现"""

    def save_briefing(self, briefing: Briefing) -> int:
        """保存简报"""
        sql = """
            INSERT INTO analysis_reports(topic, report_content, source_article_ids, created_at)
            VALUES(?, ?, ?, ?)
        """

        try:
            # 使用提供的generation_date或当前时间
            created_at = briefing.generation_date if briefing.generation_date else datetime.now()
            cursor = self._execute_update(
                sql,
                (
                    briefing.topic or briefing.title,  # 保存到topic字段
                    briefing.content,
                    json.dumps([]),  # TODO: 需要从业务层传递source_article_ids
                    created_at,
                ),
            )
            return cursor.lastrowid or 0
        except Exception as e:
            self._handle_database_error("save_briefing", e, {"topic": briefing.topic})

    def get_latest_briefing(self) -> Optional[Briefing]:
        """获取最新简报"""
        sql = "SELECT * FROM analysis_reports ORDER BY created_at DESC LIMIT 1"

        try:
            cursor = self._execute_query(sql)
            row = cursor.fetchone()
            if not row:
                return None

            briefing_data = dict(row)
            # 从数据库的topic字段恢复title
            topic_value = briefing_data.get("topic")
            # 设置title为topic的值（因为数据库只存储了topic）
            briefing_data["title"] = topic_value
            # 映射数据库字段到模型字段
            briefing_data["content"] = briefing_data.pop("report_content")
            briefing_data["generation_date"] = briefing_data.pop("created_at")
            briefing_data["article_count"] = 0  # TODO: 需要从source_article_ids计算

            return Briefing.from_dict(briefing_data)
        except Exception as e:
            self._handle_database_error("get_latest_briefing", e)

    def get_briefing_by_id(self, briefing_id: int) -> Optional[Briefing]:
        """根据ID获取简报"""
        sql = "SELECT * FROM analysis_reports WHERE id = ?"

        try:
            cursor = self._execute_query(sql, (briefing_id,))
            row = cursor.fetchone()
            if not row:
                return None

            briefing_data = dict(row)
            # 从数据库的topic字段恢复title
            topic_value = briefing_data.get("topic")
            # 设置title为topic的值（因为数据库只存储了topic）
            briefing_data["title"] = topic_value
            # 映射数据库字段到模型字段
            briefing_data["content"] = briefing_data.pop("report_content")
            briefing_data["generation_date"] = briefing_data.pop("created_at")
            briefing_data["article_count"] = 0  # TODO: 需要从source_article_ids计算

            return Briefing.from_dict(briefing_data)
        except Exception as e:
            self._handle_database_error("get_briefing_by_id", e, {"briefing_id": briefing_id})

    def get_briefing_by_topic(self, topic: str) -> Optional[Briefing]:
        """根据主题获取简报"""
        sql = """
            SELECT * FROM analysis_reports
            WHERE topic = ?
            ORDER BY created_at DESC
            LIMIT 1
        """

        try:
            cursor = self._execute_query(sql, (topic,))
            row = cursor.fetchone()
            if not row:
                return None

            briefing_data = dict(row)
            # 从数据库的topic字段恢复title
            topic_value = briefing_data.get("topic")
            # 设置title为topic的值（因为数据库只存储了topic）
            briefing_data["title"] = topic_value
            # 映射数据库字段到模型字段
            briefing_data["content"] = briefing_data.pop("report_content")
            briefing_data["generation_date"] = briefing_data.pop("created_at")
            briefing_data["article_count"] = 0  # TODO: 需要从source_article_ids计算

            return Briefing.from_dict(briefing_data)
        except Exception as e:
            self._handle_database_error("get_briefing_by_topic", e, {"topic": topic})

    def delete_expired_briefings(self, days: int) -> int:
        """删除过期简报"""
        # 使用SQLite的日期函数而不是Python的datetime
        sql = "DELETE FROM analysis_reports WHERE created_at < datetime('now', '-{} days')".format(days)

        try:
            cursor = self._execute_update(sql)
            return cursor.rowcount
        except Exception as e:
            self._handle_database_error("delete_expired_briefings", e, {"days": days})

    def get_briefings_by_date_range(self, start_date: datetime, end_date: datetime) -> List[Briefing]:
        """根据日期范围获取简报"""
        sql = """
            SELECT * FROM analysis_reports
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
        """

        try:
            cursor = self._execute_query(sql, (start_date, end_date))
            briefings = []
            for row in cursor.fetchall():
                briefing_data = dict(row)
                # 从数据库的topic字段恢复title
                topic_value = briefing_data.get("topic")
                # 设置title为topic的值（因为数据库只存储了topic）
                briefing_data["title"] = topic_value
                # 映射数据库字段到模型字段
                briefing_data["content"] = briefing_data.pop("report_content")
                briefing_data["generation_date"] = briefing_data.pop("created_at")
                briefing_data["article_count"] = 0  # TODO: 需要从source_article_ids计算

                briefings.append(Briefing.from_dict(briefing_data))
            return briefings
        except Exception as e:
            self._handle_database_error(
                "get_briefings_by_date_range", e, {"start_date": start_date, "end_date": end_date}
            )
