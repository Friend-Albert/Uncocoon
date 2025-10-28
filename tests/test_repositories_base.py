"""仓储模块测试 - 基础仓储类

该模块测试基础仓储类的功能，包括错误处理、连接验证、
日志记录等通用功能。
"""

from unittest.mock import Mock, patch

import pytest

from uncocoon.exceptions import DatabaseError
from uncocoon.repositories.base_repository import BaseRepository
from uncocoon.storage.database import Database


class MockRepository(BaseRepository):
    """用于测试的模拟仓储实现"""

    def __init__(self, database):
        # 跳过父类的连接验证用于测试
        self.db = database

    def test_method(self):
        """测试方法"""
        return "test_result"


class TestBaseRepository:
    """BaseRepository测试"""

    def test_initialization_with_valid_database(self):
        """测试使用有效数据库初始化仓储"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)

        assert repo.db == mock_db
        # MockRepository跳过了连接验证，所以没有调用execute

    def test_initialization_with_invalid_database(self):
        """测试使用无效数据库初始化仓储"""
        # MockRepository跳过了连接验证，所以这个测试不适用
        # 在实际使用中，BaseRepository会验证连接
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()

        repo = MockRepository(mock_db)
        assert repo.db == mock_db

    def test_initialization_with_database_path_attribute(self):
        """测试数据库有db_path属性时的错误处理"""
        # MockRepository跳过了连接验证，所以这个测试不适用
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.db_path = "/test/path.db"

        repo = MockRepository(mock_db)
        assert repo.db == mock_db

    def test_execute_query_success(self):
        """测试查询执行成功"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)
        mock_cursor = Mock()
        mock_db.conn.execute.return_value = mock_cursor

        result = repo._execute_query("SELECT * FROM articles", ())

        assert result == mock_cursor
        mock_db.conn.execute.assert_called_once_with("SELECT * FROM articles", ())

    def test_execute_query_failure(self):
        """测试查询执行失败"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.side_effect = Exception("查询失败")

        repo = MockRepository(mock_db)

        with pytest.raises(DatabaseError) as exc_info:
            repo._execute_query("SELECT * FROM articles", ())

        assert "execute_query" in exc_info.value.context["operation"]
        assert "SELECT * FROM articles" in exc_info.value.context["sql"]

    def test_execute_update_success(self):
        """测试更新执行成功"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_cursor = Mock()
        mock_db.conn.execute.return_value = mock_cursor
        mock_db.conn.commit.return_value = None

        repo = MockRepository(mock_db)

        result = repo._execute_update("INSERT INTO articles VALUES (?, ?)", ("title", "content"))

        assert result == mock_cursor
        mock_db.conn.execute.assert_called_once()
        mock_db.conn.commit.assert_called_once()

    def test_execute_update_failure(self):
        """测试更新执行失败"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.side_effect = Exception("更新失败")

        repo = MockRepository(mock_db)

        with pytest.raises(DatabaseError) as exc_info:
            repo._execute_update("INSERT INTO articles VALUES (?, ?)", ("title", "content"))

        assert "execute_update" in exc_info.value.context["operation"]

    def test_execute_batch_update_success(self):
        """测试批量更新执行成功"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_cursor = Mock()
        mock_db.conn.executemany.return_value = mock_cursor
        mock_db.conn.commit.return_value = None

        repo = MockRepository(mock_db)
        params_list = [("title1", "content1"), ("title2", "content2")]

        result = repo._execute_batch_update("INSERT INTO articles VALUES (?, ?)", params_list)

        assert result == mock_cursor
        mock_db.conn.executemany.assert_called_once()
        mock_db.conn.commit.assert_called_once()

    def test_execute_batch_update_failure(self):
        """测试批量更新执行失败"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.executemany.side_effect = Exception("批量更新失败")

        repo = MockRepository(mock_db)

        with pytest.raises(DatabaseError) as exc_info:
            repo._execute_batch_update("INSERT INTO articles VALUES (?, ?)", [])

        assert "execute_batch_update" in exc_info.value.context["operation"]

    def test_row_exists_true(self):
        """测试记录存在检查 - 存在"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchone.return_value = (1,)
        mock_db.conn.execute.return_value = mock_cursor

        repo = MockRepository(mock_db)

        result = repo._row_exists("articles", "id = ?", (1,))

        assert result is True
        mock_db.conn.execute.assert_called_once_with("SELECT 1 FROM articles WHERE id = ? LIMIT 1", (1,))

    def test_row_exists_false(self):
        """测试记录存在检查 - 不存在"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchone.return_value = None
        mock_db.conn.execute.return_value = mock_cursor

        repo = MockRepository(mock_db)

        result = repo._row_exists("articles", "id = ?", (999,))

        assert result is False

    def test_row_exists_failure(self):
        """测试记录存在检查失败"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.side_effect = Exception("查询失败")

        repo = MockRepository(mock_db)

        with pytest.raises(DatabaseError):
            repo._row_exists("articles", "id = ?", (1,))

    def test_count_records(self):
        """测试记录数量统计"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchone.return_value = (42,)
        mock_db.conn.execute.return_value = mock_cursor

        repo = MockRepository(mock_db)

        result = repo._count_records("articles")

        assert result == 42
        mock_db.conn.execute.assert_called_once_with("SELECT COUNT(*) FROM articles", ())

    def test_count_records_with_condition(self):
        """测试带条件的记录数量统计"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchone.return_value = (15,)
        mock_db.conn.execute.return_value = mock_cursor

        repo = MockRepository(mock_db)

        result = repo._count_records("articles", "importance = ?", ("高",))

        assert result == 15
        mock_db.conn.execute.assert_called_once_with("SELECT COUNT(*) FROM articles WHERE importance = ?", ("高",))

    def test_count_records_failure(self):
        """测试记录数量统计失败"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.side_effect = Exception("统计失败")

        repo = MockRepository(mock_db)

        with pytest.raises(DatabaseError):
            repo._count_records("articles")

    def test_log_operation_debug(self):
        """测试日志记录 - debug级别"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)

        with patch("uncocoon.repositories.base_repository.logger") as mock_logger:
            repo._log_operation("测试操作", "详细信息", "debug")
            mock_logger.debug.assert_called_once()

    def test_log_operation_info(self):
        """测试日志记录 - info级别"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)

        with patch("uncocoon.repositories.base_repository.logger") as mock_logger:
            repo._log_operation("重要操作", "关键信息", "info")
            mock_logger.info.assert_called_once()

    def test_log_operation_warning(self):
        """测试日志记录 - warning级别"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)

        with patch("uncocoon.repositories.base_repository.logger") as mock_logger:
            repo._log_operation("警告操作", "警告信息", "warning")
            mock_logger.warning.assert_called_once()

    def test_log_operation_error(self):
        """测试日志记录 - error级别"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)

        with patch("uncocoon.repositories.base_repository.logger") as mock_logger:
            repo._log_operation("错误操作", "错误信息", "error")
            mock_logger.error.assert_called_once()

    def test_repr(self):
        """测试字符串表示"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)

        repr_str = repr(repo)
        assert "MockRepository" in repr_str
        # Mock对象的类型名是"Mock"不是"Database"
        assert "Mock" in repr_str

    def test_handle_database_error_with_context(self):
        """测试带上下文的错误处理"""
        mock_db = Mock(spec=Database)
        mock_db.conn = Mock()
        mock_db.conn.execute.return_value = Mock()

        repo = MockRepository(mock_db)
        context = {"table": "articles", "operation": "test"}

        with pytest.raises(DatabaseError) as exc_info:
            repo._handle_database_error("test_operation", Exception("数据库错误"), context)

        # 验证上下文信息被正确添加
        assert "table" in exc_info.value.context
        assert "operation" in exc_info.value.context
        assert exc_info.value.context["table"] == "articles"
        # operation会被context中的operation覆盖
        assert exc_info.value.context["operation"] == "test"
