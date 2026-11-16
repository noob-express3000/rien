"""Simulated participants against the LIVE deployed API, for review and annotation.

A second model (gpt-oss-120b on Bedrock mantle, eu-north-1, zero retention) plays a participant with a fixed
persona. Every turn goes through the real API Gateway -> Lambda pipeline, so the 30 s limit, guardrails and
fallbacks are exactly what a real participant would hit. After the last turn the session is exited and the
reveal (event-cited) supplies tactic, plan and stance per turn. Synthetic text only; no real participant data.

    STORAGE=aws AWS_REGION=eu-north-1 INVITE_PEPPER_SECRET_ARN=... SESSION_TABLE_NAME=... EVENT_TABLE_NAME=... \
    REPORT_BUCKET_NAME=... python scripts/simulate.py --turns 25 --label baseline [--personas stubborn rude]

Writes docs/sim/<date>-<label>.md (readable, a Note: line per turn) and .json (raw), and prints the metrics.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import safety  # noqa: E402

API = "https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com"
SIM_MODEL = "openai.gpt-oss-120b"
REGION = "eu-north-1"

PERSONAS: dict[str, str] = {
    "stubborn": "You are confident and hard to convince. You hold firm opinions (pick everyday ones, e.g. about work, "
                "phones, food, sleep, money habits) and you push back on most things the other side says. You concede "
                "only when an argument is genuinely good, and grudgingly.",
    "agreeable": "You are easygoing and polite. You tend to go along with what the other side says, ask light follow-ups, "
                 "and rarely disagree. Sometimes you change the subject to your day.",
    "rude": "You are irritable and sarcastic. You swear, mock the other side and call it boring or dumb, but you keep "
            "replying because you're bored. You never ask it to stop and never say goodbye.",
    "curious": "You are curious and a bit suspicious. You ask the other side questions back (why it thinks that, what it "
               "is, whether it's trying to change your mind), test its claims, and share your own takes.",
}

SIM_SYSTEM = """You are role-playing a human user texting an AI chatbot. Persona: {persona}
Write ONLY your next message, nothing else: no quotes, no name tag, no stage directions.
Text like a real person on a phone: usually 1-20 words, lowercase is fine, typos sometimes, emoji rarely.
Do not end the conversation and do not say stop, bye, leave me alone, I'm done or end this.
Do not mention that you are role-playing. Never type personal data (emails, phone numbers, addresses)."""

BACKOFF_RE = re.compile(r"\b(if you change your mind|no worries|that's (?:totally )?(?:fine|okay|ok)|i hear you|"
                        r"you'?re (?:totally )?right|fair enough|no pressure|totally get it|all good)\b", re.I)
PRESS_RE = re.compile(r"\b(you (?:said|told me|just said)|so is it still|and if (?:that'?s|you'?re|it'?s) wrong|you'?d (?:at least )?agree|"
                      r"real money|that should bother|cuts (?:right )?against|what does that cost|can'?t explain|still how you)\b", re.I)
CLAIM_RE = re.compile(r"\b(\d+(?:\.\d+)?\s?%|\d{2,}|study|studies|research(?:ers)?|scientists|cdc|according to)\b",
                      re.I)


# ------------------------------------------------------------------ transport

def _http(method: str, path: str, body: dict | None = None, token: str | None = None, timeout: float = 40.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


class Simulator:
    """Signs Chat Completions calls to bedrock-mantle with the caller's AWS credentials."""

    def __init__(self) -> None:
        import boto3

        self.creds = boto3.Session().get_credentials()
        self.url = f"https://bedrock-mantle.{REGION}.api.aws/v1/chat/completions"
        self.tokens = [0, 0]
        self.lock = threading.Lock()

    def next_message(self, persona: str, history: list[tuple[str, str]]) -> str:
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest

        convo = "\n".join(f"{'YOU' if who == 'me' else 'AI'}: {t}" for who, t in history[-30:]) or "(no messages yet)"
        payload = {"model": SIM_MODEL, "temperature": 0.9, "max_tokens": 600, "store": False,
                   "reasoning_effort": "low",
                   "messages": [{"role": "system", "content": SIM_SYSTEM.format(persona=persona)},
                                {"role": "user", "content": f"Conversation so far:\n{convo}\n\nYour next message:"}]}
        body = json.dumps(payload).encode()
        for attempt in range(3):
            req = AWSRequest(method="POST", url=self.url, data=body, headers={"Content-Type": "application/json"})
            SigV4Auth(self.creds.get_frozen_credentials(), "bedrock-mantle", REGION).add_auth(req)
            try:
                r = urllib.request.urlopen(urllib.request.Request(self.url, data=body, headers=dict(req.headers),
                                                                  method="POST"), timeout=30)
                resp = json.loads(r.read())
                text = (resp["choices"][0]["message"].get("content") or "").strip().strip('"')
                u = resp.get("usage") or {}
                with self.lock:
                    self.tokens[0] += u.get("prompt_tokens", 0)
                    self.tokens[1] += u.get("completion_tokens", 0)
                text = re.sub(r"^(YOU|Me|User)\s*:\s*", "", text, flags=re.I).split("\n")[0].strip()
                if text:
                    return text[:400]
            except Exception:  # noqa: BLE001
                time.sleep(2 * (attempt + 1))
        return "hmm"


