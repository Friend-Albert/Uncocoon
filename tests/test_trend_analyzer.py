"""TrendAnalyzer 功能测试"""

import numpy as np
import pytest

from uncocoon.services.trend_analyzer import TrendAnalyzer


class DummyLLMProcessor:
    def get_embeddings(self, texts):
        return [np.array([1.0, 0.0]) for _ in texts]


class DummyRepo:
    def __init__(self):
        self.saved = []

    def save_trend(self, name, score):
        self.saved.append((name, score))


class DummyDB:
    def increment_trend_score(self, name, score):
        pass


@pytest.fixture()
def analyzer():
    repo = DummyRepo()
    trend_analyzer = object.__new__(TrendAnalyzer)
    trend_analyzer.db = DummyDB()
    trend_analyzer.trend_repo = repo
    trend_analyzer.industry_vectors = {"AI": np.array([1.0, 0.0]), "其他": np.array([0.0, 1.0])}
    trend_analyzer.llm_processor = DummyLLMProcessor()
    trend_analyzer.entity_buffer = []
    trend_analyzer.unmatched_buffer = {}
    return trend_analyzer, repo


def test_add_entity_matches_industry(analyzer):
    trend_analyzer, repo = analyzer
    trend_analyzer.add_entity("人工智能")
    trend_analyzer._process_batch()
    assert repo.saved


def test_unmatched_entities_flush(monkeypatch, analyzer, tmp_path):
    trend_analyzer, repo = analyzer
    trend_analyzer.unmatched_buffer = {"未知": np.array([0.0, 1.0])}
    monkeypatch.setattr(
        "uncocoon.services.trend_analyzer.UNMATCHED_ENTITIES_PATH",
        str(tmp_path / "unmatched.pkl"),
    )
    trend_analyzer._flush_unmatched_buffer()
    assert not trend_analyzer.unmatched_buffer
