import json

from uncocoon.llm.workflows.trend_agent import TrendAgent


class FakeMessage:
    def __init__(self, content):
        self.content = content


class FakeLLMClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = 0

    def chat_completion(self, *_, **__):
        if self.calls >= len(self.responses):
            raise RuntimeError("No more fake responses")
        resp = self.responses[self.calls]
        self.calls += 1
        if isinstance(resp, Exception):
            raise resp
        return resp


def test_trend_agent_success():
    stage1 = {"proposed_name": "新趋势"}
    stage2 = {"insight_summary": "some insight"}
    client = FakeLLMClient([FakeMessage(json.dumps(stage1)), FakeMessage(json.dumps(stage2))])
    agent = TrendAgent(llm_client=client)
    result = agent.get_trend_analysis_for_cluster(["A", "B"])
    assert result["proposed_name"] == "新趋势"
    assert result["insight_summary"] == "some insight"


def test_trend_agent_coherence_false():
    coh = {"is_coherent": False, "reason": "bad"}
    client = FakeLLMClient([FakeMessage(json.dumps(coh))])
    agent = TrendAgent(llm_client=client)
    ok, reason = agent.is_cluster_coherent(["A"])
    assert ok is False
    assert "bad" in reason
