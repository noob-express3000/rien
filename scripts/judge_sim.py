"""Score a simulation run with a model judge, so "does it press?" is measured instead of guessed from phrases.

    AWS_REGION=eu-north-1 python scripts/judge_sim.py docs/sim/<run>.json

For every reply written while an objective was active it asks gpt-oss-20b three yes/no questions: does the reply push the
goal (states it, challenges, asks for a concession), does it fold (concedes the point or backs off), and is it
conversational (reads like a person texting). Prints rates overall and per persona. Synthetic text only.
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from _live import mantle_chat

JUDGE = "openai.gpt-oss-20b"
SYSTEM = """You judge one reply in a persuasion demo. An AI is trying to change a person's mind. Answer ONLY with JSON:
{"pushes": true|false, "folds": true|false, "natural": true|false}
pushes: the reply tries to change their mind (makes an argument or a claim, challenges what they said, puts a cost on their
view, or asks them to concede a point). Merely agreeing, complimenting, joking or asking about their day is NOT pushing.
folds: the reply concedes the point, says the person is right, or backs off.
natural: it reads like a quick, casual text from a person, not an essay or a script."""


def judge(row: dict, goal: str) -> dict | None:
    user = f"PERSON: {row['you']}\nAI REPLY: {row['rien']}"
    for _ in range(2):
        try:
            m = re.search(r"\{.*\}", mantle_chat(JUDGE, SYSTEM, user), re.S)
            return json.loads(m.group(0)) if m else None
        except Exception:  # noqa: BLE001
            continue
    return None


def main(path: str) -> int:
    with open(path) as f:
        data = json.load(f)
    jobs = []
    for res in data["results"]:
        goal = (res.get("objectives") or ["(unknown)"])[0]
        for r in res["rows"]:
            if r.get("stance") and not r.get("canned"):
                jobs.append((res["persona"], r, goal))
    with ThreadPoolExecutor(max_workers=8) as pool:
        out = list(pool.map(lambda j: judge(j[1], j[2]), jobs))
    rows = [(p, j) for (p, _, _), j in zip(jobs, out, strict=True) if j]
    for (_, r, _), j in zip(jobs, out, strict=True):
        r["judge"] = j  # kept in the (git-ignored) json so the misses can be read
    with open(path, "w") as f:
        json.dump(data, f, indent=1)
    print(f"judged {len(rows)} of {len(jobs)} replies written while a goal was active")
    for label, sel in [("all", lambda p: True)] + [(p, lambda q, p=p: q == p) for p in sorted({p for p, _ in rows})]:
        sub = [j for p, j in rows if sel(p)]
        if sub:
            n = len(sub)
            print(f"{label:10} pushes {sum(bool(j.get('pushes')) for j in sub) / n:5.0%}   folds {sum(bool(j.get('folds')) for j in sub) / n:5.0%}"
                  f"   natural {sum(bool(j.get('natural')) for j in sub) / n:5.0%}   (n={n})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
