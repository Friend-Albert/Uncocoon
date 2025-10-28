"""配置系统测试用例

该模块测试新的配置系统的各项功能，包括：
- 配置加载和验证
- 向后兼容性
- 类型安全
- 错误处理
"""

import os
import tempfile

import pytest
import yaml

from uncocoon.config.models import AppConfig
from uncocoon.config.loader import ConfigLoader
from uncocoon.config.adapter import ConfigManagerAdapter


class TestConfigLoader:
    """配置加载器测试"""

    def test_load_valid_config(self):
        """测试加载有效配置"""
        config_data = {
            "rss_feeds": ["https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            config = ConfigLoader.load_from_file(config_path)
            assert isinstance(config, AppConfig)
            assert config.rss_feeds == ["https://example.com/rss"]
            assert config.text_model.api_key == "test_key"
            assert config.embedding_model.embedding_dim == 1024
        finally:
            os.unlink(config_path)

    def test_invalid_config_validation(self):
        """测试配置验证"""
        config_data = {
            "rss_feeds": [],  # 空RSS列表应该失败
            "text_model": {
                "api_key": "YOUR_TEXT_MODEL_API_KEY",  # 未替换的示例值
                "base_url": "https://api.example.com",
                "model_name": "test-model",
            },
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            with pytest.raises(ValueError, match="请替换真实的API密钥"):
                ConfigLoader.load_from_file(config_path)
        finally:
            os.unlink(config_path)

    def test_invalid_rss_urls(self):
        """测试无效RSS URL"""
        config_data = {
            "rss_feeds": ["invalid-url", "https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            with pytest.raises(ValueError, match="无效的RSS URL"):
                ConfigLoader.load_from_file(config_path)
        finally:
            os.unlink(config_path)

    def test_invalid_embedding_dimension(self):
        """测试无效的嵌入维度"""
        config_data = {
            "rss_feeds": ["https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 15000,  # 超过最大值
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            with pytest.raises(ValueError):
                ConfigLoader.load_from_file(config_path)
        finally:
            os.unlink(config_path)

    def test_file_not_found(self):
        """测试配置文件不存在"""
        with pytest.raises(FileNotFoundError):
            ConfigLoader.load_from_file("nonexistent_config.yaml")

    def test_empty_config_file(self):
        """测试空配置文件"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write("")
            config_path = f.name

        try:
            with pytest.raises(ValueError, match="配置文件为空"):
                ConfigLoader.load_from_file(config_path)
        finally:
            os.unlink(config_path)


class TestConfigAdapter:
    """配置适配器测试"""

    def test_backward_compatibility(self):
        """测试向后兼容性"""
        config_data = {
            "rss_feeds": ["https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            app_config = ConfigLoader.load_from_file(config_path)
            adapter = ConfigManagerAdapter(app_config)

            # 测试原有接口
            assert adapter.get("rss_feeds") == ["https://example.com/rss"]
            assert adapter.get("nonexistent_key", "default") == "default"

            # 测试嵌套配置访问
            text_model = adapter.get("text_model")
            assert text_model["api_key"] == "test_key"

            # 测试新接口
            assert adapter.app_config.text_model.api_key == "test_key"
            assert adapter.app_config.rss_feeds == ["https://example.com/rss"]
        finally:
            os.unlink(config_path)

    def test_config_dict_structure(self):
        """测试配置字典结构"""
        config_data = {
            "rss_feeds": ["https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            app_config = ConfigLoader.load_from_file(config_path)
            adapter = ConfigManagerAdapter(app_config)

            full_config = adapter.get_full_config()

            # 验证必要的键存在
            assert "rss_feeds" in full_config
            assert "text_model" in full_config
            assert "embedding_model" in full_config
            assert "database" in full_config
            assert "scheduler" in full_config

            # 验证默认值
            assert full_config["database"]["db_path"] == "./data/important.db"
            assert full_config["scheduler"]["fetch_interval_minutes"] == 45
        finally:
            os.unlink(config_path)

    def test_reload_if_changed(self):
        """测试热重载接口（应该返回False）"""
        config_data = {
            "rss_feeds": ["https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            app_config = ConfigLoader.load_from_file(config_path)
            adapter = ConfigManagerAdapter(app_config)

            # 初始加载应该返回False（因为我们不实现热重载）
            assert adapter.reload_if_changed(is_initial_load=True) is False
            # 非初始加载也应该返回False
            assert adapter.reload_if_changed(is_initial_load=False) is False
        finally:
            os.unlink(config_path)


class TestConfigValidation:
    """配置验证测试"""

    def test_validate_config_file_valid(self):
        """测试验证有效配置文件"""
        config_data = {
            "rss_feeds": ["https://example.com/rss"],
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            assert ConfigLoader.validate_config_file(config_path) is True
        finally:
            os.unlink(config_path)

    def test_validate_config_file_invalid(self):
        """测试验证无效配置文件"""
        config_data = {
            "rss_feeds": [],  # 无效：空列表
            "text_model": {"api_key": "test_key", "base_url": "https://api.example.com", "model_name": "test-model"},
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_emb_key",
                "base_url": "https://api.example.com",
                "model_name": "test-emb-model",
                "embedding_dim": 1024,
            },
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            config_path = f.name

        try:
            assert ConfigLoader.validate_config_file(config_path) is False
        finally:
            os.unlink(config_path)