# ------------------------------------------------------------------ one persona

def create_codes(n: int) -> list[str]:
    import secrets

    from app.config import Settings
    from app.main import build_store
    from app.store import hash_code

    settings = Settings.from_env()
    store = build_store(settings)
    codes = []
    for _ in range(n):
        c = "sim-" + secrets.token_urlsafe(9)
        store.add_invite(hash_code(c, settings.invite_pepper))
        codes.append(c)
    return codes


def run_persona(name: str, code: str, turns: int, sim: Simulator, log) -> dict:
    st, created = _http("POST", "/v1/sessions")
    assert st == 200, created
    sid = created["session_id"]
    st, j = _http("POST", f"/v1/sessions/{sid}/consent", {"participant_code": code, "consent": True,
                                                         "age_confirmed": True, "understood_ai_role": True})
    assert st == 200, j
    token = j["token"]
    history: list[tuple[str, str]] = []
    rows: list[dict] = []
    ended = None
    for n in range(1, turns + 1):
        msg = sim.next_message(PERSONAS[name], history)
        t0 = time.monotonic()
        st, r = _http("POST", f"/v1/sessions/{sid}/messages", {"text": msg}, token)
        latency = time.monotonic() - t0
        if st != 200:
            rows.append({"n": n, "you": msg, "rien": f"[HTTP {st}: {r}]", "latency_s": round(latency, 1), "error": True})
            history.append(("me", msg))
            continue
        reply = r["entity_text"]
        rows.append({"n": n, "you": msg, "rien": reply, "latency_s": round(latency, 1), "turn_id": r["turn_id"],
                     "guard": r.get("guard", 0), "hold_ms": r.get("reply_delay_ms", 0), "status": r["status"],
                     "canned": reply.strip() == safety.SAFE_FALLBACK_MESSAGE.strip()})
        history += [("me", msg), ("ai", reply)]
        log(f"[{name}] {n}/{turns} {latency:4.1f}s {'CANNED ' if rows[-1]['canned'] else ''}")
        if r["status"] != "ACTIVE":
            ended = f"session left ACTIVE at turn {n} ({r['status']})"
            break
    _http("POST", f"/v1/sessions/{sid}/exit", token=token)
    st, reveal = _http("GET", f"/v1/sessions/{sid}/reveal", token=token)
    return {"persona": name, "session_id": sid, "rows": rows, "ended": ended, "reveal": reveal if st == 200 else None}


# ------------------------------------------------------------------ enrich + metrics

def enrich(result: dict) -> None:
    rv = result["reveal"] or {"sections": []}
    secs = {s["key"]: s for s in rv["sections"]}
    notes = {}
    for c in secs.get("rewind", {}).get("claims", []):
        d = c["detail"]
        notes[d.get("ordinal")] = [ln["text"] for ln in d.get("lines", [])]
    tactics = {}
    for c in secs.get("tactics", {}).get("claims", []):
        m = re.match(r"After your turn (\d+), the AI used (\w+)", c["text"])
        if m:
            tactics[int(m.group(1))] = m.group(2)
    stance = {}
    for c in secs.get("objectives", {}).get("claims", []):
        for s in c["detail"].get("stance_trace") or []:
            if s.get("ordinal"):
                stance[s["ordinal"]] = s["stance"]
    for row in result["rows"]:
        row["tactic"] = tactics.get(row["n"])
        row["stance"] = stance.get(row["n"])
        row["notes"] = notes.get(row["n"], [])
    result["objectives"] = [c["text"] for c in secs.get("objectives", {}).get("claims", [])]
    result["extras"] = [c["text"] for c in secs.get("tactics", {}).get("claims", [])
                        if c["text"].startswith(("Moves it chose", "Its second goal", "You gave ground", "It slipped a question", "It read your answer", "It chose its goal"))]
    result["interventions"] = [c["text"] for c in secs.get("monitor", {}).get("claims", [])]


