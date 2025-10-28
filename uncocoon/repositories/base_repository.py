"""基础仓储类

该模块提供了仓储模式的基础实现，包含通用的数据库操作支持、
错误处理和连接管理等功能。所有具体的仓储实现都应该继承自这个基类。
"""

from typing import Any, Dict, Optional

from uncocoon.exceptions import ConnectionError, DatabaseError
from uncocoon.logger_config import logger
from uncocoon.storage.database import Database


class BaseRepository:
    """仓储基类，提供通用的数据库操作支持"""

    def __init__(self, database: Database):
        """
        初始化仓储

        Args:
            database: 数据库实例

        Raises:
            ConnectionError: 数据库连接失败时抛出
        """
        self.db = database
        self._ensure_connection()
        logger.debug(f"{self.__class__.__name__} 初始化完成")

    def _ensure_connection(self) -> None:
        """
        确保数据库连接正常

        Raises:
            ConnectionError: 连接验证失败时抛出
        """
        try:
            # 尝试执行一个简单查询来验证连接
            self.db.conn.execute("SELECT 1")
        except Exception as e:
            conn_error = ConnectionError(
                f"仓储初始化时数据库连接失败: {e}",
                database_path=getattr(self.db, "db_path", "unknown"),
                original_error=e,
            )
            logger.error(conn_error.get_detailed_message())
            raise conn_error

    def _handle_database_error(
        self,
        operation: str,
        original_error: Exception,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        统一的数据库错误处理

        Args:
            operation: 操作名称
            original_error: 原始异常
            context: 上下文信息

        Raises:
            DatabaseError: 包装后的数据库异常
        """
        db_error = DatabaseError(f"仓储操作失败: {operation}", operation=operation, original_error=original_error)

        if context:
            db_error.context.update(context)

        logger.error(db_error.get_detailed_message())
        raise db_error

    def _execute_query(self, sql: str, params: tuple = ()) -> Any:
        """
        执行查询操作（SELECT）

        Args:
            sql: SQL语句
            params: 查询参数

        Returns:
            查询结果（通常是cursor对象）

        Raises:
            DatabaseError: 查询执行失败时抛出
        """
        try:
            return self.db.conn.execute(sql, params)
        except Exception as e:
            self._handle_database_error("execute_query", e, {"sql": sql[:100], "params": str(params)})

    def _execute_update(self, sql: str, params: tuple = ()) -> Any:
        """
        执行更新操作（INSERT, UPDATE, DELETE）

        Args:
            sql: SQL语句
            params: 更新参数

        Returns:
            cursor对象

        Raises:
            DatabaseError: 更新执行失败时抛出
        """
        try:
            cursor = self.db.conn.execute(sql, params)
            self.db.conn.commit()
            return cursor
        except Exception as e:
            self._handle_database_error("execute_update", e, {"sql": sql[:100], "params": str(params)})

    def _execute_batch_update(self, sql: str, params_list: list) -> Any:
        """
        批量执行更新操作

        Args:
            sql: SQL语句
            params_list: 参数列表

        Returns:
            cursor对象

        Raises:
            DatabaseError: 批量更新执行失败时抛出
        """
        try:
            cursor = self.db.conn.executemany(sql, params_list)
            self.db.conn.commit()
            return cursor
        except Exception as e:
            self._handle_database_error("execute_batch_update", e, {"sql": sql[:100], "batch_size": len(params_list)})

    def _row_exists(self, table: str, condition: str, params: tuple = ()) -> bool:
        """
        检查记录是否存在

        Args:
            table: 表名
            condition: WHERE条件
            params: 条件参数

        Returns:
            bool: 记录是否存在

        Raises:
            DatabaseError: 查询执行失败时抛出
        """
        try:
            sql = f"SELECT 1 FROM {table} WHERE {condition} LIMIT 1"
            cursor = self._execute_query(sql, params)
            return cursor.fetchone() is not None
        except Exception as e:
            self._handle_database_error("row_exists", e, {"table": table, "condition": condition})

    def _count_records(self, table: str, condition: str = "", params: tuple = ()) -> int:
        """
        统计记录数量

        Args:
            table: 表名
            condition: WHERE条件（可选）
            params: 条件参数（可选）

        Returns:
            int: 记录数量

        Raises:
            DatabaseError: 查询执行失败时抛出
        """
        try:
            sql = f"SELECT COUNT(*) FROM {table}"
            if condition:
                sql += f" WHERE {condition}"

            cursor = self._execute_query(sql, params)
            return cursor.fetchone()[0]
        except Exception as e:
            self._handle_database_error("count_records", e, {"table": table, "condition": condition})

    def _log_operation(self, operation: str, details: str = "", level: str = "debug") -> None:
        """
        记录操作日志

        Args:
            operation: 操作名称
            details: 操作详情
            level: 日志级别
        """
        message = f"{self.__class__.__name__}: {operation}"
        if details:
            message += f" - {details}"

        if level == "debug":
            logger.debug(message)
        elif level == "info":
            logger.info(message)
        elif level == "warning":
            logger.warning(message)
        elif level == "error":
            logger.error(message)

    def __repr__(self) -> str:
        """返回仓储的字符串表示"""
        return f"{self.__class__.__name__}(database={type(self.db).__name__})"
