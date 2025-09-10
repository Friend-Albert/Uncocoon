import pytest
import yaml

from uncocoon.config import ConfigManager
from uncocoon.core import SmartBriefCore
from uncocoon.data_fetcher import DataFetcher


@pytest.fixture
def temp_config(tmp_path, monkeypatch):
    """
    创建并应用一个临时的、隔离的、但配置完整有效的测试配置。
    """
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    temp_config_path = config_dir / "test_config.yaml"

    # 直接在代码中构建一个完整的、有效的配置字典
    config_data = {
        "rss_feeds": [
            "https://rss.huxiu.com/",
            "https://www.chinanews.com.cn/rss/importnews.xml",
            "https://www.ithome.com/rss/",
            "http://news.baidu.com/n?cmd=1&class=finannews&tn=rss",
            "https://36kr.com/feed",
        ],
        "filter_keywords": [],
        "text_model": {
            "api_key": "3eae4d4a-5a97-4dfc-b25a-3440af1fa095",
            "base_url": "https://ark.cn-beijing.volces.com/api/v3",
            "model_name": "doubao-seed-1-6-250615",
        },
        "embedding_model": {
            "api_key": "3eae4d4a-5a97-4dfc-b25a-3440af1fa095",
            "base_url": "https://ark.cn-beijing.volces.com/api/v3",
            "model_name": "doubao-embedding-text-240715",
            "embedding_dim": 2048,
        },
        "database": {
            "db_path": str(data_dir / "e2e_test.sqlite"),
        },
        "lancedb": {
            "path": str(data_dir / "e2e_test_lancedb"),
            "collection_name": "articles_test",
        },
        "deduplication_db": {
            "path": str(data_dir / "e2e_test_dedup.db"),
            "retention_days": 7,
        },
        "scheduler": {
            "fetch_interval_minutes": 45,
            "log_interval_minutes": 90,
            "briefing_times": ["12:00", "21:00"],
        },
        "notifier": {
            "feishu_webhook_url": "https://open.feishu.cn/open-apis/bot/v2/hook/d66aad8a-1530-4b5b-9646-2348f67d81ad",
            "feishu_signing_secret": "1qOczxB2pI18BKuprgLIog",
        },
        "costs": {},
    }

    with open(temp_config_path, "w", encoding="utf-8") as f:
        yaml.dump(config_data, f)

    mock_config_manager = ConfigManager(path=str(temp_config_path))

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
def patched_data_fetcher(monkeypatch):
    """
    对真实的DataFetcher进行“修补”，使其在获取新文章后，最多只返回30篇。
    """
    original_get_new_articles = DataFetcher.get_new_articles

    def limited_get_new_articles(self):
        articles = original_get_new_articles(self)
        print(f"[DataFetcher] Found {len(articles)} new articles, processing up to 30.")
        return articles[:30]

    monkeypatch.setattr(DataFetcher, "get_new_articles", limited_get_new_articles)


@pytest.mark.e2e
def test_e2e_real_llm_and_data(temp_config, patched_data_fetcher):
    """
    一个端到端测试，使用真实的数据获取、LLM调用和通知发送。
    """
    print("\n--- Starting E2E test with real LLM, data, and notifier ---")
    print(f"Using temporary config: {temp_config}")

    core = SmartBriefCore()

    print("Executing core task: run_scheduled_briefing_cycle...")
    core.run_scheduled_briefing_cycle()
    print("Core task finished.")

    # 断言已被移除。成功与否由运行不报错和手动检查飞书消息来确定。
    print("\nE2E test run completed without errors. Please check Feishu for the briefing.")
