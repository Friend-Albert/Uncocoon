"""配置相关异常

定义了配置加载、验证等过程中可能出现的异常。
"""

from typing import Any, List, Optional

from .base import UncocoonException


class ConfigurationError(UncocoonException):
    """配置异常基类

    所有配置相关的异常都应该继承自这个类。
    """

    def __init__(
        self,
        message: str,
        config_file_path: Optional[str] = None,
        config_section: Optional[str] = None,
        **kwargs,
    ):
        """初始化配置异常

        Args:
            message: 异常消息
            config_file_path: 配置文件路径
            config_section: 配置节名
            **kwargs: 其他参数传递给基类
        """
        kwargs["error_code"] = kwargs.get("error_code", "CONFIG_ERROR")

        context = kwargs.get("context", {})
        if config_file_path:
            context["config_file_path"] = config_file_path
        if config_section:
            context["config_section"] = config_section
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class ValidationError(ConfigurationError):
    """配置验证异常

    在配置验证失败时抛出的异常。
    """

    def __init__(
        self,
        message: str,
        field_name: Optional[str] = None,
        field_value: Optional[Any] = None,
        validation_rule: Optional[str] = None,
        expected_type: Optional[str] = None,
        **kwargs,
    ):
        """初始化验证异常

        Args:
            message: 异常消息
            field_name: 字段名
            field_value: 字段值
            validation_rule: 验证规则
            expected_type: 期望类型
            **kwargs: 其他参数
        """
        kwargs["error_code"] = "CONFIG_VALIDATION_ERROR"

        context = kwargs.get("context", {})
        if field_name:
            context["field_name"] = field_name
        if field_value is not None:
            # 对于敏感信息，只显示类型
            if "key" in field_name.lower() or "password" in field_name.lower():
                context["field_value"] = f"{type(field_value).__name__}******"
            else:
                context["field_value"] = str(field_value)
        if validation_rule:
            context["validation_rule"] = validation_rule
        if expected_type:
            context["expected_type"] = expected_type
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class MissingConfigurationError(ConfigurationError):
    """配置缺失异常

    在必需的配置项缺失时抛出的异常。
    """

    def __init__(
        self,
        message: str,
        missing_keys: Optional[List[str]] = None,
        config_source: Optional[str] = None,
        **kwargs,
    ):
        """初始化配置缺失异常

        Args:
            message: 异常消息
            missing_keys: 缺失的配置键列表
            config_source: 配置来源
            **kwargs: 其他参数
        """
        kwargs["error_code"] = "MISSING_CONFIG_ERROR"

        context = kwargs.get("context", {})
        if missing_keys:
            context["missing_keys"] = missing_keys
        if config_source:
            context["config_source"] = config_source
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class InvalidFormatError(ConfigurationError):
    """格式错误异常

    在配置文件格式不正确时抛出的异常。
    """

    def __init__(
        self,
        message: str,
        file_format: Optional[str] = None,
        parsing_error: Optional[str] = None,
        line_number: Optional[int] = None,
        **kwargs,
    ):
        """初始化格式错误异常

        Args:
            message: 异常消息
            file_format: 文件格式 (YAML/JSON等)
            parsing_error: 解析错误详情
            line_number: 错误行号
            **kwargs: 其他参数
        """
        kwargs["error_code"] = "INVALID_FORMAT_ERROR"

        context = kwargs.get("context", {})
        if file_format:
            context["file_format"] = file_format
        if parsing_error:
            context["parsing_error"] = parsing_error
        if line_number:
            context["line_number"] = line_number
        kwargs["context"] = context

        super().__init__(message, **kwargs)
