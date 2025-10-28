"""配置管理模块

该模块提供了类型安全的配置管理功能，同时保持向后兼容性。
主要特性：
- 使用Pydantic进行类型验证
- 支持配置文件验证
- 向后兼容原有接口
- 提供新的类型安全接口

使用方式：
# 传统方式（向后兼容）
from uncocoon.config import get_config_manager
config = get_config_manager()
rss_feeds = config.get('rss_feeds')

# 新的类型安全方式
from uncocoon.config import get_typed_config
config = get_typed_config()
rss_feeds = config.rss_feeds
"""

from .adapter import ConfigManagerAdapter
from .loader import ConfigLoader
from .models import AppConfig

# 向后兼容的全局实例
_config_manager_adapter = None


def get_config_manager():
    """获取配置管理器实例（向后兼容接口）

    返回:
        ConfigManagerAdapter: 提供原有get()方法接口的适配器
    """
    global _config_manager_adapter
    if _config_manager_adapter is None:
        try:
            # 尝试加载用户配置
            app_config = ConfigLoader.load_from_file()
        except FileNotFoundError:
            from uncocoon.logger_config import logger

            logger.warning("用户配置文件不存在，尝试加载示例配置")
            try:
                app_config = ConfigLoader.load_from_example()
            except FileNotFoundError:
                logger.error("示例配置文件也不存在，请检查配置文件")
                raise
        except Exception as e:
            from uncocoon.logger_config import logger

            logger.error(f"加载配置失败: {e}")
            raise

        _config_manager_adapter = ConfigManagerAdapter(app_config)

    return _config_manager_adapter


def get_typed_config():
    """获取类型安全的配置对象（新接口）

    返回:
        AppConfig: 类型安全的配置对象，支持IDE智能提示
    """
    return get_config_manager().app_config


def reload_config():
    """重新加载配置（新接口）

    返回:
        bool: 重新加载是否成功
    """
    global _config_manager_adapter
    try:
        app_config = ConfigLoader.load_from_file()
        _config_manager_adapter = ConfigManagerAdapter(app_config)
        from uncocoon.logger_config import logger

        logger.info("配置重新加载成功")
        return True
    except Exception as e:
        from uncocoon.logger_config import logger

        logger.error(f"配置重新加载失败: {e}")
        return False
