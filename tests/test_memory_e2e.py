import types
from typing import Any, Dict, List

from uncocoon.core import SmartBriefCore


class FakeDedupService:
    def __init__(self):
        self.processed = set()

    def is_duplicate(self, link: str) -> bool:
        return False

    def mark_processed(self, link: str, content: str = ""):
        self.processed.add(link)


class DummyArticle:
    def __init__(self, aid, title="t", summary="s"):
        self.id = aid
        self.title = title
        self.summary = summary
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.importance = None

    def to_dict(self):
        return {"id": self.id, "title": self.title, "summary": self.summary, "importance": "高"}


class DummyArticleRepo:
    def __init__(self):
        self.saved = []
        self.sent_marked = []
        self.unsent_for_briefing = []
        self.unsent_for_report = []

    def save_article(self, article_model):
        self.saved.append(article_model)
        return len(self.saved)

    def get_unsent_articles_for_briefing(self):
        return self.unsent_for_briefing

    def get_unsent_articles_for_report(self):
        return self.unsent_for_report

    def mark_article_as_sent(self, aid, _type):
        self.sent_marked.append((aid, _type))

    def get_article_statistics(self):
        return {"total_articles": len(self.saved), "sent_articles": len(self.sent_marked), "unsent_articles": 0}


class DummyProcessor:
    def __init__(self, stage1_payload: Dict[str, Any]):
        self.calls = 0
        self.stats = ({"prompt_tokens": 1, "completion_tokens": 1}, {"high": 50, "medium": 0, "low": 0, "ignore": 0})
        self.briefing_agent = types.SimpleNamespace(get_last_stage1_payload=lambda: stage1_payload)

    def process_single_article(self, article):
        self.calls += 1
        result = {"summary": f"summary {article['title']}", "importance": "高", "entities": []}
        usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return result, usage, "FULL", "high"

    def get_stat(self):
        return self.stats

    def generate_briefing_analysis(self, articles):
        return {"brief": "hello"}

    def reset_stat(self):
        self.stats = ({"prompt_tokens": 0, "completion_tokens": 0}, {"high": 0, "medium": 0, "low": 0, "ignore": 0})


class DummyMemoryStore:
    def __init__(self):
        self.records: List[Dict[str, Any]] = []

    def add_entry(self, level: str, content: str, tags=None, ttl_days: int = 3):
        new_id = len(self.records) + 1
        self.records.append({"id": new_id, "level": level, "content": content, "ttl": ttl_days, "tags": tags or []})
        return new_id


class DummyFetcher:
    def __init__(self, articles):
        self.articles = articles

    def get_new_articles(self):
        return self.articles


class DummyVectorStore:
    def __init__(self):
        self.articles = []
        self.briefings = []

    def add_article(self, aid, summary):
        self.articles.append((aid, summary))

    def add_briefing(self, data):
        self.briefings.append(data)

    def delete_articles(self, ids):
        pass


class DummyNotifier:
    def __init__(self):
        self.sent_cards = []

    def send_single_article_notification(self, **kwargs):
        return True

    def send_briefing_card(self, data):
        # 不发送，返回 False 以跳过标记
        return False

    def send_alert(self, title: str, content: str):
        # 忽略告警
        return False


class DummyLLM:
    def __init__(self, memories: List[str]):
        self.memories = memories

    def chat_completion(self, *_, **__):
        import json

        return types.SimpleNamespace(content=json.dumps({"memories": self.memories}))


def make_core_with_stubs(memories: List[str]):
    core = object.__new__(SmartBriefCore)
    core.config_manager = types.SimpleNamespace(get=lambda *_a, **_k: {})
    core.db = types.SimpleNamespace(save_usage_stats=lambda *_a, **_k: None, reconnect=lambda: None)
    core.article_repo = DummyArticleRepo()
    core.trend_repo = None
    core.briefing_repo = core.article_repo
    core.link_deduplicator = None
    core.dedup_service = FakeDedupService()
    core.fetcher = DummyFetcher([])
    stage1_payload = {
        "article_summaries": " - t: s",
        "thematic_insights": [{"theme": "A", "articles": [1, 2, 3]}],
    }
    core.processor = DummyProcessor(stage1_payload=stage1_payload)
    core.vector_store = DummyVectorStore()
    core.notifier = DummyNotifier()
    core.cost_estimator = types.SimpleNamespace(calculate_cost=lambda *_a, **_k: 0.0)
    core.trend_analyzer = types.SimpleNamespace(add_entity=lambda *_a, **_k: None)
    core.memory_store = DummyMemoryStore()
    core.memory_llm = DummyLLM(memories)
    return core


def test_e2e_memory_writing_after_briefing():
    # 构造 50 篇文章
    articles = [{"title": f"t{i}", "summary": f"s{i}", "link": f"l{i}"} for i in range(50)]
    core = make_core_with_stubs(memories=["m1", "m2"])
    core.fetcher = DummyFetcher(articles)

    # 处理文章
    core.process_new_articles_task()
    assert len(core.article_repo.saved) == 50

    # 准备简报数据
    core.article_repo.unsent_for_briefing = [DummyArticle(i + 1, f"t{i}", f"s{i}") for i in range(50)]
    core.article_repo.unsent_for_report = core.article_repo.unsent_for_briefing

    # 生成简报（不发送）
    core._generate_and_send_briefing_from_db()

    # 检查记忆写入：应写入 L0，内容来自假 LLM
    contents = [rec["content"] for rec in core.memory_store.records]
    assert contents == ["m1", "m2"]
    assert all(rec["level"] == "L0" and rec["ttl"] == 5 for rec in core.memory_store.records)
