"""向后兼容适配器模块

该模块提供适配器类，将新的类型安全配置模型包装成原有的字典接口，
确保现有代码无需修改即可使用新的配置系统。
"""

from typing import Any, Dict

from uncocoon.config.models import AppConfig
from uncocoon.logger_config import logger


class ConfigManagerAdapter:
    """配置管理器适配器，提供向后兼容的接口

    该类将Pydantic配置模型包装成原有的字典接口，
    确保现有代码可以无缝使用新的配置系统。
    """

    def __init__(self, app_config: AppConfig):
        """初始化适配器

        Args:
            app_config: 类型安全的配置对象
        """
        self._app_config = app_config
        self._config_dict = self._convert_to_dict(app_config)
        self._hot_reload_warned = False  # 仅提示一次热重载不支持

    def _convert_to_dict(self, app_config: AppConfig) -> Dict[str, Any]:
        """将Pydantic模型转换为字典格式，保持向后兼容

        Args:
            app_config: Pydantic配置对象

        Returns:
            Dict[str, Any]: 兼容原有格式的配置字典
        """
        return {
            "rss_feeds": app_config.rss_feeds,
            "filter_keywords": app_config.filter_keywords,
            "text_model": app_config.text_model.model_dump(),
            "tavily_api_key": app_config.tavily_api_key,
            "embedding_model": app_config.embedding_model.model_dump(),
            "database": app_config.database.model_dump(),
            "lancedb": app_config.lancedb.model_dump(),
            "deduplication_db": app_config.deduplication_db,
            "scheduler": app_config.scheduler.model_dump(),
            "notifier": app_config.notifier.model_dump(),
            "costs": app_config.costs.costs if app_config.costs else {},
        }

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值，保持原有接口

        Args:
            key: 配置键
            default: 默认值

        Returns:
            Any: 配置值
        """
        return self._config_dict.get(key, default)

    def get_full_config(self) -> Dict[str, Any]:
        """获取完整配置，保持原有接口

        Returns:
            Dict[str, Any]: 完整配置字典的副本
        """
        return self._config_dict.copy()

    def reload_if_changed(self, is_initial_load: bool = False) -> bool:
        """为了向后兼容，保留此方法但不实现热重载

        Args:
            is_initial_load: 是否为初始加载

        Returns:
            bool: 总是返回False，表示未重新加载
        """
        if not is_initial_load and not self._hot_reload_warned:
            logger.warning("配置热重载功能暂不支持，请使用reload_config()函数或重启应用")
            self._hot_reload_warned = True
        return False

    @property
    def app_config(self) -> AppConfig:
        """获取新的类型安全配置对象

        Returns:
            AppConfig: Pydantic配置对象
        """
        return self._app_config
