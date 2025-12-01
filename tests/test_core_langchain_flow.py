import types

from uncocoon.core import SmartBriefCore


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
        return {"total_articles": 0, "sent_articles": 0, "unsent_articles": 0}


class DummyProcessor:
    def __init__(self):
        self.calls = 0
        self.stats = ({"prompt_tokens": 1, "completion_tokens": 1}, {"high": 1, "medium": 0, "low": 0, "ignore": 0})

    def process_single_article(self, article):
        self.calls += 1
        result = {"summary": "ok", "importance": "高", "entities": ["A"]}
        usage = {"prompt_tokens": 5, "completion_tokens": 5}
        return result, usage, "FULL", "high"

    def get_stat(self):
        return self.stats

    def generate_briefing_analysis(self, articles):
        return {"brief": "hello"}

    def reset_stat(self):
        self.stats = ({"prompt_tokens": 0, "completion_tokens": 0}, {"high": 0, "medium": 0, "low": 0, "ignore": 0})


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


class DummyTrendAnalyzer:
    def __init__(self):
        self.entities = []

    def add_entity(self, e):
        self.entities.append(e)


class DummyNotifier:
    def __init__(self):
        self.sent_cards = []
        self.sent_single = []

    def send_single_article_notification(self, **kwargs):
        self.sent_single.append(kwargs)

    def send_briefing_card(self, data):
        self.sent_cards.append(data)
        return True


class DummyFetcher:
    def __init__(self, articles):
        self.articles = articles

    def get_new_articles(self):
        return self.articles


class DummyDB:
    def save_usage_stats(self, *_args, **_kwargs):
        return None

    def reconnect(self):
        return None


def make_core():
    core = object.__new__(SmartBriefCore)
    core.config_manager = types.SimpleNamespace(get=lambda *_a, **_k: {})
    core.db = DummyDB()
    core.article_repo = DummyArticleRepo()
    core.trend_repo = None
    core.briefing_repo = core.article_repo
    core.link_deduplicator = None
    core.fetcher = DummyFetcher([])
    core.processor = DummyProcessor()
    core.vector_store = DummyVectorStore()
    core.notifier = DummyNotifier()
    core.cost_estimator = types.SimpleNamespace(calculate_cost=lambda *_a, **_k: 0.0)
    core.trend_analyzer = DummyTrendAnalyzer()
    return core


def test_process_new_articles_flow():
    core = make_core()
    core.fetcher = DummyFetcher([{"title": "t1", "summary": "s1", "link": "l1"}])
    core.process_new_articles_task()
    assert core.article_repo.saved, "article should be saved"
    assert core.vector_store.articles == [(1, "ok")]
    assert core.trend_analyzer.entities == ["A"]


def test_generate_and_send_briefing():
    core = make_core()
    art1 = DummyArticle(1, "t1", "s1")
    core.article_repo.unsent_for_briefing = [art1]
    core.article_repo.unsent_for_report = [art1]
    core._generate_and_send_briefing_from_db()
    assert core.vector_store.briefings, "briefing should be added to vector store"
    assert core.article_repo.sent_marked == [(1, "briefing")]
    assert core.notifier.sent_cards, "briefing card should be sent"
