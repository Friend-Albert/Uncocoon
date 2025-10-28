"""基础异常类定义

定义了Uncocoon项目的基础异常类，所有自定义异常都应该继承自这个基础类。
提供统一的异常接口和错误处理机制。
"""

from typing import Any, Dict, Optional


class UncocoonException(Exception):
    """Uncocoon项目的基础异常类

    所有自定义异常都应该继承自这个类，提供统一的异常处理接口。

    Attributes:
        message: 异常消息
        error_code: 错误代码，用于程序化处理
        context: 异常上下文信息
        original_error: 原始异常对象
    """

    def __init__(
        self,
        message: str,
        error_code: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        original_error: Optional[Exception] = None,
    ):
        """初始化异常

        Args:
            message: 异常消息
            error_code: 错误代码
            context: 异常上下文信息
            original_error: 原始异常对象
        """
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.context = context or {}
        self.original_error = original_error

    def __str__(self) -> str:
        """返回异常的字符串表示"""
        if self.error_code:
            return f"[{self.error_code}] {self.message}"
        return self.message

    def __repr__(self) -> str:
        """返回异常的详细表示"""
        return f"{self.__class__.__name__}('{self.message}', error_code='{self.error_code}')"

    def get_detailed_message(self) -> str:
        """获取详细的异常信息，包含上下文"""
        details = [str(self)]

        if self.context:
            context_parts = [f"{k}={v}" for k, v in self.context.items()]
            details.append(f"Context: {', '.join(context_parts)}")

        if self.original_error:
            details.append(f"Caused by: {type(self.original_error).__name__}: {self.original_error}")

        return " | ".join(details)

    def to_dict(self) -> Dict[str, Any]:
        """将异常转换为字典格式，便于日志记录和API响应"""
        return {
            "exception_type": self.__class__.__name__,
            "message": self.message,
            "error_code": self.error_code,
            "context": self.context,
            "original_error": {
                "type": type(self.original_error).__name__ if self.original_error else None,
                "message": str(self.original_error) if self.original_error else None,
            },
        }
