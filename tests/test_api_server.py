"""FastAPI 服务层测试，验证主要端点的依赖集成。"""

import asyncio

from fastapi.testclient import TestClient

from uncocoon.api.server import app, get_core_agent


class StubVectorStore:
    def list_all_briefings(self, sort_by, ascending, limit):
        self.called_with = (sort_by, ascending, limit)
        return [
            {
                "briefing_summary": "今日要闻",
                "generation_date": "2024-01-01 00:00:00",
            }
        ]


class StubTrendRepo:
    def get_all_trends(self, sort_by="score", limit=20):
        self.called_with = (sort_by, limit)
        return []


class StubArticleRepo:
    def get_articles_by_importance(self, importance, limit=10):
        self.called_with = (importance, limit)
        return []


class StubCoreAgent:
    def __init__(self):
        self.vector_store = StubVectorStore()
        self.trend_repo = StubTrendRepo()
        self.article_repo = StubArticleRepo()
        self.generate_called_with = None

    def check_for_recent_report(self, topic):
        return {"id": 1, "topic": topic, "report_content": "cached"}

    async def generate_report_for_topic(self, topic):
        self.generate_called_with = topic

    def get_latest_report(self):
        return {"id": 2, "topic": "AI 医疗", "report_content": "最新报告", "created_at": "2024-01-02"}

    def get_report_by_id(self, report_id):
        return {"id": report_id, "topic": "任意", "report_content": "内容", "created_at": "2024-01-01"}

    def get_report_by_topic(self, topic):
        return {"id": 3, "topic": topic, "report_content": "topic 报告", "created_at": "2024-01-01"}

    def get_high_importance_news(self, n=10):
        return [
            {
                "title": "高优先级",
                "summary": "摘要",
                "link": "https://example.com",
                "published_time": "2024-01-01",
                "importance": "高",
            }
        ]


def _override_core():
    return StubCoreAgent()


client = TestClient(app)
app.dependency_overrides[get_core_agent] = _override_core


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_generate_report_returns_existing(monkeypatch):
    recorded = {}

    async def fake_create_task(coro):
        recorded["called"] = True
        return None

    monkeypatch.setattr(asyncio, "create_task", fake_create_task)
    response = client.post("/api/v1/reports", json={"topic": "AI 医疗"})
    assert response.status_code == 200
    data = response.json()
    assert data["existing_report_id"] == 1
    assert "直接返回" in data["message"]
    assert "called" not in recorded  # 未触发后台任务


def test_get_latest_report():
    response = client.get("/api/v1/reports/latest")
    assert response.status_code == 200
    assert response.json()["topic"] == "AI 医疗"


def test_get_briefings_requires_vector_store():
    overrides = StubCoreAgent()
    overrides.vector_store = None

    def _core_override():
        return overrides

    app.dependency_overrides[get_core_agent] = _core_override
    response = client.get("/api/v1/briefings")
    assert response.status_code == 503

    # 还原标题覆盖
    app.dependency_overrides[get_core_agent] = _override_core


def test_get_high_importance_news():
    response = client.get("/api/v1/high_importance_news?n=5")
    assert response.status_code == 200
    payload = response.json()
    assert payload[0]["importance"] == "高"
