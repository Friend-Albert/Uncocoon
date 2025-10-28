"""自定义异常模块

该模块定义了Uncocoon项目的异常类层次结构，提供清晰的错误分类和详细的错误信息。

主要异常类别：
- UncocoonException: 基础异常类
- DataProcessingError: 数据处理相关异常
- DatabaseError: 数据库操作异常
- ExternalServiceError: 外部服务异常
- ConfigurationError: 配置相关异常

使用示例：
    from uncocoon.exceptions import LLMServiceError, DatabaseError

    try:
        # 业务逻辑
        pass
    except LLMServiceError as e:
        logger.error(f"LLM服务调用失败: {e}")
        raise
"""

# 基础异常类
from .base import UncocoonException

# 配置异常
from .configuration import (
    ConfigurationError,
    ValidationError,
)

# 数据处理异常
from .data_processing import (
    ArticleProcessingError,
    ContentExtractionError,
    DataProcessingError,
    TrendAnalysisError,
)

# 数据库异常
from .database import (
    ConnectionError,
    DatabaseError,
    DataIntegrityError,
    QueryError,
)

# 外部服务异常
from .external_services import (
    ExternalServiceError,
    LLMConnectionError,
    LLMServiceError,
    NetworkError,
    NotificationError,
)

# 导出所有异常类
__all__ = [
    # 基础异常
    "UncocoonException",
    # 数据处理异常
    "DataProcessingError",
    "ArticleProcessingError",
    "ContentExtractionError",
    "TrendAnalysisError",
    # 数据库异常
    "DatabaseError",
    "ConnectionError",
    "QueryError",
    "DataIntegrityError",
    # 外部服务异常
    "ExternalServiceError",
    "LLMServiceError",
    "LLMConnectionError",
    "NetworkError",
    "NotificationError",
    # 配置异常
    "ConfigurationError",
    "ValidationError",
]
