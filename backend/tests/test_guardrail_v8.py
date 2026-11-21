"""Guardrail v8 (owner, 2026-11-20): "67 mustang" was blocked as a street address. Addresses in the person's own message are now
detected but never block it; e-mail addresses and phone numbers are masked; replies still block all PII."""

import json
from pathlib import Path

from app.bedrock_client import _blocks
from app.models import EventType

GUARDRAIL = Path(__file__).resolve().parents[2] / "infra" / "guardrail" / "rien-guardrail.json"


def _pii(*items):
    return [{"sensitiveInformationPolicy": {"piiEntities": [{"type": t, "action": a, "detected": True} for t, a in items],
                                            "regexes": []}, "invocationMetrics": {}}]


def test_masking_alone_is_not_a_block():
    assert not _blocks(_pii(("EMAIL", "ANONYMIZED")))
    assert not _blocks(_pii(("ADDRESS", "NONE")))


def test_a_blocked_entity_or_a_filter_blocks():
    assert _blocks(_pii(("EMAIL", "ANONYMIZED"), ("PASSWORD", "BLOCKED")))
    assert _blocks([{"contentPolicy": {"filters": [{"type": "HATE", "action": "BLOCKED", "detected": True}]}}])
    assert _blocks([{"topicPolicy": {"topics": [{"name": "MedicalAdvice", "action": "BLOCKED", "detected": True}]}}])


def test_unknown_policy_shapes_fail_closed():
    assert _blocks([{"somethingNew": "?"}])


def test_config_masks_input_and_blocks_output():
    cfg = {e["type"]: e for e in json.loads(GUARDRAIL.read_text())["sensitiveInformationPolicyConfig"]["piiEntitiesConfig"]}
    assert cfg["ADDRESS"]["inputAction"] == "NONE"
    assert cfg["EMAIL"]["inputAction"] == cfg["PHONE"]["inputAction"] == "ANONYMIZE"
    for t in ("PASSWORD", "CREDIT_DEBIT_CARD_NUMBER", "US_SOCIAL_SECURITY_NUMBER"):
        assert cfg[t]["inputAction"] == "BLOCK"
    assert all(e["outputAction"] == "BLOCK" for e in cfg.values())


def test_engine_stores_and_sends_only_the_masked_text(new_session, engine):
    s = new_session()
    assert s.say("write to me at bob@example.com about it").status_code == 200
    sid = s.id
    turns = engine.store.list_turns(sid)
    assert turns[0].text == "write to me at {EMAIL} about it"
    inp = [e for e in engine.store.list_events(sid) if e.event_type == EventType.INPUT][0]
    assert inp.payload["flags"]["pii_masked"] is True and inp.payload["flags"]["guardrail_blocked"] is False
