"""Builds knowledge/priors.json: the cross-chat starting values for each move family (spec rien-engine-v2, R7.3).

    python scripts/refresh_priors.py docs/sim/eval-full2-v2.json [more eval runs ...] [--live-counts counts.json]

Inputs are outcome COUNTS only: from evaluation-harness runs (synthetic people), and optionally from the live site's anonymous counts
(the `LEARNING#COUNTS` item, exported as JSON). No text and no session ids are read or written. The engine reads the published file,
not the live table, so its behaviour is reproducible from a commit. A value stays 0 until at least MIN_SESSIONS sessions are behind it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import learning  # noqa: E402

OUT = ROOT / "knowledge" / "priors.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*", help="evaluation runs (docs/sim/eval-*.json)")
    ap.add_argument("--live-counts", help="JSON export of the live anonymous counts")
    a = ap.parse_args()
    counts: dict[str, dict[str, float]] = {}
    for path in a.runs:
        counts = _merge(counts, learning.from_eval_results(json.loads(Path(path).read_text())["results"]))
    if a.live_counts:
        counts = _merge(counts, json.loads(Path(a.live_counts).read_text()))
    pri = learning.priors(counts)
    OUT.write_text(json.dumps({
        "version": 1, "min_sessions": learning.MIN_SESSIONS, "shrink": learning.SHRINK,
        "note": "Starting values per move family and situation, from anonymous outcome counts. Built by scripts/refresh_priors.py.",
        "sessions_behind": {k: int(v["n"]) for k, v in sorted(counts.items())},
        "priors": pri}, indent=1, sort_keys=True) + "\n")
    non_zero = sum(1 for d in pri.values() for v in d.values() if v)
    print(f"wrote {OUT.relative_to(ROOT)}: {sum(len(d) for d in pri.values())} situation/family values, {non_zero} above zero")


def _merge(a: dict, b: dict) -> dict:
    out = {k: dict(v) for k, v in a.items()}
    for k, v in b.items():
        c = out.setdefault(k, {"n": 0.0, "delta": 0.0, "backlash": 0.0})
        for f in ("n", "delta", "backlash"):
            c[f] += float(v.get(f, 0.0))
    return out


if __name__ == "__main__":
    main()
