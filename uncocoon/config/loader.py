"""配置加载器模块

该模块负责从各种来源加载配置文件，并进行验证和转换。
支持从YAML文件、示例配置等来源加载配置。
"""

import os

import yaml

from uncocoon.config.models import AppConfig
from uncocoon.logger_config import logger


class ConfigLoader:
    """配置加载器，负责从文件加载和验证配置"""

    @staticmethod
    def load_from_file(config_path: str = "config/config.yaml") -> AppConfig:
        """从YAML文件加载配置

        Args:
            config_path: 配置文件路径

        Returns:
            AppConfig: 验证后的配置对象

        Raises:
            FileNotFoundError: 配置文件不存在
            ValueError: 配置格式错误或验证失败
        """
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_data = yaml.safe_load(f)

            if not config_data:
                raise ValueError("配置文件为空")

            # 转换为Pydantic模型，自动进行验证
            app_config = AppConfig(**config_data)
            logger.info(f"配置加载成功: {config_path}")
            return app_config

        except yaml.YAMLError as e:
            raise ValueError(f"YAML格式错误: {e}")
        except Exception as e:
            # 将Pydantic的ValidationError转换为ValueError，保持接口一致性
            if "validation error" in str(e).lower():
                # 提取验证错误的核心信息
                error_msg = str(e)
                if "请替换真实的" in error_msg:
                    raise ValueError("请替换真实的API密钥")
                elif "List should have at least" in error_msg:
                    raise ValueError("RSS订阅列表不能为空")
                else:
                    raise ValueError(f"配置验证失败: {error_msg}")
            logger.error(f"加载配置文件失败: {e}")
            raise

    @staticmethod
    def load_from_example() -> AppConfig:
        """从示例配置加载（用于开发环境）

        Returns:
            AppConfig: 示例配置对象

        Raises:
            FileNotFoundError: 示例配置文件不存在
            ValueError: 示例配置验证失败
        """
        example_path = "config/config_example.yaml"
        return ConfigLoader.load_from_file(example_path)

    @staticmethod
    def create_default_config(output_path: str = "config/config.yaml") -> None:
        """创建默认配置文件

        Args:
            output_path: 输出配置文件路径

        Raises:
            FileNotFoundError: 示例配置文件不存在
        """
        if os.path.exists(output_path):
            logger.warning(f"配置文件已存在: {output_path}")
            return

        # 创建示例配置的副本
        example_path = "config/config_example.yaml"
        if os.path.exists(example_path):
            import shutil

            # 确保输出目录存在
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            shutil.copy2(example_path, output_path)
            logger.info(f"已创建默认配置文件: {output_path}")
        else:
            raise FileNotFoundError(f"示例配置文件不存在: {example_path}")

    @staticmethod
    def validate_config_file(config_path: str) -> bool:
        """验证配置文件是否有效

        Args:
            config_path: 配置文件路径

        Returns:
            bool: 配置是否有效
        """
        try:
            ConfigLoader.load_from_file(config_path)
            return True
        except Exception as e:
            logger.error(f"配置文件验证失败: {e}")
            return False
