"""Database 模块测试

覆盖近期新增的增量接口，确保长连接重启和趋势记分逻辑可用。
"""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from uncocoon.storage.database import Database


class DummyConfig:
    """最小实现的配置管理器，用于注入自定义数据库路径。"""

    def __init__(self, db_path: str):
        self._db_path = db_path

    def get(self, key: str, default=None):
        if key == "database":
            return {"db_path": self._db_path}
        return default


@pytest.fixture()
def temp_db(tmp_path):
    """提供指向临时文件的数据库实例。"""
    db_path = tmp_path / "test.db"
    cfg = DummyConfig(str(db_path))
    db = Database(config_manager=cfg)
    try:
        yield db
    finally:
        db.close()
        if Path(db_path).exists():
            Path(db_path).unlink()


def test_increment_trend_score_upsert(temp_db):
    """验证 increment_trend_score 会插入并累计分数。"""
    temp_db.increment_trend_score("AI", 1.2)
    temp_db.increment_trend_score("AI", 0.8)

    row = temp_db.conn.execute("SELECT score FROM trend_scores WHERE industry_name = ?", ("AI",)).fetchone()
    assert row is not None
    assert pytest.approx(row["score"], rel=1e-6) == 2.0


def test_get_old_article_ids(temp_db):
    """验证 get_old_article_ids 只返回超出窗口的文章。"""
    now = datetime.now()
    rows = [
        (
            "old",
            "https://example.com/old",
            now - timedelta(days=10),
            "高",
            "",
            "[]",
            now,
        ),
        (
            "new",
            "https://example.com/new",
            now - timedelta(days=1),
            "高",
            "",
            "[]",
            now,
        ),
    ]
    temp_db.conn.executemany(
        """
        INSERT INTO articles (
            title, link, published_time, importance,
            summary, entities, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    temp_db.conn.commit()

    ids = temp_db.get_old_article_ids(5)
    assert len(ids) == 1
    old_id = temp_db.conn.execute("SELECT id FROM articles WHERE title='old'").fetchone()["id"]
    assert ids[0] == old_id


def test_reconnect_refreshes_connection(temp_db):
    """验证 reconnect 会替换底层 SQLite 连接。"""
    original_conn = temp_db.conn
    temp_db.reconnect()

    assert temp_db.conn is not original_conn
    # 新连接应可继续执行查询
    temp_db.conn.execute("SELECT 1")
