"""DynamoDB + S3 implementation of the Store interface.

Layout
  sessions table  PK `pk` (S), SK `sk` (S)
      pk=<session_id> sk=SESSION | STATE | TURN#<ordinal:06d>
      pk=INVITE#<hmac> sk=INVITE              (invite codes: kind master|pass, revoked; or older one-time codes: uses_left)
      pk=INVITE#<hmac> sk=USE#<day>#<what>    (a tester code's daily count; ttl 3 days)
      pk=SPEND sk=<day>                       (estimated model spend that day, micro-dollars; ttl 40 days)
  events table    PK `session_id` (S), SK `ordinal` (N)    -- conditional put => append-only
  report bucket   reports/<session_id>.html   (private; presigned URL, short expiry)
                  anchors/<session_id>.json   (separate object holding the chain head hash)

All items carry a `ttl` (epoch seconds) so DynamoDB removes them after the retention window.
Records are stored as JSON strings in `data` to avoid float/Decimal pitfalls.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from botocore.config import Config
from botocore.exceptions import ClientError

from . import clock
from .config import Settings
from .events import ConflictError
from .models import Anchor, Event, Session, SessionState, Turn

TOMBSTONE_DAYS = 30


def _epoch(iso: str) -> int:
    """TTL exactly at the end of the retention window (no grace period).

    DynamoDB TTL deletion is a backstop only (it can lag by days); the scheduled purge in
    main.handler is what keeps the "up to N hours" promise.
    """
    return int(datetime.fromisoformat(iso).timestamp())


class DynamoS3Store:
    def __init__(self, settings: Settings, dynamodb: Any | None = None, s3: Any | None = None):
        import boto3

        self.s = settings
        ddb = dynamodb or boto3.resource("dynamodb", region_name=settings.aws_region)
        self.sessions = ddb.Table(settings.session_table)
        self.events = ddb.Table(settings.event_table)
        # SigV4 is mandatory in newer regions (e.g. af-south-1); SigV2 presigned URLs would fail there.
        self.s3 = s3 or boto3.client(
            "s3",
            region_name=settings.aws_region,
            endpoint_url=f"https://s3.{settings.aws_region}.amazonaws.com",
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )
        self.bucket = settings.report_bucket

    # ---------------------------------------------------------------- invites

    def add_invite(self, code_hash: str, uses: int = 1) -> None:
        try:
            self.sessions.put_item(
                Item={"pk": f"INVITE#{code_hash}", "sk": "INVITE", "consumed_by": None, "uses_left": max(1, uses)},
                ConditionExpression="attribute_not_exists(pk)",
            )
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

    def consume_invite(self, code_hash: str, session_id: str) -> bool:
        """Atomic: succeeds only if the invite exists and has a use left (older single-use items have no counter)."""
        try:
            self.sessions.update_item(
                Key={"pk": f"INVITE#{code_hash}", "sk": "INVITE"},
                UpdateExpression="SET uses_left = if_not_exists(uses_left, :one) - :one, consumed_by = :s",
                ConditionExpression="attribute_exists(pk) AND ((attribute_not_exists(uses_left) AND consumed_by = :none)"
                                    " OR uses_left > :zero)",
                ExpressionAttributeValues={":s": session_id, ":none": None, ":one": 1, ":zero": 0},
            )
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def add_pass(self, code_hash: str, kind: str) -> None:
        try:
            self.sessions.put_item(Item={"pk": f"INVITE#{code_hash}", "sk": "INVITE", "kind": kind, "revoked": False},
                                   ConditionExpression="attribute_not_exists(pk)")
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

    def invite_kind(self, code_hash: str) -> str | None:
        r = self.sessions.get_item(Key={"pk": f"INVITE#{code_hash}", "sk": "INVITE"}, ConsistentRead=True)
        item = r.get("Item")
        if not item or item.get("revoked"):
            return None
        if item.get("kind") in ("master", "pass"):
            return str(item["kind"])
        left = item.get("uses_left")
        alive = (left is None and item.get("consumed_by") is None) or (left is not None and int(left) > 0)
        return "once" if alive else "spent"

    def count_use(self, code_hash: str, what: str, day: str, limit: int, amount: int = 1) -> bool:
        """Atomic: adds `amount` to today's count for this code, unless that would pass the limit."""
        ttl = int((clock.now() + timedelta(days=3)).timestamp())
        try:
            self.sessions.update_item(
                Key={"pk": f"INVITE#{code_hash}", "sk": f"USE#{day}#{what}"},
                UpdateExpression="ADD n :amt SET #ttl = :ttl",
                ConditionExpression="(attribute_not_exists(n) AND :amt <= :limit) OR n <= :room",
                ExpressionAttributeNames={"#ttl": "ttl"},
                ExpressionAttributeValues={":amt": amount, ":limit": limit, ":room": limit - amount, ":ttl": ttl},
            )
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def add_spend(self, day: str, micros: int) -> None:
        ttl = int((clock.now() + timedelta(days=40)).timestamp())
        self.sessions.update_item(Key={"pk": "SPEND", "sk": day}, UpdateExpression="ADD micros :n SET #ttl = :ttl",
                                  ExpressionAttributeNames={"#ttl": "ttl"}, ExpressionAttributeValues={":n": micros, ":ttl": ttl})

    def get_spend(self, day: str) -> int:
        r = self.sessions.get_item(Key={"pk": "SPEND", "sk": day}, ConsistentRead=True)
        return int(r.get("Item", {}).get("micros", 0))

    def revoke_invite(self, code_hash: str) -> bool:
        try:
            self.sessions.update_item(Key={"pk": f"INVITE#{code_hash}", "sk": "INVITE"}, UpdateExpression="SET revoked = :t",
                                      ConditionExpression="attribute_exists(pk)", ExpressionAttributeValues={":t": True})
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    # ---------------------------------------------------------------- sessions / state

    def _put(self, table: Any, item: dict[str, Any]) -> None:
        table.put_item(Item=item)

    def put_session(self, session: Session) -> None:
        if session.status.value == "DELETED":
            ttl = int((clock.now() + timedelta(days=TOMBSTONE_DAYS)).timestamp())
        else:
            ttl = _epoch(session.data_retention_until)
        self._put(self.sessions, {"pk": session.session_id, "sk": "SESSION",
                                  "data": session.model_dump_json(), "ttl": ttl})

    def get_session(self, session_id: str) -> Session | None:
        r = self.sessions.get_item(Key={"pk": session_id, "sk": "SESSION"}, ConsistentRead=True)
        return Session.model_validate_json(r["Item"]["data"]) if "Item" in r else None

    def _ttl_for(self, session_id: str) -> int:
        s = self.get_session(session_id)
        return _epoch(s.data_retention_until) if s else int(
            (clock.now() + timedelta(hours=self.s.retention_hours)).timestamp())

    def get_state(self, session_id: str) -> SessionState | None:
        r = self.sessions.get_item(Key={"pk": session_id, "sk": "STATE"}, ConsistentRead=True)
        return SessionState.model_validate_json(r["Item"]["data"]) if "Item" in r else None

    def put_state(self, state: SessionState) -> None:
        self._put(self.sessions, {"pk": state.session_id, "sk": "STATE", "data": state.model_dump_json(),
                                  "ttl": self._ttl_for(state.session_id)})

    # ---------------------------------------------------------------- learning across chats (anonymous counts; no ttl, no session)

    def get_learning(self) -> dict:
        r = self.sessions.get_item(Key={"pk": "LEARNING", "sk": "COUNTS"}, ConsistentRead=True)
        return json.loads(r["Item"]["data"]) if "Item" in r else {}

    def put_learning(self, counts: dict) -> None:
        self.sessions.put_item(Item={"pk": "LEARNING", "sk": "COUNTS", "data": json.dumps(counts)})

    # ---------------------------------------------------------------- the daily quiz batch (one shared set of generated
    # rounds; refreshed per UTC day; no ttl -- a stale day is just overwritten the next time someone asks)

    def get_quiz_batch(self) -> dict | None:
        r = self.sessions.get_item(Key={"pk": "QUIZ_BATCH", "sk": "TODAY"}, ConsistentRead=True)
        return json.loads(r["Item"]["data"]) if "Item" in r else None

    def put_quiz_batch(self, day: str, rounds: list[dict]) -> None:
        self.sessions.put_item(Item={"pk": "QUIZ_BATCH", "sk": "TODAY", "data": json.dumps({"day": day, "rounds": rounds})})

    # ---------------------------------------------------------------- background turns (one job slot per session)

    def claim_turn(self, session_id: str, turn_id: str, stale_after_s: float, ttl_seconds: int | None = None) -> bool:
        """Atomic: take the slot unless a PENDING job started less than `stale_after_s` ago exists."""
        import time

        now = int(time.time())
        try:
            self.sessions.put_item(
                Item={"pk": session_id, "sk": "JOB", "status": "PENDING", "job_id": turn_id, "started": now, "data": "{}",
                      "ttl": now + ttl_seconds if ttl_seconds else self._ttl_for(session_id)},
                ConditionExpression="attribute_not_exists(pk) OR #s <> :pending OR started < :stale",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":pending": "PENDING", ":stale": now - int(stale_after_s)})
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def get_job(self, session_id: str) -> dict | None:
        r = self.sessions.get_item(Key={"pk": session_id, "sk": "JOB"}, ConsistentRead=True)
        if "Item" not in r:
            return None
        it = r["Item"]
        prog = it.get("progress")
        return {"id": it["job_id"], "status": it["status"], "started": int(it["started"]), "result": json.loads(it.get("data") or "null"),
                "progress": {"done": int(prog["done"]), "total": int(prog["total"])} if prog else None}

    def set_job_progress(self, session_id: str, job_id: str, done: int, total: int) -> None:
        try:
            self.sessions.update_item(
                Key={"pk": session_id, "sk": "JOB"}, UpdateExpression="SET progress = :p", ConditionExpression="job_id = :id",
                ExpressionAttributeValues={":p": {"done": done, "total": total}, ":id": job_id})
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

    def finish_job(self, session_id: str, turn_id: str, status: str, result: dict | None) -> None:
        try:
            self.sessions.update_item(
                Key={"pk": session_id, "sk": "JOB"}, UpdateExpression="SET #s = :s, #d = :d",
                ConditionExpression="job_id = :id", ExpressionAttributeNames={"#s": "status", "#d": "data"},
                ExpressionAttributeValues={":s": status, ":d": json.dumps(result), ":id": turn_id})
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

    # ---------------------------------------------------------------- turns

    def put_turn(self, turn: Turn) -> None:
        self._put(self.sessions, {"pk": turn.session_id, "sk": f"TURN#{turn.ordinal:06d}",
                                  "data": turn.model_dump_json(), "ttl": self._ttl_for(turn.session_id)})

    def _query(self, table: Any, **kw: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        while True:
            r = table.query(ConsistentRead=True, **kw)
            items += r["Items"]
            if "LastEvaluatedKey" not in r or kw.get("Limit"):
                return items
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def list_turns(self, session_id: str) -> list[Turn]:
        from boto3.dynamodb.conditions import Key

        items = self._query(self.sessions, KeyConditionExpression=Key("pk").eq(session_id)
                            & Key("sk").begins_with("TURN#"))
        return [Turn.model_validate_json(i["data"]) for i in items]

    # ---------------------------------------------------------------- events

    def put_event(self, event: Event) -> None:
        try:
            self.events.put_item(
                Item={"session_id": event.session_id, "ordinal": event.ordinal,
                      "data": event.model_dump_json(), "ttl": self._ttl_for(event.session_id)},
                ConditionExpression="attribute_not_exists(ordinal)",
            )
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError(f"event ordinal {event.ordinal} already exists") from e
            raise

    def last_event(self, session_id: str) -> Event | None:
        from boto3.dynamodb.conditions import Key

        items = self._query(self.events, KeyConditionExpression=Key("session_id").eq(session_id),
                            ScanIndexForward=False, Limit=1)
        return Event.model_validate_json(items[0]["data"]) if items else None

    def list_events(self, session_id: str) -> list[Event]:
        from boto3.dynamodb.conditions import Key

        items = self._query(self.events, KeyConditionExpression=Key("session_id").eq(session_id))
        return [Event.model_validate_json(i["data"]) for i in items]

    # ---------------------------------------------------------------- anchors / reports (S3)

    def put_anchor(self, anchor: Anchor) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=f"anchors/{anchor.session_id}.json",
                           Body=anchor.model_dump_json().encode(), ContentType="application/json")

    def get_anchor(self, session_id: str) -> Anchor | None:
        try:
            r = self.s3.get_object(Bucket=self.bucket, Key=f"anchors/{session_id}.json")
        except ClientError as e:
            if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise
        return Anchor.model_validate(json.loads(r["Body"].read()))

    def put_report(self, session_id: str, html: str) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=f"reports/{session_id}.html", Body=html.encode(),
                           ContentType="text/html; charset=utf-8", CacheControl="no-store")

    def get_report(self, session_id: str) -> str | None:
        try:
            r = self.s3.get_object(Bucket=self.bucket, Key=f"reports/{session_id}.html")
        except ClientError as e:
            if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise
        return r["Body"].read().decode()

    def report_url(self, session_id: str, ttl_seconds: int) -> str:
        return self.s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": f"reports/{session_id}.html",
                    "ResponseContentType": "text/html; charset=utf-8", "ResponseCacheControl": "no-store"},
            ExpiresIn=ttl_seconds,
        )

    # ---------------------------------------------------------------- lifecycle

    def delete_session_data(self, session_id: str) -> None:
        from boto3.dynamodb.conditions import Key

        for table, key_fn, cond in (
            (self.sessions, lambda i: {"pk": i["pk"], "sk": i["sk"]},
             Key("pk").eq(session_id)),
            (self.events, lambda i: {"session_id": i["session_id"], "ordinal": i["ordinal"]},
             Key("session_id").eq(session_id)),
        ):
            items = self._query(table, KeyConditionExpression=cond)
            with table.batch_writer() as batch:
                for it in items:
                    if table is self.sessions and it["sk"] == "SESSION":
                        continue  # the caller rewrites the session as a tombstone
                    batch.delete_item(Key=key_fn(it))
        for key in (f"reports/{session_id}.html", f"anchors/{session_id}.json"):
            self.s3.delete_object(Bucket=self.bucket, Key=key)

    def list_sessions(self) -> list[Session]:
        out: list[Session] = []
        kw: dict[str, Any] = {"FilterExpression": "sk = :s", "ExpressionAttributeValues": {":s": "SESSION"}}
        while True:
            r = self.sessions.scan(**kw)
            out += [Session.model_validate_json(i["data"]) for i in r["Items"]]
            if "LastEvaluatedKey" not in r:
                return out
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
