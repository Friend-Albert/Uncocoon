"""数据库操作相关异常

定义了数据库连接、查询、数据完整性等操作中可能出现的异常。
"""

from typing import Any, Dict, Optional

from .base import UncocoonException


class DatabaseError(UncocoonException):
    """数据库异常基类

    所有数据库相关的异常都应该继承自这个类。
    """

    def __init__(
        self,
        message: str,
        database_path: Optional[str] = None,
        operation: Optional[str] = None,
        **kwargs,
    ):
        """初始化数据库异常

        Args:
            message: 异常消息
            database_path: 数据库路径
            operation: 执行的数据库操作
            **kwargs: 其他参数传递给基类
        """
        kwargs["error_code"] = kwargs.get("error_code", "DB_ERROR")

        context = kwargs.get("context", {})
        if database_path:
            context["database_path"] = database_path
        if operation:
            context["operation"] = operation
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class ConnectionError(DatabaseError):
    """数据库连接异常

    在连接数据库时出现的异常。
    """

    def __init__(
        self,
        message: str,
        connection_timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        **kwargs,
    ):
        """初始化连接异常

        Args:
            message: 异常消息
            connection_timeout: 连接超时时间
            max_retries: 最大重试次数
            **kwargs: 其他参数
        """
        kwargs["operation"] = "connect"
        kwargs["error_code"] = "DB_CONNECTION_ERROR"

        context = kwargs.get("context", {})
        if connection_timeout:
            context["connection_timeout"] = connection_timeout
        if max_retries:
            context["max_retries"] = max_retries
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class QueryError(DatabaseError):
    """查询异常

    在执行SQL查询时出现的异常。
    """

    def __init__(
        self,
        message: str,
        query: Optional[str] = None,
        query_params: Optional[Dict[str, Any]] = None,
        table_name: Optional[str] = None,
        **kwargs,
    ):
        """初始化查询异常

        Args:
            message: 异常消息
            query: SQL查询语句
            query_params: 查询参数
            table_name: 相关表名
            **kwargs: 其他参数
        """
        kwargs["operation"] = "query"
        kwargs["error_code"] = "DB_QUERY_ERROR"

        context = kwargs.get("context", {})
        if query:
            # 截断长查询以避免日志过长
            context["query"] = query[:200] + "..." if len(query) > 200 else query
        if query_params:
            context["query_params"] = str(query_params)
        if table_name:
            context["table_name"] = table_name
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class DataIntegrityError(DatabaseError):
    """数据完整性异常

    在数据完整性检查失败时出现的异常。
    """

    def __init__(
        self,
        message: str,
        constraint_name: Optional[str] = None,
        table_name: Optional[str] = None,
        record_id: Optional[int] = None,
        **kwargs,
    ):
        """初始化数据完整性异常

        Args:
            message: 异常消息
            constraint_name: 约束名称
            table_name: 表名
            record_id: 记录ID
            **kwargs: 其他参数
        """
        kwargs["operation"] = "data_validation"
        kwargs["error_code"] = "DB_INTEGRITY_ERROR"

        context = kwargs.get("context", {})
        if constraint_name:
            context["constraint_name"] = constraint_name
        if table_name:
            context["table_name"] = table_name
        if record_id:
            context["record_id"] = record_id
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class TransactionError(DatabaseError):
    """事务异常

    在数据库事务操作中出现的异常。
    """

    def __init__(
        self,
        message: str,
        transaction_id: Optional[str] = None,
        operations_count: Optional[int] = None,
        rollback_succeeded: Optional[bool] = None,
        **kwargs,
    ):
        """初始化事务异常

        Args:
            message: 异常消息
            transaction_id: 事务ID
            operations_count: 操作数量
            rollback_succeeded: 回滚是否成功
            **kwargs: 其他参数
        """
        kwargs["operation"] = "transaction"
        kwargs["error_code"] = "DB_TRANSACTION_ERROR"

        context = kwargs.get("context", {})
        if transaction_id:
            context["transaction_id"] = transaction_id
        if operations_count:
            context["operations_count"] = operations_count
        if rollback_succeeded is not None:
            context["rollback_succeeded"] = rollback_succeeded
        kwargs["context"] = context

        super().__init__(message, **kwargs)
