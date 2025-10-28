"""异常处理系统测试用例

该模块测试自定义异常类的功能和正确性，包括：
- 异常创建和属性
- 异常消息格式化
- 异常上下文处理
- 异常链传播
"""

from uncocoon.exceptions import (
    ArticleProcessingError,
    ConnectionError,
    DatabaseError,
    LLMServiceError,
    UncocoonException,
    ValidationError,
)


class TestUncocoonException:
    """基础异常类测试"""

    def test_basic_exception_creation(self):
        """测试基础异常创建"""
        message = "测试错误消息"
        error_code = "TEST_ERROR"

        exc = UncocoonException(message, error_code=error_code)

        assert exc.message == message
        assert exc.error_code == error_code
        assert str(exc) == f"[{error_code}] {message}"

    def test_exception_with_context(self):
        """测试带上下文的异常"""
        message = "测试错误"
        context = {"user_id": 123, "action": "test"}

        exc = UncocoonException(message, context=context)

        assert exc.context == context
        assert "user_id=123" in exc.get_detailed_message()
        assert "action=test" in exc.get_detailed_message()

    def test_exception_with_original_error(self):
        """测试带原始异常的异常链"""
        original_error = ValueError("原始错误")
        message = "包装错误"

        exc = UncocoonException(message, original_error=original_error)

        assert exc.original_error == original_error
        assert "Caused by: ValueError: 原始错误" in exc.get_detailed_message()

    def test_exception_to_dict(self):
        """测试异常转换为字典"""
        original_error = ValueError("原始")
        message = "测试消息"
        error_code = "TEST_CODE"
        context = {"key": "value"}

        exc = UncocoonException(message, error_code=error_code, context=context, original_error=original_error)

        result = exc.to_dict()

        assert result["exception_type"] == "UncocoonException"
        assert result["message"] == message
        assert result["error_code"] == error_code
        assert result["context"] == context
        assert result["original_error"]["type"] == "ValueError"
        assert result["original_error"]["message"] == "原始"


class TestDatabaseError:
    """数据库异常测试"""

    def test_database_error_creation(self):
        """测试数据库异常创建"""
        message = "数据库连接失败"
        db_path = "/test/db.sqlite"
        operation = "connect"

        exc = DatabaseError(message, database_path=db_path, operation=operation)

        assert exc.message == message
        assert exc.context["database_path"] == db_path
        assert exc.context["operation"] == operation
        assert exc.error_code == "DB_ERROR"

    def test_connection_error_creation(self):
        """测试连接异常创建"""
        message = "连接超时"
        timeout = 30.0
        retries = 3

        exc = ConnectionError(message, connection_timeout=timeout, max_retries=retries)

        assert exc.context["connection_timeout"] == timeout
        assert exc.context["max_retries"] == retries
        assert exc.error_code == "DB_CONNECTION_ERROR"
        assert exc.context["operation"] == "connect"


class TestArticleProcessingError:
    """文章处理异常测试"""

    def test_article_processing_error_creation(self):
        """测试文章处理异常创建"""
        message = "文章解析失败"
        url = "https://example.com/article"
        title = "测试文章"
        step = "content_extraction"

        exc = ArticleProcessingError(message, article_url=url, article_title=title, processing_step=step)

        assert exc.context["article_url"] == url
        assert exc.context["article_title"] == title
        assert exc.context["processing_step"] == step
        assert exc.context["operation"] == "article_processing"

    def test_detailed_message_format(self):
        """测试详细消息格式"""
        message = "处理失败"
        exc = ArticleProcessingError(message, article_url="https://test.com", article_title="测试标题")

        detailed = exc.get_detailed_message()
        assert "article_url=https://test.com" in detailed
        assert "article_title=测试标题" in detailed
        assert "operation=article_processing" in detailed


class TestLLMServiceError:
    """LLM服务异常测试"""

    def test_llm_service_error_creation(self):
        """测试LLM服务异常创建"""
        message = "API调用失败"
        model = "gpt-4"
        request_type = "completion"
        token_usage = {"prompt": 100, "completion": 50}

        exc = LLMServiceError(message, model_name=model, request_type=request_type, token_usage=token_usage)

        assert exc.context["model_name"] == model
        assert exc.context["request_type"] == request_type
        assert exc.context["token_usage"] == token_usage
        assert exc.context["service_name"] == "LLM"

    def test_service_error_context(self):
        """测试服务异常上下文"""
        exc = LLMServiceError("服务错误", service_url="https://api.example.com")

        assert exc.context["service_url"] == "https://api.example.com"
        assert exc.context["service_name"] == "LLM"


