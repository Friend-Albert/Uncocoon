import yaml
import sys
import os
from typing import Dict, Any
from smartbrief.logger_config import logger

class ConfigManager:
    """
    Manages loading, accessing, and reloading the application's configuration.
    """
    def __init__(self, path="config/config.yaml"):
        self.path = path
        self.config = {}
        self.last_mtime = -1
        # Initial load. old_config is empty so all keys will be logged as 'added'
        self.reload_if_changed(is_initial_load=True)

    def _get_mtime(self) -> float:
        """Get the last modification time of the config file."""
        try:
            return os.path.getmtime(self.path)
        except FileNotFoundError:
            return -1

    def _load(self) -> Dict[str, Any]:
        """Load the config file."""
        try:
            with open(self.path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        except FileNotFoundError:
            logger.error(f"Config file not found at: {self.path}")
            return self.config if self.config else {}
        except Exception as e:
            logger.error(f"Error loading config file: {e}")
            return self.config if self.config else {}

    def _log_config_changes(self, old_config: Dict, new_config: Dict, prefix=""):
        """Recursively compares two config dicts and logs the differences."""
        old_keys = set(old_config.keys())
        new_keys = set(new_config.keys())
        sensitive_keys = ['api_key', 'password']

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
                    logger.info(f"配置变更: '{full_key_path}' 的值从 '{old_val}' 更新为 '{new_val}'")

    def get(self, key: str, default: Any = None) -> Any:
        """Get a specific value from the configuration."""
        return self.config.get(key, default)

    def get_full_config(self) -> Dict[str, Any]:
        """Return the entire configuration dictionary."""
        return self.config

    def reload_if_changed(self, is_initial_load: bool = False) -> bool:
        """
        Reload the configuration if the file has been modified.
        Returns True if the config was reloaded, False otherwise.
        """
        current_mtime = self._get_mtime()
        if current_mtime == -1:
            if self.last_mtime != -1: # Only log warning if it was found before
                logger.warning(f"Config file {self.path} not found. Using last known/default config.")
            return False

        if current_mtime > self.last_mtime:
            if not is_initial_load:
                logger.info(f"Config file {self.path} has changed. Reloading...")
            
            old_config = self.config
            new_config = self._load()
            
            if not is_initial_load:
                self._log_config_changes(old_config, new_config)

            self.config = new_config
            self.last_mtime = current_mtime
            if not is_initial_load:
                logger.debug("Configuration reloaded successfully.")
            return True
        return False

# Create a global instance of the ConfigManager to be used throughout the application
config_manager = ConfigManager()
