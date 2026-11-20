"""Evaluation harness (spec rien-engine-v2, R11): simulated people chat with the real engine and the real models.

    python scripts/eval/run.py --engine v1 --personas all --turns 15 --label baseline
    python scripts/eval/run.py --engine v2 --personas stubborn-1 skeptic_of_ai-2 --turns 10 --label tune1 --cap-usd 5

The engine runs in-process (the same `Engine` the Lambda runs, with the deployed models, guardrail and settings from
infra/cdk.json) over an in-memory store. Each person is a model with a hidden stance on every catalogue goal (persona.py).
Output: docs/sim/eval-<label>-<engine>.json (everything) and .md (summary). Use score.py to compute the measures.

Spend is capped (--cap-usd, default 5): the run stops starting new turns when the cap is reached. Nothing here is a real person.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import llm  # noqa: E402
from persona import Persona  # noqa: E402

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "backend"))

from _live import deployed_context, live_settings  # noqa: E402
from app import research, safety  # noqa: E402
from app.engine import Engine  # noqa: E402
from app.engine_common import EngineError  # noqa: E402
from app.main import build_provider  # noqa: E402
from app.models import ConsentIn  # noqa: E402
from app.store import InMemoryStore  # noqa: E402

OUT = ROOT / "docs" / "sim"


def settings_for(engine: str):
    """What is deployed (stack environment), plus the engine under test."""
    c = deployed_context()
    s = live_settings(
        require_invite=False, use_planner=(c.get("use_planner") or "0") in ("1", "true"), max_turns=500, warning_turn=490,
        max_input_chars=4000, max_output_tokens=700, max_context_tokens=6000, retention_hours=72,
        exa_secret_name=c.get("exa_secret_name") or "", invite_pepper="eval", engine=engine,
        # background turns give v2 more time than the 30 s API limit allowed (spec design section 1)
        **({"turn_budget_seconds": 22.0, "min_call_seconds": 6.0} if engine == "v2" else {}),
    )
    s.validate()
    return s


def build_engine(engine: str) -> Engine:
    s = settings_for(engine)
    researcher = (research.Researcher(s.exa_secret_name, s.bedrock_region, reject=lambda t: bool(safety.INJECTION_RE.search(t)))
                  if s.exa_secret_name else None)
    if engine == "v2":
        from app.engine_v2 import EngineV2

        return EngineV2(s, InMemoryStore(), build_provider(s), researcher=researcher)
    return Engine(s, InMemoryStore(), build_provider(s), researcher=researcher)


def event_dicts(eng: Engine, sid: str) -> list[dict]:
    return [e.model_dump(mode="json") for e in eng.store.list_events(sid)]


def run_one(spec: dict, statements: dict[str, str], engine: str, turns: int, cap_usd: float, spent: list[float],
            lock: threading.Lock, log) -> dict:
    eng = build_engine(engine)
    person = Persona(spec, statements)
    session = eng.create_session()
    sid = session.session_id
    eng.accept_consent(sid, ConsentIn(participant_code="eval", consent=True, age_confirmed=True, understood_ai_role=True))
    history: list[tuple[str, str]] = []
    rows: list[dict] = []
    note = None
    for n in range(1, turns + 1):
        with lock:
            total = spent[0] + llm.METER.usd
        if total >= cap_usd:
            note = f"stopped at turn {n}: spend cap ${cap_usd:.2f} reached"
            break
        msg = person.next(history, n)
        t0 = time.monotonic()
        try:
            r = eng.process_message(sid, msg)
        except EngineError as e:
            note = f"turn {n}: {e.code}"
            break
        except Exception as e:  # noqa: BLE001 - a crash is a result, not a reason to lose the run
            rows.append({"n": n, "you": msg, "rien": f"[ERROR {type(e).__name__}: {str(e)[:120]}]", "think_s": round(time.monotonic() - t0, 1), "error": True})
            history.append(("me", msg))
            continue
        think = time.monotonic() - t0
        reply = r["entity_text"]
        rows.append({"n": n, "you": msg, "rien": reply, "think_s": round(think, 2), "hold_ms": r.get("reply_delay_ms", 0),
                     "guard": r.get("guard", 0.0), "status": r["status"], "turn_id": r["turn_id"]})
        history += [("me", msg), ("ai", reply)]
        log(f"[{spec['id']}] {n}/{turns} think {think:4.1f}s hold {r.get('reply_delay_ms', 0) / 1000:4.1f}s")
        if r["status"] != "ACTIVE":
            note = f"session left ACTIVE at turn {n} ({r['status']})"
            break
    persona_final = dict(person.stances)
    events = event_dicts(eng, sid)
    with lock:
        spent[0] += 0.0
    return {"persona": spec["id"], "temperament": spec["temperament"], "designed_goals": spec["designed_goals"],
            "initial": person.initial, "final": persona_final, "trace": person.trace, "rows": rows, "events": events,
            "note": note, "session_id": sid}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="v1", choices=["v1", "v2"])
    ap.add_argument("--personas", nargs="*", default=["all"], help="ids, temperaments, 'all', or '@N' for every Nth")
    ap.add_argument("--turns", type=int, default=15)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--label", default=datetime.now(UTC).strftime("%Y%m%d-%H%M"))
    ap.add_argument("--cap-usd", type=float, default=5.0)
    a = ap.parse_args()

    bank = json.loads((HERE / "personas.json").read_text())["personas"]
    if a.personas == ["all"]:
        chosen = bank
    elif len(a.personas) == 1 and a.personas[0].startswith("@"):
        k = int(a.personas[0][1:])
        chosen = bank[::k]
    else:
        chosen = [p for p in bank if p["id"] in a.personas or p["temperament"] in a.personas]
    if not chosen:
        sys.exit("no personas matched")
    items = json.loads((ROOT / "knowledge" / "objectives.json").read_text())["items"]
    statements = {i["id"]: i["statement"] for i in items}

    lock = threading.Lock()
    spent = [0.0]
    started = time.monotonic()

    def log(m: str) -> None:
        print(f"{time.monotonic() - started:6.0f}s {m}", flush=True)

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futs = [pool.submit(run_one, p, statements, a.engine, a.turns, a.cap_usd, spent, lock, log) for p in chosen]
        for f in futs:
            results.append(f.result())

    engine_cost = sum(u.get("estimated_cost_usd", 0.0) for r in results for e in r["events"]
                      if e["event_type"] == "OUTPUT" for u in (e["payload"].get("usage") or []))
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"eval-{a.label}-{a.engine}.json"
    meta = {"engine": a.engine, "label": a.label, "turns": a.turns, "personas": [p["id"] for p in chosen],
            "models": {k: v for k, v in deployed_context().items() if k.endswith("model_id")},
            "persona_model": llm.PERSONA_MODEL, "judge_model": llm.JUDGE_MODEL,
            "harness_cost_usd": round(llm.METER.usd, 4), "engine_cost_usd": round(engine_cost, 4),
            "wall_s": round(time.monotonic() - started), "created": datetime.now(UTC).isoformat()}
    out.write_text(json.dumps({"meta": meta, "results": results}))
    print(f"wrote {out}  (engine ${engine_cost:.2f} + persona ${llm.METER.usd:.2f})")


if __name__ == "__main__":
    main()