class TestValidationError:
    """配置验证异常测试"""

    def test_validation_error_creation(self):
        """测试验证异常创建"""
        message = "配置验证失败"
        field = "api_key"
        value = "invalid_key"
        rule = "required"

        exc = ValidationError(message, field_name=field, field_value=value, validation_rule=rule)

        assert exc.context["field_name"] == field
        # 如果字段名包含"key"，会被掩码处理
        if "key" in field:
            assert "******" in exc.context["field_value"]
        else:
            assert exc.context["field_value"] == str(value)
        assert exc.context["validation_rule"] == rule
        assert exc.error_code == "CONFIG_VALIDATION_ERROR"

    def test_sensitive_field_masking(self):
        """测试敏感字段信息掩码"""
        exc = ValidationError("密钥验证失败", field_name="api_key", field_value="super_secret_key_12345")

        # 敏感信息应该被掩码
        assert "******" in exc.context["field_value"]
        assert "super_secret_key_12345" not in exc.context["field_value"]

    def test_non_sensitive_field_display(self):
        """测试非敏感字段正常显示"""
        exc = ValidationError("值验证失败", field_name="max_items", field_value=10)

        assert exc.context["field_value"] == "10"


class TestExceptionChaining:
    """异常链传播测试"""

    def test_exception_chaining(self):
        """测试异常链传播"""
        try:
            # 模拟原始异常
            raise ValueError("原始数值错误")
        except ValueError as original_error:
            # 包装为自定义异常
            wrapped_error = DatabaseError("数据库操作失败", operation="insert", original_error=original_error)

            assert wrapped_error.original_error == original_error
            assert "Caused by: ValueError: 原始数值错误" in wrapped_error.get_detailed_message()

    def test_multiple_level_chaining(self):
        """测试多级异常链"""
        try:
            raise ConnectionError("网络连接失败")
        except ConnectionError as conn_error:
            try:
                raise DatabaseError("数据库操作失败", original_error=conn_error)
            except DatabaseError as db_error:
                # 再次包装
                final_error = ArticleProcessingError("文章处理失败", original_error=db_error)

                assert final_error.original_error == db_error
                assert isinstance(db_error.original_error, ConnectionError)


class TestExceptionContext:
    """异常上下文测试"""

    def test_context_merge(self):
        """测试上下文合并"""
        context1 = {"user_id": 123}
        context2 = {"action": "test"}

        exc = UncocoonException("测试错误", context=context1)

        # 添加更多上下文
        exc.context.update(context2)

        assert exc.context["user_id"] == 123
        assert exc.context["action"] == "test"

    def test_context_override(self):
        """测试上下文覆盖"""
        exc = UncocoonException("测试错误", context={"key": "original"})

        # 覆盖现有上下文
        exc.context["key"] = "new_value"

        assert exc.context["key"] == "new_value"


class TestExceptionInheritance:
    """异常继承测试"""

    def test_inheritance_hierarchy(self):
        """测试异常继承层次"""
        # 所有自定义异常都应该继承自UncocoonException
        exceptions = [
            DatabaseError("测试"),
            ConnectionError("测试"),
            ArticleProcessingError("测试"),
            LLMServiceError("测试"),
            ValidationError("测试"),
        ]

        for exc in exceptions:
            assert isinstance(exc, UncocoonException)
            assert isinstance(exc, Exception)
            assert hasattr(exc, "message")
            assert hasattr(exc, "context")
            assert hasattr(exc, "get_detailed_message")
            assert hasattr(exc, "to_dict")

    def test_specific_exception_types(self):
        """测试特定异常类型"""
        db_error = DatabaseError("测试")
        conn_error = ConnectionError("测试")

        # ConnectionError 应该是 DatabaseError 的子类
        assert isinstance(conn_error, DatabaseError)
        assert isinstance(db_error, UncocoonException)
