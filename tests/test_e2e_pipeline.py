import logging
import logging.handlers
from unittest.mock import MagicMock

import pytest
import yaml

from uncocoon.config import ConfigManager
from uncocoon.core import SmartBriefCore
from uncocoon.data_fetcher import DataFetcher


@pytest.fixture(autouse=True)
def patch_logger(monkeypatch, tmp_path):
    """
    通过补丁自动重定向日志文件到临时目录。
    """
    test_log_dir = tmp_path / "logs"
    test_log_dir.mkdir()
    test_log_file = test_log_dir / "e2e_test.log"

    original_handler = logging.handlers.RotatingFileHandler

    def mock_rotating_file_handler(filename, *args, **kwargs):
        return original_handler(test_log_file, *args, **kwargs)

    monkeypatch.setattr("uncocoon.logger_config.RotatingFileHandler", mock_rotating_file_handler)


@pytest.fixture
def temp_config(tmp_path, monkeypatch):
    """
    创建并应用一个临时的、隔离的测试配置。
    """
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    temp_config_path = config_dir / "test_config.yaml"

    try:
        with open("config/config_example.yaml", "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f)
    except FileNotFoundError:
        pytest.fail("The 'config/config_example.yaml' was not found.")

    # 精确地覆写路径
    config_data["database"]["db_path"] = str(data_dir / "e2e_test.sqlite")
    config_data["deduplication_db"]["path"] = str(data_dir / "e2e_test_dedup.db")
    config_data["lancedb"] = {
        "path": str(data_dir / "e2e_test_lancedb"),
        "collection_name": "articles_test",
    }

    # 确保通知器在配置中被视为启用，以便我们的模拟Notifier能够被调用
    config_data.setdefault("notifier", {})["feishu_webhook_url"] = "https://test.com/webhook"

    with open(temp_config_path, "w", encoding="utf-8") as f:
        yaml.dump(config_data, f)

    mock_config_manager = ConfigManager(path=str(temp_config_path))

    # 为所有需要配置的模块打补丁
    modules_to_patch = [
        "uncocoon.core",
        "uncocoon.vector_store",
        "uncocoon.data_fetcher",
        "uncocoon.database",
        "uncocoon.deduplication_db",
        "uncocoon.llm_processor",
        "uncocoon.notifier",
    ]
    for module in modules_to_patch:
        monkeypatch.setattr(f"{module}.get_config_manager", lambda: mock_config_manager)

    return str(temp_config_path)


@pytest.fixture
def mock_notifier(monkeypatch):
    """
    模拟 Notifier，使其不发送真实网络请求，但可以捕获调用参数用于验证。
    """
    mock_notifier_instance = MagicMock()
    # 更新：模拟新的方法
    mock_notifier_instance.send_briefing_card.return_value = True
    monkeypatch.setattr("uncocoon.core.Notifier", MagicMock(return_value=mock_notifier_instance))
    return mock_notifier_instance


@pytest.fixture
def patched_data_fetcher(monkeypatch):
    """
    对真实的DataFetcher进行“修补”，使其在获取新文章后，最多只返回10篇。
    """
    original_get_new_articles = DataFetcher.get_new_articles

    def limited_get_new_articles(self):
        articles = original_get_new_articles(self)
        print(f"[DataFetcher] Found {len(articles)} new articles, processing up to 10.")
        return articles[:10]

    monkeypatch.setattr(DataFetcher, "get_new_articles", limited_get_new_articles)


@pytest.mark.e2e
def test_e2e_real_llm_and_data(temp_config, mock_notifier, patched_data_fetcher):
    """
    一个端到端测试，使用真实的数据获取和LLM调用，但模拟通知发送和日志。
    """
    print("\n--- Starting E2E test with real LLM and data ---")
    print(f"Using temporary config: {temp_config}")

    core = SmartBriefCore()

    print("Executing core task: run_scheduled_briefing_cycle...")
    # 注意：我们应该调用更高层级的编排方法来模拟真实场景
    core.run_scheduled_briefing_cycle()
    print("Core task finished.")

    print("Verifying results...")

    # 仅当有新文章时才进行断言
    # 注意：由于我们无法预知RSS源是否有更新，此断言可能在某些时候不会执行
    if mock_notifier.send_briefing_card.called:
        mock_notifier.send_briefing_card.assert_called_once()

        # 更新：提取并验证新的 briefing_data 结构
        call_args, _ = mock_notifier.send_briefing_card.call_args
        briefing_data = call_args[0]

        print("--- Captured Briefing Data ---")
        print(briefing_data)
        print("---------------------------------")

        assert isinstance(briefing_data, dict), "传递给通知器的数据应该是一个字典"
        assert "analysis" in briefing_data, "简报数据中应包含 'analysis' 键"
        assert "articles" in briefing_data, "简报数据中应包含 'articles' 键"

        analysis = briefing_data.get("analysis", {})
        assert "review" in analysis, "简报分析字典中应包含 'review' 键"
        assert "focus_points" in analysis, "简报分析字典中应包含 'focus_points' 键"
        assert len(analysis.get("review", "")) > 10, "简报的 'review' 内容太短，可能未成功生成"

        db = core.db
        stats = db.get_article_stats()
        print(f"Database stats: {stats}")

        assert stats["total_articles"] > 0
        assert stats["total_articles"] == stats["sent_articles"]
        assert stats["unsent_articles"] == 0
    else:
        print("No new articles found or Notifier not called. Skipping assertions.")

    print("\nE2E test with real LLM and data passed successfully!")
