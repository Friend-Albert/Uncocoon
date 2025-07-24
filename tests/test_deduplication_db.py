# tests/test_deduplication_db.py

from datetime import datetime, timedelta
from unittest.mock import MagicMock

from uncocoon.deduplication_db import DeduplicationDB


def test_deduplication_db_operations(tmp_path):
    """
    对 DeduplicationDB 的核心功能进行全面的单元测试。

    测试将覆盖：
    1. 数据库的初始化。
    2. 添加新链接的功能。
    3. 添加重复链接时的行为。
    4. 检查链接存在性的功能。
    5. 删除旧链接的功能。
    """
    # 1. 准备 (Arrange)
    # 使用 pytest 的 tmp_path fixture 来创建一个临时数据库路径
    db_path = tmp_path / "test_dedup.db"
    mock_config_manager = MagicMock()
    # 让模拟的 get 方法在被请求 'database' 时，返回包含临时路径的字典
    mock_config_manager.get.return_value = {"dedup_path": str(db_path)}

    # 2. 执行与验证 (阶段一): 初始化
    # 通过依赖注入传入模拟的 config_manager
    dedup_db = DeduplicationDB(config_manager=mock_config_manager)
    # 验证 get 方法被正确调用
    mock_config_manager.get.assert_called_once_with("database", {})
    assert db_path.exists()  # 验证数据库文件是否被成功创建

    # 3. 执行与验证 (阶段二): 添加和检查链接
    link1 = "http://example.com/link1"
    link2 = "http://example.com/link2"

    # 添加一个新链接，应该成功
    assert dedup_db.add_link(link1) is True
    # 检查这个链接，它现在应该存在
    assert dedup_db.link_exists(link1) is True
    # 检查一个不存在的链接
    assert dedup_db.link_exists(link2) is False

    # 再次添加同一个链接，应该失败 (因为链接已存在)
    assert dedup_db.add_link(link1) is False

    # 4. 执行与验证 (阶段三): 删除旧链接
    # 为了测试删除逻辑，我们需要手动插入一个带有旧时间戳的链接
    old_link = "http://example.com/old_link"
    # 计算一个两天前的时间
    two_days_ago = datetime.now() - timedelta(days=2)
    two_days_ago_str = two_days_ago.strftime("%Y-%m-%d %H:%M:%S")

    # 直接使用 sqlite3 连接来手动插入这条“旧”数据
    with dedup_db.conn:
        dedup_db.conn.execute(
            "INSERT INTO processed_links (link, processed_at) VALUES (?, ?)",
            (old_link, two_days_ago_str),
        )

    # 确认旧链接现在存在
    assert dedup_db.link_exists(old_link) is True

    # 执行删除任务，删除超过1天前的链接
    dedup_db.delete_old_links(days=1)

    # 验证旧链接是否已被删除
    assert dedup_db.link_exists(old_link) is False
    # 验证新链接是否仍然存在
    assert dedup_db.link_exists(link1) is True

    # 5. 清理
    dedup_db.close()
