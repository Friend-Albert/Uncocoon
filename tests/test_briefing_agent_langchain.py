import json

from uncocoon.llm.workflows.briefing_agent import BriefingAgent


class FakeMessage:
    def __init__(self, content, prompt_tokens=0, completion_tokens=0):
        self.content = content
        self.response_metadata = {
            "token_usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
        }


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


def make_articles():
    return [
        {"title": "t1", "importance": "高", "summary": "s1"},
        {"title": "t2", "importance": "中", "summary": "s2"},
    ]


def test_briefing_agent_success(monkeypatch):
    stage1 = {"thematic_insights": [{"topic": "A"}]}
    stage2 = {"draft": "d"}
    stage3 = {"final": "f"}
    responses = [
        FakeMessage(json.dumps(stage1), prompt_tokens=10, completion_tokens=1),
        FakeMessage(json.dumps(stage2), prompt_tokens=20, completion_tokens=2),
        FakeMessage(json.dumps(stage3), prompt_tokens=30, completion_tokens=3),
    ]
    agent = BriefingAgent(llm_client=FakeLLMClient(responses))
    report, usage = agent.generate_analysis(make_articles())
    assert report == stage3
    assert usage["prompt_tokens"] == 60
    assert usage["completion_tokens"] == 6


def test_briefing_agent_stage3_fallback(monkeypatch):
    stage1 = {"thematic_insights": [{"topic": "A"}]}
    stage2 = {"draft": "d"}
    responses = [
        FakeMessage(json.dumps(stage1)),
        FakeMessage(json.dumps(stage2)),
        Exception("boom"),
    ]
    agent = BriefingAgent(llm_client=FakeLLMClient(responses))
    report, usage = agent.generate_analysis(make_articles())
    assert report == stage2
