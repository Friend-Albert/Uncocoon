"""外部服务相关异常

定义了与外部服务交互时可能出现的异常，包括LLM服务、网络请求、
通知服务等。
"""

from typing import Dict, Optional

from .base import UncocoonException


class ExternalServiceError(UncocoonException):
    """外部服务异常基类

    所有外部服务相关的异常都应该继承自这个类。
    """

    def __init__(
        self,
        message: str,
        service_name: Optional[str] = None,
        service_url: Optional[str] = None,
        **kwargs,
    ):
        """初始化外部服务异常

        Args:
            message: 异常消息
            service_name: 服务名称
            service_url: 服务URL
            **kwargs: 其他参数传递给基类
        """
        kwargs["error_code"] = kwargs.get("error_code", "EXTERNAL_SERVICE_ERROR")

        context = kwargs.get("context", {})
        if service_name:
            context["service_name"] = service_name
        if service_url:
            context["service_url"] = service_url
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class LLMServiceError(ExternalServiceError):
    """LLM服务异常

    在调用大语言模型服务时出现的异常。
    """

    def __init__(
        self,
        message: str,
        model_name: Optional[str] = None,
        request_type: Optional[str] = None,
        token_usage: Optional[Dict[str, int]] = None,
        response_time: Optional[float] = None,
        **kwargs,
    ):
        """初始化LLM服务异常

        Args:
            message: 异常消息
            model_name: 模型名称
            request_type: 请求类型 (completion/embedding等)
            token_usage: Token使用情况
            response_time: 响应时间(秒)
            **kwargs: 其他参数
        """
        kwargs["service_name"] = "LLM"
        kwargs["error_code"] = "LLM_SERVICE_ERROR"

        context = kwargs.get("context", {})
        if model_name:
            context["model_name"] = model_name
        if request_type:
            context["request_type"] = request_type
        if token_usage:
            context["token_usage"] = token_usage
        if response_time:
            context["response_time"] = response_time
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class LLMConnectionError(LLMServiceError):
    """LLM连接异常

    在连接LLM服务时出现的网络或连接问题。
    """

    def __init__(
        self,
        message: str,
        connection_timeout: Optional[float] = None,
        retry_count: Optional[int] = None,
        http_status_code: Optional[int] = None,
        **kwargs,
    ):
        """初始化LLM连接异常

        Args:
            message: 异常消息
            connection_timeout: 连接超时时间
            retry_count: 重试次数
            http_status_code: HTTP状态码
            **kwargs: 其他参数
        """
        kwargs["error_code"] = "LLM_CONNECTION_ERROR"

        context = kwargs.get("context", {})
        if connection_timeout:
            context["connection_timeout"] = connection_timeout
        if retry_count:
            context["retry_count"] = retry_count
        if http_status_code:
            context["http_status_code"] = http_status_code
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class NetworkError(ExternalServiceError):
    """网络请求异常

    在进行HTTP网络请求时出现的异常。
    """

    def __init__(
        self,
        message: str,
        url: Optional[str] = None,
        method: Optional[str] = None,
        status_code: Optional[int] = None,
        timeout: Optional[float] = None,
        **kwargs,
    ):
        """初始化网络异常

        Args:
            message: 异常消息
            url: 请求URL
            method: HTTP方法
            status_code: HTTP状态码
            timeout: 请求超时时间
            **kwargs: 其他参数
        """
        kwargs["service_name"] = "HTTP_CLIENT"
        kwargs["error_code"] = "NETWORK_ERROR"

        context = kwargs.get("context", {})
        if url:
            context["url"] = url
        if method:
            context["method"] = method
        if status_code:
            context["status_code"] = status_code
        if timeout:
            context["timeout"] = timeout
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class NotificationError(ExternalServiceError):
    """通知服务异常

    在发送通知时出现的异常。
    """

    def __init__(
        self,
        message: str,
        notification_type: Optional[str] = None,
        recipient: Optional[str] = None,
        webhook_url: Optional[str] = None,
        retry_count: Optional[int] = None,
        **kwargs,
    ):
        """初始化通知异常

        Args:
            message: 异常消息
            notification_type: 通知类型 (email/webhook等)
            recipient: 接收者
            webhook_url: Webhook URL
            retry_count: 重试次数
            **kwargs: 其他参数
        """
        kwargs["service_name"] = "NOTIFICATION"
        kwargs["error_code"] = "NOTIFICATION_ERROR"

        context = kwargs.get("context", {})
        if notification_type:
            context["notification_type"] = notification_type
        if recipient:
            context["recipient"] = recipient
        if webhook_url:
            # 隐藏敏感信息
            context["webhook_url"] = webhook_url[:50] + "..." if len(webhook_url) > 50 else webhook_url
        if retry_count:
            context["retry_count"] = retry_count
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class VectorStoreError(ExternalServiceError):
    """向量存储异常

    在操作向量数据库时出现的异常。
    """

    def __init__(
        self,
        message: str,
        operation: Optional[str] = None,
        collection_name: Optional[str] = None,
        vector_count: Optional[int] = None,
        **kwargs,
    ):
        """初始化向量存储异常

        Args:
            message: 异常消息
            operation: 操作类型 (insert/search/delete等)
            collection_name: 集合名称
            vector_count: 向量数量
            **kwargs: 其他参数
        """
        kwargs["service_name"] = "VECTOR_STORE"
        kwargs["error_code"] = "VECTOR_STORE_ERROR"

        context = kwargs.get("context", {})
        if operation:
            context["operation"] = operation
        if collection_name:
            context["collection_name"] = collection_name
        if vector_count:
            context["vector_count"] = vector_count
        kwargs["context"] = context

        super().__init__(message, **kwargs)
