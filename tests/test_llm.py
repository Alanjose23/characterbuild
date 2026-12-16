"""AnthropicProvider against the real SDK with a mock HTTP transport: no network, no credentials."""
import json

import anthropic
import httpx2
import pytest

from core.llm import AnthropicProvider, BudgetExceeded, BudgetGuard, LLMError
from forge.pipeline import CastOut

GOOD = json.dumps({"characters": []})
CUT = '{"characters": [{"id": "a", "name": "SECRET WRITER TEXT'


def provider(stop_reason, text, budget=None, seen=None):
    def handler(req):
        if seen is not None:
            seen.append(req)
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
            "content": [{"type": "text", "text": text}], "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 500}})
    client = anthropic.Anthropic(api_key="test", max_retries=0,
                                 http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return AnthropicProvider(client=client, budget=budget)


def call(p):
    return p.complete(model="claude-sonnet-5-5", system="sys", prompt="hello", schema=CastOut)


def test_good_answer_is_parsed_charged_and_sent_correctly():
    seen, budget = [], BudgetGuard(daily_usd=5)
    out, usage = call(provider("end_turn", GOOD, budget, seen))
    assert out.characters == [] and usage.input_tokens == 1000 and budget._spent == pytest.approx(0.007)
    body = json.loads(seen[0].content)
    assert body["fallbacks"] == "default" and body["output_config"]["format"]["type"] == "json_schema"
    assert "server-side-fallback-2026-07-01" in seen[0].headers["anthropic-beta"]


@pytest.mark.parametrize("stop_reason,text,msg", [
    ("max_tokens", CUT, "cut off"),
    ("end_turn", CUT, "cut off"),  # invalid JSON even though the model "finished"
    ("refusal", "", "declined"),
])
def test_bad_answers_are_clear_errors_that_leak_nothing_and_are_charged(stop_reason, text, msg):
    budget = BudgetGuard(daily_usd=5)
    with pytest.raises(LLMError, match=msg) as e:
        call(provider(stop_reason, text, budget))
    assert e.value.__cause__ is None and "SECRET" not in str(e.value)
    assert budget._spent > 0  # a failed call still costs money


def test_budget_reserves_worst_case_before_calling():
    seen = []
    with pytest.raises(BudgetExceeded):  # 16000 output tokens on Sonnet can cost $0.16 > $0.10 cap
        call(provider("end_turn", GOOD, BudgetGuard(daily_usd=0.10), seen))
    assert seen == []


def test_missing_credentials_is_a_clear_error(monkeypatch):
    from types import SimpleNamespace

    def parse(**kw):  # what the SDK raises when no credentials are configured
        raise TypeError("Could not resolve authentication method. Expected one of api_key, auth_token, ...")

    stub = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(with_raw_response=SimpleNamespace(parse=parse))))
    with pytest.raises(LLMError, match="credentials"):
        call(AnthropicProvider(client=stub))



def test_ollama_schema_requires_nonempty_strings():
    from core.analyzer import Analysis
    from core.llm import _nonempty_strings
    schema = _nonempty_strings(Analysis.model_json_schema())
    enc = schema["$defs"]["DetectedEncounter"]["properties"]
    assert enc["evidence"]["minLength"] == 1 and enc["figure_name"]["minLength"] == 1
    assert "minLength" not in enc["beat_n"]  # only strings
