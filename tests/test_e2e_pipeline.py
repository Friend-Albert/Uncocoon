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

    这是一个自动使用的fixture (autouse=True)，意味着它会在所有测试之前自动运行。
    它通过拦截RotatingFileHandler的创建，强制日志写入一个临时的、隔离的文件，
    从而解决了日志文件路径在源代码中硬编码的问题。
    """
    test_log_dir = tmp_path / "logs"
    test_log_dir.mkdir()
    test_log_file = test_log_dir / "e2e_test.log"

    # 保存原始的处理器类
    original_handler = logging.handlers.RotatingFileHandler

    # 定义一个替代的构造函数
    def mock_rotating_file_handler(filename, *args, **kwargs):
        """
        这个函数在被调用时，会忽略原始的filename参数，
        并强制使用我们在测试中定义的test_log_file路径。
        """
        print(f"\n[Logger Patch] Redirecting log output to: {test_log_file}")
        return original_handler(test_log_file, *args, **kwargs)

    # 应用补丁
    monkeypatch.setattr(
        "uncocoon.logger_config.RotatingFileHandler", mock_rotating_file_handler
    )


@pytest.fixture
def temp_config(tmp_path, monkeypatch):
    """
    根据项目真实的config.yaml结构，创建并应用一个临时的、隔离的测试配置。
    """
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    temp_config_path = config_dir / "test_config.yaml"

    # 1. 加载真实的配置文件
    try:
        with open("config/config.yaml", "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f)
    except FileNotFoundError:
        pytest.fail("The real 'config/config.yaml' was not found.")

    # 2. 根据真实的结构，精确地覆写路径
    config_data["database"]["db_path"] = str(data_dir / "e2e_test.sqlite")
    config_data["deduplication_db"]["path"] = str(data_dir / "e2e_test_dedup.db")
    # 修正：lancedb是顶层键
    config_data["lancedb"] = {
        "path": str(data_dir / "e2e_test_lancedb"),
        "collection_name": "articles_test",
    }

    # 确保邮件通知在配置中被视为启用，以便我们的模拟Notifier能够被调用
    config_data.setdefault("email_notifications", {})["enabled"] = True

    # 3. 写入临时的配置文件
    with open(temp_config_path, "w", encoding="utf-8") as f:
        yaml.dump(config_data, f)

    # 4. 使用monkeypatch，让整个应用在测试期间都从这个临时配置加载
    mock_config_manager = ConfigManager(path=str(temp_config_path))
    monkeypatch.setattr("uncocoon.core.get_config_manager", lambda: mock_config_manager)
    monkeypatch.setattr(
        "uncocoon.vector_store.get_config_manager", lambda: mock_config_manager
    )
    monkeypatch.setattr(
        "uncocoon.data_fetcher.get_config_manager", lambda: mock_config_manager
    )
    monkeypatch.setattr(
        "uncocoon.database.get_config_manager", lambda: mock_config_manager
    )
    monkeypatch.setattr(
        "uncocoon.deduplication_db.get_config_manager", lambda: mock_config_manager
    )
    monkeypatch.setattr(
        "uncocoon.llm_processor.get_config_manager", lambda: mock_config_manager
    )
    monkeypatch.setattr(
        "uncocoon.notifier.get_config_manager", lambda: mock_config_manager
    )

    return str(temp_config_path)


@pytest.fixture
def mock_notifier(monkeypatch):
    """
    模拟 Notifier，使其不发送真实邮件，但可以捕获调用参数用于验证。
    """
    mock_notifier_instance = MagicMock()
    mock_notifier_instance.send_scheduled_briefing.return_value = True
    monkeypatch.setattr(
        "uncocoon.core.Notifier", MagicMock(return_value=mock_notifier_instance)
    )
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
    一个端到端测试，使用真实的数据获取和LLM调用，但模拟邮件发送和日志。
    """
    print("\n--- Starting E2E test with real LLM and data ---")
    print(f"Using temporary config: {temp_config}")

    # ARRANGE: 初始化核心业务逻辑
    core = SmartBriefCore()

    # ACT: 执行核心任务
    print("Executing core task: generate_and_send_briefing_task...")
    core.generate_and_send_briefing_task()
    print("Core task finished.")

    # ASSERT: 验证结果
    print("Verifying results...")

    # 1. 验证Notifier是否被按预期调用
    if core.fetcher.get_new_articles():  # 仅当有新文章时才进行断言
        mock_notifier.send_scheduled_briefing.assert_called_once()

        # 2. 提取并验证简报内容
        call_args, _ = mock_notifier.send_scheduled_briefing.call_args
        analysis = call_args[0]

        print("--- Generated Briefing Analysis ---")
        print(analysis)
        print("---------------------------------")

        assert isinstance(analysis, dict), "简报分析内容应该是一个字典"
        assert "review" in analysis, "简报分析字典中应包含 'review' 键"
        assert "focus_points" in analysis, "简报分析字典中应包含 'focus_points' 键"
        assert len(analysis["review"]) > 50, "简报的 'review' 内容太短，可能未成功生成"

        # 3. 验证数据库状态
        db = core.db
        stats = db.get_article_stats()
        print(f"Database stats: {stats}")

        assert stats["total_articles"] > 0
        assert stats["total_articles"] == stats["sent_articles"]
        assert stats["unsent_articles"] == 0
    else:
        print("No new articles found to process. Skipping assertions.")

    print("\nE2E test with real LLM and data passed successfully!")
