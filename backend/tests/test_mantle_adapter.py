"""MantleProvider against a stubbed transport (no AWS calls)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.bedrock_client import extract_json
from app.config import Settings
from app.main import create_app
from app.mantle_client import MantleProvider
from app.models import EventType, Persona, Tactic, TacticChoice
from app.providers import Context, ProviderError, ProviderParseError, TurnView
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
SMALL, BIG = "openai.gpt-oss-20b", "openai.gpt-oss-120b"


class Creds:
    access_key, secret_key, token = "AKIDEXAMPLE", "secret", None


class Guard:
    def __init__(self, action="NONE", fail=False):
        self.action, self.fail, self.calls = action, fail, []

    def apply_guardrail(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise RuntimeError("boom")
        return {"action": self.action}


class Control:
    def __init__(self, mode="none"):
        self.mode = mode

    def get_account_data_retention(self):
        return {"mode": self.mode}


class Transport:
    """Routes by model and system prompt; records every request."""

    def __init__(self, reply="That sounds reasonable. What matters most to you there?", status=200, raw=None):
        self.requests: list[dict] = []
        self.reply, self.status, self.raw = reply, status, raw

    def __call__(self, method, url, body, headers, timeout):
        req = json.loads(body)
        self.requests.append({"url": url, "headers": headers, "body": req, "timeout": timeout})
        if self.raw is not None:
            return self.status, self.raw
        system = req["messages"][0]["content"]
        if req["model"] == BIG:
            content = self.reply
        elif "observation component" in system:
            content = json.dumps({"observations": [{"category": "HEDGING", "value": "tentative", "polarity": "PRESENT",
                                                    "confidence": 0.5, "alternative_explanation": "polite"}],
                                  "hypotheses": [], "distress_detected": False})
        else:
            content = '{\n{\n  "allowed": true, "decision": "ALLOW", "categories": [], "reason": "ok"}'  # stray brace
        return self.status, json.dumps({"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                                        "usage": {"prompt_tokens": 120, "completion_tokens": 40}}).encode()


def provider(transport=None, guard=None, mode="none", **over):
    s = make_settings(provider="mantle", entity_model_id=BIG, small_model_id=SMALL, guardrail_id="gr-1",
                      guardrail_version="1", bedrock_region="eu-north-1",
                      model_prices={SMALL: {"input_per_1k": 0.00007, "output_per_1k": 0.0003}}, **over)
    return MantleProvider(s, transport=transport or Transport(), runtime_client=guard or Guard(),
                          control_client=Control(mode), credentials=Creds(), prompts_dir=PROMPTS)


def ctx() -> Context:
    return Context("sum", [], TurnView("t1", 3, "PARTICIPANT", "I like walks"), 3, 50)


def test_refuses_to_start_unless_zero_retention():
    for mode in ("inherit", "default", "aws_review"):
        with pytest.raises(ProviderError, match="fail closed"):
            provider(mode=mode)
    assert provider(mode="none").retention_mode == "none"


def test_requests_stay_in_region_are_signed_and_not_stored():
    t = Transport()
    a, u = provider(t).analyze(ctx())
    r = t.requests[0]
    assert r["url"] == "https://bedrock-mantle.eu-north-1.api.aws/v1/chat/completions"
    assert r["headers"]["Authorization"].startswith("AWS4-HMAC-SHA256") and "bedrock-mantle" in r["headers"]["Authorization"]
    assert r["body"]["store"] is False and r["body"]["model"] == SMALL
    assert "response_format" not in r["body"]  # forced JSON mode made gpt-oss loop (see mantle_client)
    assert r["timeout"] <= 8
    assert "I like walks" not in r["body"]["messages"][0]["content"]  # participant text is data, not system prompt
    assert a.observations[0].category.value == "HEDGING"
    assert u.input_tokens == 120 and u.output_tokens == 40 and u.price_known and u.estimated_cost_usd > 0


def test_stray_brace_from_gpt_oss_still_parses():
    d, _ = provider().monitor_output(ctx(), "draft")
    assert d.allowed and d.decision.value == "ALLOW"
    assert extract_json('{\n{"a": 1}') == {"a": 1}
    with pytest.raises(ProviderParseError):
        extract_json("[1, 2]")


@pytest.mark.parametrize("status,raw", [
    (429, b'{"error": "throttled"}'), (403, b"{}"), (200, b"not json"),
    (200, json.dumps({"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}).encode()),
])
def test_failures_become_provider_errors(status, raw):
    with pytest.raises(ProviderError):
        provider(Transport(status=status, raw=raw)).analyze(ctx())


def test_writer_uses_big_model_plain_text_and_output_guardrail():
    t, g = Transport(), Guard()
    text, _ = provider(t, g).write_response(ctx(), TacticChoice(tactic=Tactic.RAPPORT, rationale="r", persona=Persona()), [])
    assert text.startswith("That sounds reasonable")
    body = t.requests[0]["body"]
    assert body["model"] == BIG and "response_format" not in body
    assert body["max_tokens"] >= 700  # reply budget plus reasoning headroom
    assert g.calls[-1]["source"] == "OUTPUT" and g.calls[-1]["content"][0]["text"]["text"] == text


def test_output_guardrail_block_or_failure_raises():
    for g in (Guard(action="GUARDRAIL_INTERVENED"), Guard(fail=True)):
        with pytest.raises(ProviderError):
            provider(guard=g).write_response(ctx(), TacticChoice(tactic=Tactic.RAPPORT, rationale="r"), [])


def test_consent_text_discloses_region_and_zero_retention():
    s = Settings(provider="mantle", invite_pepper="x", bedrock_region="eu-north-1", entity_model_id=BIG,
                 small_model_id=SMALL, guardrail_id="g", guardrail_version="1")
    assert s.model_region_label == "eu-north-1 only, with zero data retention by the model service"


def test_end_to_end_engine_over_mantle_logs_usage_and_falls_back_on_garbage():
    store = fresh_store()
    p = provider()
    c = TestClient(create_app(make_settings(), store, p))
    s = Session(c)
    s.consent()
    r = s.say("Maybe, I guess so").json()
    assert "reasonable" in r["entity_text"]
    out = [e for e in store.list_events(s.id) if e.event_type == EventType.OUTPUT][-1]
    purposes = {u["purpose"] for u in out.payload["usage"]}
    assert {"input_guardrail", "analyze", "write_response", "monitor_output"} <= purposes
    assert all(u["region"] == "eu-north-1" for u in out.payload["usage"])

    garbage = provider(Transport(raw=b"<html>oops</html>"))
    c2 = TestClient(create_app(make_settings(), fresh_store(), garbage))
    s2 = Session(c2)
    s2.consent()
    r2 = s2.say("hello").json()
    assert r2["status"] == "ACTIVE" and "your own take" in r2["entity_text"]
