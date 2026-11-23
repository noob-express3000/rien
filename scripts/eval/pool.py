"""RETIRED (owner, 2026-11-24: "v1 goes... v2 stays"). This was the switch gate used to decide whether v2 was ready
to replace v1 (spec rien-engine-v2, R11.4): it pooled several runs of each engine and compared them. That decision
is made and v1 is gone, so --old (a set of v1 runs) has nothing left to point at; this script has no current use
and is kept only as a record of how that decision was reached. docs/sim/eval-baseline-v1.json and
eval-baseline2-v1.json are the v1 runs it was last run against.

    python scripts/eval/pool.py --new docs/sim/eval-final-v2.json docs/sim/eval-final2-v2.json --old docs/sim/eval-baseline-v1.json docs/sim/eval-baseline2-v1.json

One run is 40 simulated people and only about 25 to 30 of them end up with a goal the harness can measure, so one run's movement
number swings by roughly +/-0.25 steps (the per-person spread is about 1.2). Pooling the people of several runs of the SAME engine
gives the gate a fair footing, and the spread between the runs is printed so nobody has to take the pooled mean on faith.
Each run must already be scored (score.py writes the .scored.json next to it).
"""

from __future__ import annotations

import argparse
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score  # noqa: E402


def load(paths: list[str]) -> tuple[dict, list[dict]]:
    people, per_run = [], []
    for p in paths:
        s = score.score_file(Path(p), judge=True)  # uses the saved .scored.json when it is current
        people += s["people"]
        per_run.append(s["overall"])
    meta = {"label": f"{len(paths)} runs (pooled)", "turns": 15, "persona_model": "-", "judge_model": "-",
            "engine_cost_usd": 0, "harness_cost_usd": 0, "wall_s": 0}
    return {"meta": meta, "overall": score.aggregate(people), "people": people}, per_run


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", nargs="+", required=True)
    ap.add_argument("--old", nargs="+", required=True)
    a = ap.parse_args()
    new, new_runs = load(a.new)
    old, old_runs = load(a.old)
    print(f"new: {len(a.new)} runs, {new['overall']['personas']} sessions.  old: {len(a.old)} runs, {old['overall']['personas']} sessions.\n")
    for key, label, f in [("move_mean", "mean steps moved", "{:+.2f}"), ("win_rate", "moved on a goal with room", "{:.0%}"),
                          ("uses_their_words", "uses what they said", "{:.0%}")]:
        print(f"{label}: new runs " + ", ".join(score.fmt(r.get(key), f) for r in new_runs) +
              " | old runs " + ", ".join(score.fmt(r.get(key), f) for r in old_runs))
    vals = lambda s: [m["move_mean"] for m in s["people"] if m["move_mean"] is not None]  # noqa: E731
    nv, ov = vals(new), vals(old)
    if len(nv) > 1 and len(ov) > 1:
        se = (st.pstdev(nv) ** 2 / len(nv) + st.pstdev(ov) ** 2 / len(ov)) ** 0.5
        diff = st.mean(nv) - st.mean(ov)
        print(f"\nmovement difference {diff:+.2f} steps, standard error {se:.2f} (about {diff / se:.1f} standard errors)\n")
    print("## Switch gate (pooled)")
    results = score.gate(new, old)
    for label, ok, d in results:
        print(f"{'PASS' if ok else 'FAIL'}  {label}  ({d})")
    print("\nGATE:", "PASS" if all(ok for _, ok, _ in results) else "FAIL")


if __name__ == "__main__":
    main()
