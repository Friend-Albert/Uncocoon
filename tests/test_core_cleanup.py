"""SmartBriefCore 清理逻辑测试"""

from uncocoon.core import SmartBriefCore


class FakeArticleRepo:
    def __init__(self, old_ids):
        self.old_ids = list(old_ids)
        self.deleted_with = None
        self.delete_called_with = None

    def get_old_article_ids(self, retention_days):
        self.requested_days = retention_days
        return list(self.old_ids)

    def delete_old_articles(self, retention_days):
        self.delete_called_with = retention_days
        return len(self.old_ids)


class FakeVectorStore:
    def __init__(self):
        self.deleted_article_ids = None

    def delete_articles(self, ids):
        self.deleted_article_ids = list(ids)


class FakeBriefingRepo:
    def __init__(self):
        self.deleted_reports_days = None

    def delete_expired_briefings(self, days):
        self.deleted_reports_days = days
        return 0


def make_core(old_ids):
    core = object.__new__(SmartBriefCore)
    core.article_repo = FakeArticleRepo(old_ids)
    core.vector_store = FakeVectorStore()
    core.briefing_repo = FakeBriefingRepo()
    core._refresh_storage_connections = lambda: None
    return core


def test_run_cleanup_tasks_deletes_vectors_and_articles():
    core = make_core([1, 2, 3])
    core.run_cleanup_tasks(article_retention_days=5, report_retention_days=7)

    assert core.vector_store.deleted_article_ids == [1, 2, 3]
    assert core.article_repo.delete_called_with == 5
    assert core.briefing_repo.deleted_reports_days == 7


def test_run_cleanup_tasks_skips_vector_delete_when_no_old_articles():
    core = make_core([])
    core.run_cleanup_tasks(article_retention_days=10, report_retention_days=3)

    assert core.vector_store.deleted_article_ids is None
    assert core.article_repo.delete_called_with is None
