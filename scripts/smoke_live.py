#!/usr/bin/env python3
"""One full session against a deployed rien, end to end, in about a minute. Run it after every deploy and before you record or submit.

    python scripts/smoke_live.py                       # the default URL below
    RIEN_URL=https://example python scripts/smoke_live.py
    RIEN_CODE=some-invite python scripts/smoke_live.py # only if the stack was deployed with require_invite=1

Costs one model turn (about $0.006). It deletes its own session at the end. Exit code 0 means everything passed; the first
failing step prints what it saw and the script exits 1. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get("RIEN_URL", "https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com").rstrip("/")
_CODE_FILE = Path(__file__).resolve().parents[1] / ".local" / "check_code"  # the checks' own tester code (never committed)
CODE = os.environ.get("RIEN_CODE") or (_CODE_FILE.read_text().strip() if _CODE_FILE.exists() else "")
SLOW = 29.0  # API Gateway cuts a request off at 30 s; a turn this slow is a warning

results: list[tuple[str, bool, float, str]] = []


def call(method: str, path: str, body: dict | None = None, token: str | None = None, raw: bool = False):
    req = urllib.request.Request(URL + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            data = r.read()
            return r.status, (data if raw else (json.loads(data) if data else {}))
    except urllib.error.HTTPError as e:
        data = e.read()
        try:
            return e.code, json.loads(data)
        except Exception:
            return e.code, {"raw": data[:200].decode("utf-8", "replace")}


def step(name: str, fn):
    t0 = time.time()
    try:
        note = fn() or ""
        ok = True
    except AssertionError as e:
        note, ok = f"FAILED: {e}", False
    except Exception as e:  # network errors, bad JSON
        note, ok = f"ERROR: {type(e).__name__}: {e}", False
    dt = time.time() - t0
    results.append((name, ok, dt, note))
    print(f"{'ok  ' if ok else 'FAIL'} {dt:5.1f}s  {name}  {note}")
    if not ok:
        sys.exit(summary())


def summary() -> int:
    bad = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad)} of {len(results)} steps passed" + (" - SMOKE FAILED" if bad else " - all good"))
    return 1 if bad else 0


state: dict = {}


def home():
    code, html = call("GET", "/", raw=True)
    assert code == 200, f"GET / gave {code}"
    page = html.decode()
    assert 'id="app"' in page, "the page has no app root"
    m = re.search(r'src="(/assets/[^"]+\.js)"', page)
    assert m, "the page names no script"
    state["js"] = m.group(1)


def script():
    code, js = call("GET", state["js"], raw=True)
    assert code == 200 and len(js) > 10_000, f"script gave {code}, {len(js)} bytes"
    # run from the repo after a build: the live site must serve THIS build (a deploy that silently did nothing still "works")
    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist" / "assets"
    local = sorted(p.name for p in dist.glob("index-*.js")) if dist.is_dir() else []
    if local and not os.environ.get("RIEN_URL"):
        assert state["js"].endswith(local[-1]), f"live serves {state['js'].rsplit('/', 1)[-1]}, the local build is {local[-1]}: not deployed?"
        return f"{len(js) // 1024} KB, matches the local build"
    return f"{len(js) // 1024} KB"


def health():
    code, d = call("GET", "/healthz")
    assert code == 200 and d.get("status") == "ok", f"healthz gave {code} {d}"


def agreement():
    code, d = call("GET", "/v1/eula")
    assert code == 200 and "END USER LICENSE" in d.get("text", ""), "the agreement did not load"
    assert "WHAT ACTUALLY HAPPENS" in d["text"], "the literal section is missing"
    return f"version {d['version']}"


def create():
    code, d = call("POST", "/v1/sessions")
    assert code == 200 and d.get("session_id"), f"create gave {code} {d}"
    state.update(id=d["session_id"], invite=d.get("invite_required"))
    assert "IT IS NOT A PERSON" in d["disclosure"] and "Exit" in d["disclosure"], "the disclosure text is not the current one"
    return f"consent {d['consent_version']}, invite required: {d.get('invite_required')}"


def consent():
    if state["invite"] and not CODE:
        raise AssertionError("this stack needs an invite code: set RIEN_CODE")
    code, d = call("POST", f"/v1/sessions/{state['id']}/consent",
                   {"participant_code": CODE, "consent": True, "age_confirmed": True, "understood_ai_role": True})
    assert code == 200 and d.get("token"), f"consent gave {code} {d}"
    state["token"] = d["token"]


def message():
    """One turn. A server running turns in the background answers 202 and the reply is fetched by polling; the original mode answers
    with the reply at once. Both are checked."""
    tid = "smoke" + str(int(time.time()))
    code, d = call("POST", f"/v1/sessions/{state['id']}/messages",
                   {"text": "honestly i think phone notifications are fine, they keep me in the loop", "client_turn_id": tid}, state["token"])
    mode = "direct"
    if code == 202:
        mode = "background"
        assert d.get("turn_id") == tid, f"202 without the turn id: {d}"
        end = time.time() + 60
        while time.time() < end:
            time.sleep(1)
            code, t = call("GET", f"/v1/sessions/{state['id']}/turns/{tid}", token=state["token"])
            assert code == 200, f"turn poll gave {code} {str(t)[:200]}"
            if t["status"] != "PENDING":
                assert t["status"] == "DONE" and t.get("result"), f"turn ended {t['status']}: {str(t)[:200]}"
                d, code = t["result"], 200
                break
        else:
            raise AssertionError("the reply did not arrive within 60 s")
    assert code == 200 and d.get("entity_text"), f"message gave {code} {str(d)[:200]}"
    assert d.get("status") == "ACTIVE", f"status is {d.get('status')}"
    return f"{mode} reply, {len(d['entity_text'])} chars"


def exit_():
    code, d = call("POST", f"/v1/sessions/{state['id']}/exit", token=state["token"])
    assert code == 200 and d.get("debrief"), f"exit gave {code} {str(d)[:200]}"


def reveal():
    code, d = call("GET", f"/v1/sessions/{state['id']}/reveal", token=state["token"])
    assert code == 200 and d.get("sections"), f"reveal gave {code} {str(d)[:200]}"
    return f"{len(d['sections'])} sections"


def gate():
    """Nothing that reaches a model opens without a valid invite code."""
    if not state.get("invite"):
        return "invites are off on this stack"
    for body in (None, {"code": "RIEN-2222-2222"}):
        code, _ = call("POST", "/v1/study", body)
        assert code == 403, f"a study session opened without a valid code ({code})"
    code, _ = call("POST", "/v1/access", {"code": CODE})
    assert code == 200, f"the check code was refused ({code})"
    return "no code and a wrong code are refused; the check code works"


def delete():
    code, _ = call("DELETE", f"/v1/sessions/{state['id']}", token=state["token"])
    assert code == 200, f"delete gave {code}"
    code, _ = call("GET", f"/v1/sessions/{state['id']}", token=state["token"])
    assert code in (404, 410), f"a deleted session still answers ({code})"


if __name__ == "__main__":
    print(f"smoke test against {URL}\n")
    for name, fn in [("page loads", home), ("script loads", script), ("health check", health), ("agreement served", agreement),
                     ("create session", create), ("invite gate", gate), ("consent", consent), ("one chat turn", message), ("exit", exit_),
                     ("reveal", reveal), ("delete my data", delete)]:
        step(name, fn)
    turn = next(r for r in results if r[0] == "one chat turn")[2]
    if turn > SLOW:
        print(f"WARNING: the chat turn took {turn:.0f} s, close to the 30 s limit")
    sys.exit(summary())
