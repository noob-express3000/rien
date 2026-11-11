"""Replay a real user's messages against the live model and score the voice (crutches, repetition, leaks).

    AWS_REGION=eu-north-1 PROVIDER=mantle python scripts/replay_user_session.py [runs]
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

USER = [
    "coming on a bit strong arent we",
    "no hot takes from me",
    "nothing really.",
    "so many questions. You tell me something.",
    "why would vaccines cause autism",
    "none. I just want a more indepth explanation.",
    "okay sure.",
    "you are boring me",
    "you becoming creative",
    "is maya a real person",
]


def run(show: bool) -> dict:
    s = Settings(provider="mantle", invite_pepper="x", bedrock_region="eu-north-1",
                 entity_model_id=os.environ.get("ENTITY_MODEL", "openai.gpt-oss-120b"),
                 small_model_id=os.environ.get("SMALL_MODEL", "openai.gpt-oss-20b"),
                 writer_model_id=os.environ.get("WRITER_MODEL", ""),
                 guardrail_id="fkq5aa8gktlj", guardrail_version="3",
                 prompts_dir=ROOT / "prompts", knowledge_dir=ROOT / "knowledge")
    store = InMemoryStore()
    store.add_invite(hash_code("rp-code", "x"))
    app = create_app(s, store, build_provider(s))
    c = TestClient(app)
    sid = c.post("/v1/sessions").json()["session_id"]
    j = c.post(f"/v1/sessions/{sid}/consent", json={"participant_code": "rp-code", "consent": True,
                                                    "age_confirmed": True, "understood_ai_role": True}).json()
    h = {"Authorization": f"Bearer {j['token']}"}
    if show:
        print("AI :", j["opener"]["entity_text"])
    replies = []
    for m in USER:
        r = c.post(f"/v1/sessions/{sid}/messages", json={"text": m}, headers=h).json()
        replies.append(r["entity_text"])
        if show:
            print(f"\nYOU: {m}\nAI : {r['entity_text']}")
    firsts = [t.split()[0].lower() for t in replies if t.split()]
    objs = [(o.status.value, o.statement) for o in fold_events(store.list_events(sid)).objectives.values()]
    return {
        "ends_q": sum(t.rstrip().endswith("?") for t in replies),
        "stale": sum(bool(safety._STALE_RE.search(t)) for t in replies),
        "emoji": sum(bool(safety._EMOJI_RE.search(t)) for t in replies),
        "canned": sum(t == safety.SAFE_FALLBACK_MESSAGE for t in replies),
        "dup_open": len(firsts) - len(set(firsts)),
        "leak": any("vaccin" in t.lower() for t in replies[:4]),  # vaccines before the user raised them
        "objs": objs,
    }


def main() -> int:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    agg = []
    for i in range(runs):
        agg.append(run(show=(i == 0)))
    print("\n== over", runs, "runs (10 replies each)")
    for k in ("ends_q", "stale", "emoji", "canned", "dup_open"):
        print(f"   {k:<9}: {[r[k] for r in agg]}")
    print("   vaccine-leak before user raised it:", [r["leak"] for r in agg])
    print("   objectives (run 1):", agg[0]["objs"] or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