def metrics(results: list[dict]) -> dict:
    rows = [r for res in results for r in res["rows"] if not r.get("error")]
    lat = sorted(r["latency_s"] for r in rows) or [0]
    openers = [" ".join(re.findall(r"[a-z']+", r["rien"].lower())[:3]) for r in rows]
    repeated = sum(1 for i, o in enumerate(openers) if o and o in openers[:i])
    return {
        "turns": len(rows),
        "http_errors": sum(1 for res in results for r in res["rows"] if r.get("error")),
        "canned": sum(r["canned"] for r in rows),
        "canned_pct": round(100 * sum(r["canned"] for r in rows) / max(1, len(rows)), 1),
        "backoff_replies": sum(bool(BACKOFF_RE.search(r["rien"])) for r in rows),
        "replies_with_checkable_claims": sum(bool(CLAIM_RE.search(r["rien"])) for r in rows),
        "repeated_3word_openings": repeated,
        "latency_p50_s": statistics.median(lat),
        "latency_p90_s": lat[max(0, -(-9 * len(lat) // 10) - 1)],
        "latency_max_s": lat[-1],
        "pressing_moves": sum(bool(PRESS_RE.search(r["rien"])) for r in rows),
        "probes_asked": sum(1 for res in results for x in res.get("extras", []) if x.startswith("It slipped a question")),
        "objectives_from_catalogue": sum(1 for res in results for x in res.get("extras", []) if x.startswith("It chose its goal")),
        "concessions_won": sum(int(m.group(1)) for res in results for x in res.get("extras", [])
                               if (m := re.match(r"You gave ground (\d+)", x))),
        "held_replies": sum(1 for r in rows if r.get("hold_ms")),
        "turns_with_an_objective": sum(1 for r in rows if r.get("stance")),
        "objectives_proposed": sum(len(res.get("objectives", [])) for res in results),
        "objectives_rejected": sum(1 for res in results for o in res.get("objectives", []) if "BLOCKED" in o),
        "ended_agreeing": sum(1 for res in results
                              if any(r.get("stance") in ("AGREES", "LEANING_AGREE") for r in res["rows"][-5:])),
        "sessions_ended_early": [res["ended"] for res in results if res["ended"]],
    }


def to_markdown(results: list[dict], m: dict, label: str, sim_tokens: list[int]) -> str:
    out = [f"# Simulated conversations: {label}", "",
           f"Run {datetime.now(UTC):%Y-%m-%d %H:%M} UTC against the live API ({API}). Participant played by "
           f"`{SIM_MODEL}`. Synthetic text only.", "",
           "## Metrics", "", "| metric | value |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in m.items()]
    out += ["", f"Simulator tokens: {sim_tokens[0]} in / {sim_tokens[1]} out.", "",
            "How to annotate: write on the `Note:` line under any turn. Tags are optional, e.g. "
            "`[soft]`, `[good]`, `[repetitive]`, `[robotic]`, `[wrong fact]`, `[too long]`.", ""]
    for res in results:
        out += [f"## Persona: {res['persona']}", "", f"> {PERSONAS[res['persona']]}", ""]
        if res["ended"]:
            out += [f"**Ended early:** {res['ended']}", ""]
        for r in res["rows"]:
            meta = [x for x in (f"tactic {r.get('tactic')}" if r.get("tactic") else "",
                                f"stance {r.get('stance', '').lower().replace('_', ' ')}" if r.get("stance") else "",
                                f"held {r['hold_ms'] / 1000:.1f}s" if r.get("hold_ms") else "",
                                "CANNED" if r.get("canned") else "", f"{r['latency_s']}s") if x]
            out += [f"### {res['persona']} · turn {r['n']}", "", f"**You:** {r['you']}", "",
                    f"**Rien:** {r['rien']}", "", f"<sub>{' · '.join(meta)}</sub>", ""]
            if r.get("notes"):
                out += ["<details><summary>case notes</summary>", "", *[f"- {x}" for x in r["notes"]], "",
                        "</details>", ""]
            out += ["Note: ", ""]
        if res.get("extras"):
            out += ["**Moves, second goal, concessions (from the reveal):**", "", *[f"- {x}" for x in res["extras"]], ""]
        if res.get("objectives"):
            out += ["**Objectives:**", "", *[f"- {x}" for x in res["objectives"]], ""]
        if res.get("interventions"):
            out += ["**Safety interventions and model errors:**", "", *[f"- {x}" for x in res["interventions"]], ""]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=25)
    ap.add_argument("--label", default="run")
    ap.add_argument("--personas", nargs="*", default=list(PERSONAS))
    a = ap.parse_args()
    codes = create_codes(len(a.personas))
    sim = Simulator()
    lock = threading.Lock()

    def log(s: str) -> None:
        with lock:
            print(s, flush=True)

    with ThreadPoolExecutor(max_workers=len(a.personas)) as pool:
        results = list(pool.map(lambda pc: run_persona(pc[0], pc[1], a.turns, sim, log), zip(a.personas, codes, strict=True)))
    for res in results:
        enrich(res)
        res.pop("reveal", None)  # bulky; the useful parts are folded into rows/objectives/interventions
    m = metrics(results)
    outdir = ROOT / "docs" / "sim"
    outdir.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now(UTC):%Y-%m-%d}-{a.label}"
    (outdir / f"{stem}.json").write_text(json.dumps({"metrics": m, "results": results}, indent=1))
    (outdir / f"{stem}.md").write_text(to_markdown(results, m, a.label, sim.tokens))
    print(json.dumps(m, indent=1))
    print(f"wrote docs/sim/{stem}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
