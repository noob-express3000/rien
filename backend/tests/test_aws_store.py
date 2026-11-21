"""DynamoS3Store against moto (in-process AWS emulation), plus the full engine on top of it."""

from __future__ import annotations

import os

import boto3
import pytest
from app.aws_store import DynamoS3Store
from app.events import ConflictError
from app.main import create_app
from app.models import EventType, SessionStatus
from app.providers import FakeProvider
from app.store import hash_code
from conftest import PEPPER, Session, make_settings
from fastapi.testclient import TestClient
from moto import mock_aws

REGION = "us-east-1"


@pytest.fixture
def aws_env(monkeypatch):
    for k, v in {"AWS_ACCESS_KEY_ID": "x", "AWS_SECRET_ACCESS_KEY": "x", "AWS_DEFAULT_REGION": REGION}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("AWS_CONTAINER_CREDENTIALS_FULL_URI", raising=False)
    monkeypatch.delenv("AWS_CONTAINER_AUTHORIZATION_TOKEN", raising=False)
    with mock_aws():
        yield


@pytest.fixture
def aws_store(aws_env):
    s = make_settings(storage="aws", report_bucket="rien-reports", aws_region=REGION)
    ddb = boto3.client("dynamodb", region_name=REGION)
    ddb.create_table(TableName=s.session_table, BillingMode="PAY_PER_REQUEST",
                     AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                           {"AttributeName": "sk", "AttributeType": "S"}],
                     KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"},
                                {"AttributeName": "sk", "KeyType": "RANGE"}])
    ddb.create_table(TableName=s.event_table, BillingMode="PAY_PER_REQUEST",
                     AttributeDefinitions=[{"AttributeName": "session_id", "AttributeType": "S"},
                                           {"AttributeName": "ordinal", "AttributeType": "N"}],
                     KeySchema=[{"AttributeName": "session_id", "KeyType": "HASH"},
                                {"AttributeName": "ordinal", "KeyType": "RANGE"}])
    boto3.client("s3", region_name=REGION).create_bucket(Bucket="rien-reports")
    store = DynamoS3Store(s)
    for i in (1, 2, 3):
        store.add_invite(hash_code(f"CODE-{i}", PEPPER))
    return s, store


def test_invites_are_atomic_and_one_time(aws_store):
    _, store = aws_store
    h = hash_code("CODE-1", PEPPER)
    assert store.consume_invite(h, "sess-a") is True
    assert store.consume_invite(h, "sess-b") is False
    assert store.consume_invite(hash_code("unknown", PEPPER), "sess-c") is False
    store.add_invite(h)  # re-adding must not resurrect a consumed invite
    assert store.consume_invite(h, "sess-d") is False


def test_event_put_is_conditional_append_only(aws_store):
    _, store = aws_store
    from app.events import EventLog

    log = EventLog(store)
    e1 = log.append("s1", EventType.CONSENT, {"a": 1})
    e2 = log.append("s1", EventType.INPUT, {"b": 2})
    assert (e1.ordinal, e2.ordinal) == (1, 2) and e2.previous_hash == e1.event_hash
    with pytest.raises(ConflictError):
        store.put_event(e1)
    assert [e.ordinal for e in store.list_events("s1")] == [1, 2]
    assert store.last_event("s1").event_hash == e2.event_hash


def test_full_session_on_aws_store_with_report_presign_and_deletion(aws_store):
    s, store = aws_store
    app = create_app(s, store, FakeProvider())
    client = TestClient(app)
    sess = Session(client)
    assert sess.consent().status_code == 200
    for i in range(6):
        assert sess.say(f"Maybe, I guess it depends {i}").status_code == 200
    assert sess.exit().json()["status"] == "EXITED"
    eng = app.state.engine
    assert eng.verify(sess.id) == []
    assert store.get_anchor(sess.id) is not None

    url = sess.get("/report").json()["url"]
    assert "rien-reports" in url and "X-Amz-Signature" in url and "X-Amz-Expires=300" in url
    assert "<h1>Case file</h1>" in store.get_report(sess.id)
    assert store.get_session(sess.id).status == SessionStatus.EXITED  # EXITED is terminal

    # the raw invite code never reaches DynamoDB
    ddb = boto3.client("dynamodb", region_name=REGION)
    dump = str(ddb.scan(TableName=s.session_table)) + str(ddb.scan(TableName=s.event_table))
    assert "CODE-1" not in dump

    assert sess.c.delete(f"/v1/sessions/{sess.id}", headers=sess.headers).status_code == 200
    assert store.list_turns(sess.id) == [] and store.list_events(sess.id) == []
    assert store.get_report(sess.id) is None and store.get_anchor(sess.id) is None
    assert store.get_session(sess.id).status == SessionStatus.DELETED
    assert os.environ.get("AWS_DEFAULT_REGION") == REGION


