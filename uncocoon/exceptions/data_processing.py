"""数据处理相关异常

定义了数据处理过程中可能出现的各种异常，包括文章处理、内容提取、
趋势分析等操作的异常。
"""

from typing import List, Optional

from .base import UncocoonException


class DataProcessingError(UncocoonException):
    """数据处理异常基类

    所有数据处理相关的异常都应该继承自这个类。
    """

    def __init__(
        self,
        message: str,
        operation: Optional[str] = None,
        data_source: Optional[str] = None,
        **kwargs,
    ):
        """初始化数据处理异常

        Args:
            message: 异常消息
            operation: 执行的操作类型
            data_source: 数据源标识
            **kwargs: 其他参数传递给基类
        """
        context = kwargs.get("context", {})
        if operation:
            context["operation"] = operation
        if data_source:
            context["data_source"] = data_source
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class ArticleProcessingError(DataProcessingError):
    """文章处理异常

    在文章获取、解析、分析等过程中出现的异常。
    """

    def __init__(
        self,
        message: str,
        article_url: Optional[str] = None,
        article_title: Optional[str] = None,
        processing_step: Optional[str] = None,
        **kwargs,
    ):
        """初始化文章处理异常

        Args:
            message: 异常消息
            article_url: 文章URL
            article_title: 文章标题
            processing_step: 处理步骤
            **kwargs: 其他参数
        """
        kwargs["operation"] = "article_processing"

        context = kwargs.get("context", {})
        if article_url:
            context["article_url"] = article_url
        if article_title:
            context["article_title"] = article_title
        if processing_step:
            context["processing_step"] = processing_step
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class ContentExtractionError(ArticleProcessingError):
    """内容提取异常

    在从网页提取内容时出现的异常。
    """

    def __init__(
        self,
        message: str,
        extraction_method: Optional[str] = None,
        response_code: Optional[int] = None,
        **kwargs,
    ):
        """初始化内容提取异常

        Args:
            message: 异常消息
            extraction_method: 提取方法
            response_code: HTTP响应码
            **kwargs: 其他参数
        """
        kwargs["processing_step"] = "content_extraction"

        context = kwargs.get("context", {})
        if extraction_method:
            context["extraction_method"] = extraction_method
        if response_code:
            context["response_code"] = response_code
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class TrendAnalysisError(DataProcessingError):
    """趋势分析异常

    在趋势计算、实体聚类等分析过程中出现的异常。
    """

    def __init__(
        self,
        message: str,
        analysis_type: Optional[str] = None,
        entity_names: Optional[List[str]] = None,
        **kwargs,
    ):
        """初始化趋势分析异常

        Args:
            message: 异常消息
            analysis_type: 分析类型
            entity_names: 相关实体名称列表
            **kwargs: 其他参数
        """
        kwargs["operation"] = "trend_analysis"

        context = kwargs.get("context", {})
        if analysis_type:
            context["analysis_type"] = analysis_type
        if entity_names:
            context["entity_names"] = entity_names[:5]  # 限制显示数量
            if len(entity_names) > 5:
                context["entity_count"] = len(entity_names)
        kwargs["context"] = context

        super().__init__(message, **kwargs)


class DeduplicationError(DataProcessingError):
    """去重异常

    在内容去重过程中出现的异常。
    """

    def __init__(
        self,
        message: str,
        deduplication_type: Optional[str] = None,
        duplicate_count: Optional[int] = None,
        **kwargs,
    ):
        """初始化去异常

        Args:
            message: 异常消息
            deduplication_type: 去重类型 (link/content)
            duplicate_count: 重复项数量
            **kwargs: 其他参数
        """
        kwargs["operation"] = "deduplication"

        context = kwargs.get("context", {})
        if deduplication_type:
            context["deduplication_type"] = deduplication_type
        if duplicate_count is not None:
            context["duplicate_count"] = duplicate_count
        kwargs["context"] = context

        super().__init__(message, **kwargs)
