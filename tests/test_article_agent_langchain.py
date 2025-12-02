import json

import pytest
from langchain_core.runnables import Runnable

from uncocoon.llm.workflows.article_agent import ArticleAgent

pytest.importorskip("langchain_core")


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
        # 提供 chat 属性用于 LCEL 链
        self.chat = FakeLCModel(self)

    def chat_completion(self, *_, **__):
        if self.calls >= len(self.responses):
            raise RuntimeError("No more fake responses")
        resp = self.responses[self.calls]
        self.calls += 1
        if isinstance(resp, Exception):
            raise resp
        return resp


class FakeLCModel(Runnable):
    def __init__(self, client, bind_kwargs=None):
        super().__init__()
        self.client = client
        self.bind_kwargs = bind_kwargs or {}

    def bind(self, **kwargs):
        merged = dict(self.bind_kwargs)
        merged.update(kwargs)
        return FakeLCModel(self.client, merged)

    def invoke(self, _input, config=None, **_kwargs):
        return self.client.chat_completion()


class FakeFetcher:
    def __init__(self, content="FULL_CONTENT"):
        self.content = content
        self.calls = 0

    def fetch_article_content(self, _link, summary=None):
        self.calls += 1
        return self.content


def make_agent(stage1_result, stage2_result=None):
    responses = [FakeMessage(json.dumps(stage1_result), prompt_tokens=10, completion_tokens=2)]
    if isinstance(stage2_result, Exception):
        responses.append(stage2_result)
    elif stage2_result is not None:
        responses.append(FakeMessage(json.dumps(stage2_result), prompt_tokens=20, completion_tokens=5))
    llm = FakeLLMClient(responses)
    fetcher = FakeFetcher()
    return ArticleAgent(llm_client=llm, content_fetcher=fetcher), fetcher


def test_article_agent_ignore():
    stage1 = {"importance": "不重要"}
    agent, fetcher = make_agent(stage1)
    result, usage, full_content, importance = agent.process_article(
        {"title": "t", "summary": "s" * 200, "link": "http://x"}
    )
    assert result is None
    assert importance == "ignore"
    assert usage["prompt_tokens"] == 10
    assert fetcher.calls == 0


def test_article_agent_low_short_circuit():
    stage1 = {"importance": "低", "summary": "stage1"}
    agent, fetcher = make_agent(stage1)
    result, usage, full_content, importance = agent.process_article(
        {"title": "t", "summary": "short", "link": "http://x"}
    )
    assert result["importance"] == "低"
    assert importance == "low"
    assert full_content == "FULL_CONTENT"
    assert usage["completion_tokens"] == 2
    assert fetcher.calls == 1


def test_article_agent_stage2_fallback_on_error():
    stage1 = {"importance": "高", "summary": "stage1"}
    agent, fetcher = make_agent(stage1, stage2_result=Exception("boom"))
    result, usage, full_content, importance = agent.process_article(
        {"title": "t", "summary": "short", "link": "http://x"}
    )
    assert result == stage1
    assert importance == "高"
    assert fetcher.calls == 1