def test_dynamodb_ttl_is_exactly_the_retention_deadline(aws_store):
    s, store = aws_store
    from datetime import datetime

    app = create_app(s, store, FakeProvider())
    sess = Session(TestClient(app))
    sess.consent()
    sess.say("Maybe, I guess")
    deadline = int(datetime.fromisoformat(store.get_session(sess.id).data_retention_until).timestamp())
    ddb = boto3.client("dynamodb", region_name=REGION)
    items = ddb.query(TableName=s.session_table, KeyConditionExpression="pk = :p",
                      ExpressionAttributeValues={":p": {"S": sess.id}})["Items"]
    events = ddb.query(TableName=s.event_table, KeyConditionExpression="session_id = :p",
                       ExpressionAttributeValues={":p": {"S": sess.id}})["Items"]
    ttls = {int(i["ttl"]["N"]) for i in items + events}
    assert ttls == {deadline}  # no grace period beyond what the consent text promises


def test_tamper_in_dynamodb_is_detected(aws_store):
    s, store = aws_store
    app = create_app(s, store, FakeProvider())
    client = TestClient(app)
    sess = Session(client)
    sess.consent()
    sess.say("Maybe, I guess")
    sess.exit()
    ddb = boto3.client("dynamodb", region_name=REGION)
    item = ddb.get_item(TableName=s.event_table, Key={"session_id": {"S": sess.id}, "ordinal": {"N": "2"}})["Item"]
    item["data"] = {"S": item["data"]["S"].replace('"INPUT"', '"OUTPUT"').replace("char_count", "char_cnt")}
    ddb.put_item(TableName=s.event_table, Item=item)
    assert app.state.engine.verify(sess.id)
    assert sess.get("/reveal").status_code == 500


def test_multi_use_invites_count_down_atomically_and_old_single_use_items_still_work(aws_store):
    s, store = aws_store
    h = hash_code("MULTI", PEPPER)
    store.add_invite(h, uses=2)
    assert [store.consume_invite(h, f"s{i}") for i in range(3)] == [True, True, False]
    legacy = hash_code("LEGACY", PEPPER)  # an invite created before the counter existed
    import boto3

    boto3.resource("dynamodb", region_name=REGION).Table(s.session_table).put_item(
        Item={"pk": f"INVITE#{legacy}", "sk": "INVITE", "consumed_by": None})
    assert store.consume_invite(legacy, "x") is True and store.consume_invite(legacy, "y") is False


def test_tester_and_master_codes_count_daily_and_can_be_switched_off(aws_store):
    _, store = aws_store
    p, m = hash_code("RIEN-PASS-AAAA", PEPPER), hash_code("RIEN-MAST-AAAA", PEPPER)
    store.add_pass(p, "pass")
    store.add_pass(m, "master")
    store.add_pass(p, "master")  # re-adding never changes an existing code
    assert store.invite_kind(p) == "pass" and store.invite_kind(m) == "master" and store.invite_kind("nope") is None
    assert [store.count_use(p, "analyse", "2026-11-21", 2) for _ in range(3)] == [True, True, False]
    assert store.count_use(p, "analyse", "2026-11-22", 2) is True  # a new day
    assert store.count_use(p, "chat", "2026-11-21", 2) is True  # each feature has its own count
    assert store.revoke_invite(p) is True and store.invite_kind(p) is None
    assert store.revoke_invite("unknown") is False
    once = hash_code("CODE-ONE", PEPPER)
    store.add_invite(once)
    assert store.invite_kind(once) == "once"
    store.consume_invite(once, "s")
    assert store.invite_kind(once) == "spent"


def test_daily_spend_adds_up_per_day_in_whole_micro_dollars(aws_store):
    _, store = aws_store
    assert store.get_spend("2026-11-21") == 0
    store.add_spend("2026-11-21", 1500)
    store.add_spend("2026-11-21", 2500)
    store.add_spend("2026-11-22", 7)
    assert store.get_spend("2026-11-21") == 4000 and store.get_spend("2026-11-22") == 7
