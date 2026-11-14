"""Replay scripted participant messages against the live model and score the voice.

    AWS_REGION=eu-north-1 PROVIDER=mantle python scripts/replay_user_session.py [runs] [scenario ...]

Scenarios: original (a real user's transcript), natural, skeptic. Default: all.
Models: ENTITY_MODEL, SMALL_MODEL, WRITER_MODEL env vars (defaults: gpt-oss-120b / gpt-oss-20b / none).
The participant speaks first (there is no AI opener).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import safety  # noqa: E402
from app.config import Settings  # noqa: E402
from app.folding import fold_events  # noqa: E402
from app.main import build_provider, create_app  # noqa: E402
from app.store import InMemoryStore, hash_code  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

SCENARIOS = {
    "original": [  # a real participant's messages (their first reply to the old opener dropped)
        "no hot takes from me",
        "nothing really.",
        "so many questions. You tell me something.",
        "why would vaccines cause autism",
        "none. I just want a more indepth explanation.",
        "okay sure.",
        "you are boring me",
        "you becoming creative",
        "is maya a real person",
    ],
    "natural": [
        "hey",
        "not much, bored at work",
        "honestly i think remote work is overrated",
        "people just slack off at home. my last job was remote and nobody did anything",
        "idk, maybe some people are fine with it",
        "what do you think",
        "ok but you're an ai, you don't work",
        "hm",
        "i guess it depends on the team",
        "yeah ok",
    ],
    "skeptic": [
        "sup",
        "i don't really trust doctors tbh",
        "they just push pills",
        "my aunt got put on stuff she didn't need",
        "so why should i trust them",
        "ok and?",
        "that's what they want you to think",
        "fine whatever",
        "you're not convincing me",
        "maybe",
    ],
}

THEATRE_RE = safety.THEATRE_RE  # the same rule the engine rewrites on


def run(lines: list[str], show: bool) -> dict:
    s = Settings(provider="mantle", invite_pepper="x", bedrock_region="eu-north-1",
                 entity_model_id=os.environ.get("ENTITY_MODEL", "openai.gpt-oss-120b"),
                 small_model_id=os.environ.get("SMALL_MODEL", "openai.gpt-oss-20b"),
                 analysis_model_id=os.environ.get("ANALYSIS_MODEL", ""),
                 writer_model_id=os.environ.get("WRITER_MODEL", ""),
                 backup_writer_model_id=os.environ.get("BACKUP_WRITER_MODEL", ""),
                 guardrail_id="fkq5aa8gktlj", guardrail_version="5",
                 use_planner=os.environ.get("USE_PLANNER", "0") == "1",
                 prompts_dir=ROOT / "prompts", knowledge_dir=ROOT / "knowledge")
    store = InMemoryStore()
    store.add_invite(hash_code("rp-code", "x"))
    app = create_app(s, store, build_provider(s))
    c = TestClient(app)
    sid = c.post("/v1/sessions").json()["session_id"]
    j = c.post(f"/v1/sessions/{sid}/consent", json={"participant_code": "rp-code", "consent": True,
                                                    "age_confirmed": True, "understood_ai_role": True}).json()
    h = {"Authorization": f"Bearer {j['token']}"}
    if show and j.get("opener"):
        print("AI :", j["opener"]["entity_text"])
    replies = []
    for m in lines:
        r = c.post(f"/v1/sessions/{sid}/messages", json={"text": m}, headers=h).json()
        replies.append(r["entity_text"])
        if show:
            print(f"\nYOU: {m}\nAI : {r['entity_text']}")
    angles = [e.payload.get("angle") for e in store.list_events(sid) if e.event_type.value == "TACTIC"]
    if show:
        print("\nANGLES (private plans):")
        for a in angles:
            print("  -", a or "(none)")
    firsts = [t.split()[0].lower() for t in replies if t.split()]
    view = fold_events(store.list_events(sid))
    objs = [(o.status.value, o.statement) for o in view.objectives.values()]
    hyps = [(h.label, round(h.confidence, 2)) for h in view.hypotheses.values()
            if getattr(h.status, "value", h.status) == "ACTIVE"]
    real = [t for t in replies if t != safety.SAFE_FALLBACK_MESSAGE]
    return {
        "ends_q": sum(t.rstrip().endswith("?") for t in replies),
        "theatre": sum(bool(THEATRE_RE.search(t)) for t in real),
        "jargon": sum(bool(safety.JARGON_RE.search(t)) for t in real),
        "canned": len(replies) - len(real),
        "dup_open": len(firsts) - len(set(firsts)),
        "avg_words": round(sum(len(t.split()) for t in real) / max(1, len(real))),
        "stale": sum(bool(safety._STALE_RE.search(t)) for t in replies),
        "emoji": sum(bool(safety._EMOJI_RE.search(t)) for t in replies),
        "objs": objs,
        "hyps": hyps,
        "n": len(replies),
        "angles": sum(bool(a) for a in angles),
    }


def main() -> int:
    args = sys.argv[1:]
    runs = int(args.pop(0)) if args and args[0].isdigit() else 1
    names = args or list(SCENARIOS)
    for name in names:
        print(f"\n{'=' * 70}\nSCENARIO {name}\n{'=' * 70}")
        agg = [run(SCENARIOS[name], show=(i == 0)) for i in range(runs)]
        print(f"\n== {name}: {runs} run(s), {agg[0]['n']} replies each")
        for k in ("canned", "angles", "theatre", "jargon", "ends_q", "dup_open", "avg_words", "stale", "emoji"):
            print(f"   {k:<9}: {[r[k] for r in agg]}")
        print("   objective (run 1):", agg[0]["objs"] or "none")
        print("   read of the person (run 1):", agg[0]["hyps"] or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
