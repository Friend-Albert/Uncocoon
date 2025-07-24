import os
import re
from typing import Any, Dict

import yaml
from dotenv import dotenv_values

from uncocoon.logger_config import logger


class ConfigManager:
    """
    管理应用程序配置的加载、访问和重新加载。
    """

    def __init__(self, path="config/config.yaml"):
        self.path = path
        self.config = {}
        self.last_mtime = -1
        # 初始加载。old_config为空，因此所有键都将被记录为“已添加”
        self.reload_if_changed(is_initial_load=True)

    def _get_mtime(self) -> float:
        """获取配置文件的最后修改时间。"""
        try:
            return os.path.getmtime(self.path)
        except FileNotFoundError:
            return -1

    def _load(self) -> Dict[str, Any]:
        """加载配置文件。"""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f) or {}

            env_vars = dotenv_values()

            def _substitute_env_vars(value):
                if isinstance(value, str):
                    # 查找并替换 ${VAR_NAME} 模式
                    match = re.match(r"^\$\{(\w+)\}$", value)
                    if match:
                        var_name = match.group(1)
                        if var_name in env_vars:
                            return env_vars[var_name]
                        else:
                            logger.warning(
                                f"环境变量 '{var_name}' 在 .env 文件中未找到。"
                            )
                            return value
                    return value
                elif isinstance(value, dict):
                    return {k: _substitute_env_vars(v) for k, v in value.items()}
                elif isinstance(value, list):
                    return [_substitute_env_vars(item) for item in value]
                else:
                    return value

            return _substitute_env_vars(config)

        except FileNotFoundError:
            logger.error(f"配置文件未找到: {self.path}")
            return self.config if self.config else {}
        except Exception as e:
            logger.error(f"加载配置文件时出错: {e}")
            return self.config if self.config else {}

    def _log_config_changes(self, old_config: Dict, new_config: Dict, prefix=""):
        """递归比较两个配置字典并记录差异。"""
        old_keys = set(old_config.keys())
        new_keys = set(new_config.keys())
        sensitive_keys = ["api_key", "password"]

        added_keys = new_keys - old_keys
        for key in added_keys:
            logger.info(f"配置变更: 添加了新键 '{prefix}{key}'")

        removed_keys = old_keys - new_keys
        for key in removed_keys:
            logger.info(f"配置变更: 移除了键 '{prefix}{key}'")

        common_keys = old_keys & new_keys
        for key in common_keys:
            old_val = old_config[key]
            new_val = new_config[key]

            if isinstance(old_val, dict) and isinstance(new_val, dict):
                self._log_config_changes(old_val, new_val, prefix=f"{prefix}{key}.")
            elif old_val != new_val:
                full_key_path = f"{prefix}{key}"
                if key in sensitive_keys:
                    logger.info(f"配置变更: '{full_key_path}' 的值已更新。")
                else:
                    logger.info(
                        f"配置变更: '{full_key_path}' 的值从 '{old_val}' "
                        f"更新为 '{new_val}'"
                    )

    def get(self, key: str, default: Any = None) -> Any:
        """从配置中获取特定值。"""
        return self.config.get(key, default)

    def get_full_config(self) -> Dict[str, Any]:
        """返回整个配置字典。"""
        return self.config

    def reload_if_changed(self, is_initial_load: bool = False) -> bool:
        """
        如果文件已被修改，则重新加载配置。
        如果配置已重新加载，则返回True，否则返回False。
        """
        current_mtime = self._get_mtime()
        if current_mtime == -1:
            if self.last_mtime != -1:  # 仅在之前找到过文件时才记录警告
                logger.warning(f"未找到配置文件 {self.path}。使用上一次已知/默认配置。")
            return False

        if current_mtime > self.last_mtime:
            if not is_initial_load:
                logger.info(f"配置文件 {self.path} 已更改。正在重新加载...")

            old_config = self.config
            new_config = self._load()

            if not is_initial_load:
                self._log_config_changes(old_config, new_config)

            self.config = new_config
            self.last_mtime = current_mtime
            if not is_initial_load:
                logger.debug("配置已成功重新加载。")
            return True
        return False


# 创建一个全局ConfigManager实例，供整个应用程序使用
_config_manager_instance = None


def get_config_manager():
    global _config_manager_instance
    if _config_manager_instance is None:
        _config_manager_instance = ConfigManager()
    return _config_manager_instance
