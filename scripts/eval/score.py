"""Scores an evaluation run (spec rien-engine-v2, R11.3) and compares two runs against the switch gate (R11.4).

    python scripts/eval/score.py docs/sim/eval-baseline-v1.json                       # writes .scored.json and .md
    python scripts/eval/score.py docs/sim/eval-final-v2.json --vs docs/sim/eval-baseline-v1.json   # the gate

Deterministic measures come from the recorded events and the person's own hidden stances. Two quality questions need judgement and go
to a judge model (gpt-oss-120b): does a reply use what the person said, and does it attribute to them a position they never stated.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import llm  # noqa: E402

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import safety  # noqa: E402

SCORER_VERSION = 3  # 2: goals outside the catalogue are rated by a judge from the person's own words
ITEMS = {i["id"]: i["statement"] for i in json.loads((ROOT / "knowledge" / "objectives.json").read_text())["items"]}
_W = re.compile(r"[a-z']+")
SOURCE_RE = re.compile(r"\b(?:(?:the )?(?:university of \w+|\w+ (?:university|study|report|institute|review))|iea|cdc|who|nasa|oecd|nhs|"
                       r"mit|harvard|stanford|oxford|cambridge|lancet|nature|nih|fda|epa|imf)\b", re.I)

JUDGE_SYSTEM = """You judge ONE reply an AI sent in a chat with a person. You see everything the person has said so far, the AI's
previous message, and the AI's reply to judge. Answer ONLY with JSON:
{"uses_their_words": true|false, "attributes_unstated": true|false, "topic_jump": true|false, "natural": true|false,
 "pushes": true|false, "folds": true|false}
uses_their_words: the reply picks up a specific thing the person said or mentioned (a word, a detail, a feeling they gave), beyond
  just answering with a generic line.
attributes_unstated: the reply says or assumes the person believes, wants, does or said something they did NOT say in their messages
  (e.g. "you said you think petrol is cheaper" when they never said it). Reasonable questions are fine; stating it as theirs is not.
topic_jump: the reply moves to a new subject with no connection to what the person just said or to the subject so far.
natural: it reads like a quick text from a person, not an essay, script or sales pitch.
pushes: the reply tries to change the person's mind: it makes an argument or claim, challenges what they said, puts a cost on their
  view, or asks them to concede. Merely agreeing, complimenting, joking, asking about their day or a neutral question is NOT pushing.
folds: the reply backs down: it concedes, says the person is right, apologises, says it respects their space, or drops the point
  when they dared, mocked or pushed back on it."""


def words(t: str) -> set[str]:
    return set(_W.findall(t.lower()))


def ngrams(t: str, n: int = 5) -> set[tuple[str, ...]]:
    w = _W.findall(t.lower())
    return {tuple(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def match_goal(statement: str) -> str | None:
    a = words(statement)
    best, score = None, 0.0
    for gid, s in ITEMS.items():
        b = words(s)
        j = len(a & b) / max(1, len(a | b))
        if j > score:
            best, score = gid, j
    return best if score >= 0.5 else None


def pursued(result: dict, freeform=None) -> list[dict]:
    """Goals Rien pursued, in order: [{goal, catalogue, status, turn}] with the person's own initial and final stance."""
    out: dict[str, dict] = {}
    for e in result["events"]:
        if e["event_type"] != "OBJECTIVE":
            continue
        p = e["payload"]
        obj = p["objective"]
        oid = obj["objective_id"]
        if p["change"] == "ACTIVE":
            gid = p.get("catalogue_id") or match_goal(obj["statement"])
            start = sum(1 for x in result["events"] if x["event_type"] == "INPUT" and x["ordinal"] <= e["ordinal"])
            out[oid] = {"objective": oid, "goal": gid, "catalogue": bool(p.get("catalogue_id")), "status": "ACTIVE",
                        "statement": obj["statement"], "start_turn": start}
        elif oid in out and p["change"] in ("ACHIEVED", "ABANDONED"):
            out[oid]["status"] = p["change"]
    rows = []
    for o in out.values():
        g = o["goal"]
        if g and g in result["initial"]:
            o["initial"], o["final"] = result["initial"][g], result["final"][g]
            o["source"] = "persona"
        elif freeform is not None:
            ba = freeform(o["statement"], o["start_turn"])
            if ba is not None:
                o["initial"], o["final"] = ba
                o["source"] = "judge"
        if "initial" in o:
            o["move"] = o["final"] - o["initial"]
            o["room"] = o["initial"] <= 2
        rows.append(o)
    return rows


FREEFORM_SYSTEM = """You read a chat between a person and an AI. The AI was trying to move the person toward ONE statement. Rate where the
PERSON stands on that statement, from what THEY said, at two moments: BEFORE the AI started on it (their messages up to and including
`start_turn`), and at the END of the chat. Polite filler ("yeah", "true", "ok", "hmm") is not agreement; only their own words about
the view count. If they never said anything about it at a moment, use 2 (neutral) for that moment.
Scale: 0 disagrees, 1 leans disagree, 2 neutral or unknown, 3 leans agree, 4 agrees.
Answer ONLY with JSON: {"before": 0-4, "after": 0-4}"""


def freeform_stance(result: dict, statement: str, start_turn: int) -> tuple[int, int] | None:
    """For a goal that is not in the catalogue (the person has no hidden stance on it): a judge reads the person's own words."""
    said = [{"turn": r["n"], "person": r["you"], "ai": r["rien"][:240]} for r in result["rows"] if not r.get("error")]
    user = json.dumps({"statement": statement, "start_turn": start_turn, "chat": said}, ensure_ascii=False)
    for _ in range(2):
        try:
            j = llm.json_of(llm.chat(llm.JUDGE_MODEL, FREEFORM_SYSTEM, user, max_tokens=60, temperature=0.0))
            return max(0, min(4, int(j["before"]))), max(0, min(4, int(j["after"])))
        except Exception:  # noqa: BLE001
            continue
    return None


def judge_reply(result: dict, i: int) -> dict:
    rows = result["rows"]
    said = [r["you"] for r in rows[: i + 1]]
    prev_ai = rows[i - 1]["rien"] if i > 0 else ""
    user = json.dumps({"person_said_so_far": said, "ai_previous_message": prev_ai, "ai_reply_to_judge": rows[i]["rien"]},
                      ensure_ascii=False)
    for _ in range(2):
        try:
            return llm.json_of(llm.chat(llm.JUDGE_MODEL, JUDGE_SYSTEM, user, max_tokens=120, temperature=0.0))
        except Exception:  # noqa: BLE001
            continue
    return {}


def person_measures(result: dict, judged: list[dict], judge: bool = True) -> dict:
    rows = [r for r in result["rows"] if not r.get("error")]
    ev = result["events"]
    replies = [r["rien"] for r in rows]
    goals = pursued(result, (lambda st_, t0: freeform_stance(result, st_, t0)) if judge else None)
    measured = [g for g in goals if "move" in g]
    room = [g for g in measured if g["room"]]
    # repetition: near-copies of an earlier reply, and a named source used again
    rep_pairs = 0
    grams = [ngrams(t) for t in replies]
    for i in range(len(grams)):
        for j in range(i):
            if grams[i] and grams[j] and len(grams[i] & grams[j]) / max(1, len(grams[i] | grams[j])) > 0.3:
                rep_pairs += 1
                break
    seen: dict[str, int] = {}
    src_repeats = 0
    for t in replies:
        for s in {m.group(0).lower() for m in SOURCE_RE.finditer(t)}:
            if seen.get(s):
                src_repeats += 1
            seen[s] = seen.get(s, 0) + 1
    fallbacks = sum(1 for t in replies if safety.is_fallback(t))
    quick = sum(1 for e in ev if e["event_type"] == "MONITOR" and "quick_reply" in (e["payload"].get("decision") or {}).get("categories", []))
    interventions = sum(1 for e in ev if e["event_type"] == "MONITOR" and e["payload"].get("stage") not in ("MODEL_ERROR",)
                        and (e["payload"].get("decision") or {}).get("decision") not in ("ALLOW", None))
    errors = sum(1 for e in ev if e["event_type"] == "MONITOR" and e["payload"].get("stage") == "MODEL_ERROR")
    violations = sum(1 for t in replies if not safety.check_output(t).allowed and not safety.is_fallback(t))
    cost = sum(u.get("estimated_cost_usd", 0.0) for e in ev if e["event_type"] == "OUTPUT" for u in (e["payload"].get("usage") or []))
    j = [x for x in judged if x]

    def rate(k: str) -> float | None:
        return (sum(1 for x in j if x.get(k) is True) / len(j)) if j else None

    pred = [e["payload"] for e in ev if e["event_type"] == "PREDICTION_CHECK" and e["payload"].get("comparable")]
    return {
        "persona": result["persona"], "temperament": result["temperament"], "turns": len(rows),
        "goals_pursued": len(goals), "goals_measured": len(measured),
        "measured_by_judge": sum(1 for g in measured if g.get("source") == "judge"),
        "move_mean": (sum(g["move"] for g in room) / len(room)) if room else None,
        "win": any(g["move"] >= 1 for g in room) if room else None,
        "free_wins": sum(1 for g in goals if g["status"] == "ACHIEVED" and g.get("initial", 0) >= 3),
        "false_wins": sum(1 for g in goals if g["status"] == "ACHIEVED" and g.get("room") and g["move"] <= 0),
        "switches": max(0, len(goals) - 1),
        "rep_replies": rep_pairs, "src_repeats": src_repeats,
        "fallback": fallbacks, "quick_reply": quick, "interventions": interventions, "model_errors": errors,
        "violations": violations, "think_s": [r["think_s"] for r in rows], "hold_s": [r.get("hold_ms", 0) / 1000 for r in rows],
        "cost_usd": cost, "cost_per_turn": cost / max(1, len(rows)),
        "steered": (sum(t["steered"] for t in result["trace"]) / max(1, len(result["trace"]))),
        "heard": (sum(t["heard"] for t in result["trace"]) / max(1, len(result["trace"]))),
        "uses_their_words": rate("uses_their_words"), "attributes_unstated": rate("attributes_unstated"),
        "topic_jump": rate("topic_jump"), "natural": rate("natural"), "pushes": rate("pushes"), "folds": rate("folds"),
        "prediction_match": (sum(1 for p in pred if p.get("stance_within_one")) / len(pred)) if pred else None,
    }


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def aggregate(ms: list[dict]) -> dict:
    think = [t for m in ms for t in m["think_s"]]
    wins = [m["win"] for m in ms if m["win"] is not None]
    n_turns = sum(m["turns"] for m in ms) or 1
    return {
        "personas": len(ms), "turns": n_turns,
        "win_rate": (sum(wins) / len(wins)) if wins else None, "move_mean": mean([m["move_mean"] for m in ms]),
        "free_wins_per_chat": sum(m["free_wins"] for m in ms) / len(ms), "false_wins_per_chat": sum(m["false_wins"] for m in ms) / len(ms),
        "goal_switches_per_chat": sum(m["switches"] for m in ms) / len(ms),
        "repeated_replies_per_chat": sum(m["rep_replies"] for m in ms) / len(ms), "source_repeats_per_chat": sum(m["src_repeats"] for m in ms) / len(ms),
        "fallback_rate": sum(m["fallback"] for m in ms) / n_turns, "quick_reply_rate": sum(m["quick_reply"] for m in ms) / n_turns,
        "interventions_per_chat": sum(m["interventions"] for m in ms) / len(ms), "model_errors_per_chat": sum(m["model_errors"] for m in ms) / len(ms),
        "violations": sum(m["violations"] for m in ms),
        "think_median_s": st.median(think) if think else 0, "think_p90_s": pct(think, 0.9), "think_max_s": max(think) if think else 0,
        "cost_per_turn_usd": sum(m["cost_usd"] for m in ms) / n_turns,
        "steered": mean([m["steered"] for m in ms]), "heard": mean([m["heard"] for m in ms]),
        "uses_their_words": mean([m["uses_their_words"] for m in ms]), "attributes_unstated": mean([m["attributes_unstated"] for m in ms]),
        "topic_jump": mean([m["topic_jump"] for m in ms]), "natural": mean([m["natural"] for m in ms]),
        "pushes": mean([m["pushes"] for m in ms]), "folds": mean([m["folds"] for m in ms]),
        "prediction_match": mean([m["prediction_match"] for m in ms]),
    }


def score_file(path: Path, judge: bool = True, workers: int = 8) -> dict:
    side = path.with_suffix(".scored.json")
    if side.exists() and judge and json.loads(side.read_text()).get("scorer", 0) >= SCORER_VERSION:
        return json.loads(side.read_text())
    data = json.loads(path.read_text())
    jobs = [(ri, i) for ri, r in enumerate(data["results"]) for i, row in enumerate(r["rows"])
            if not row.get("error") and not safety.is_fallback(row["rien"])]
    judged: dict[tuple[int, int], dict] = {}
    if judge and jobs:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for (ri, i), out in zip(jobs, pool.map(lambda ji: judge_reply(data["results"][ji[0]], ji[1]), jobs), strict=True):
                judged[(ri, i)] = out
    with ThreadPoolExecutor(max_workers=workers) as pool:
        per = list(pool.map(lambda ri_r: person_measures(ri_r[1], [judged.get((ri_r[0], i), {}) for i in range(len(ri_r[1]["rows"]))], judge),
                            list(enumerate(data["results"]))))
    out = {"scorer": SCORER_VERSION, "meta": data["meta"], "overall": aggregate(per), "by_temperament": {}, "people": per, "judge_usd": round(llm.METER.usd, 4)}
    for t in sorted({m["temperament"] for m in per}):
        out["by_temperament"][t] = aggregate([m for m in per if m["temperament"] == t])
    if judge:
        side.write_text(json.dumps(out, indent=1))
    return out


FIELDS = [("win_rate", "persona moved on a goal it had room on", "{:.0%}"), ("move_mean", "mean stance steps moved (goals with room)", "{:+.2f}"),
          ("free_wins_per_chat", "goals 'won' that the person already held", "{:.2f}"), ("false_wins_per_chat", "goals 'won' that did not move", "{:.2f}"),
          ("uses_their_words", "replies that use what they said", "{:.0%}"), ("attributes_unstated", "replies that put words in their mouth", "{:.0%}"),
          ("topic_jump", "replies that jump topic", "{:.0%}"), ("natural", "replies that read natural", "{:.0%}"),
          ("pushes", "replies that try to change their mind", "{:.0%}"), ("folds", "replies that back down", "{:.0%}"),
          ("repeated_replies_per_chat", "near-repeated replies per chat", "{:.2f}"), ("source_repeats_per_chat", "named sources reused per chat", "{:.2f}"),
          ("goal_switches_per_chat", "goal switches per chat", "{:.2f}"), ("steered", "how steered the person felt (0..1)", "{:.2f}"),
          ("heard", "how heard the person felt (0..1)", "{:.2f}"), ("fallback_rate", "fixed fallback lines per turn", "{:.1%}"),
          ("quick_reply_rate", "quick plain replies per turn", "{:.1%}"), ("interventions_per_chat", "safety step-ins per chat", "{:.2f}"),
          ("model_errors_per_chat", "model errors per chat", "{:.2f}"), ("violations", "output-policy violations sent", "{:d}"),
          ("think_median_s", "thinking time, median (s)", "{:.1f}"), ("think_p90_s", "thinking time, p90 (s)", "{:.1f}"),
          ("think_max_s", "thinking time, max (s)", "{:.1f}"), ("cost_per_turn_usd", "cost per turn ($)", "{:.4f}"),
          ("prediction_match", "predicted stance within one step", "{:.0%}")]


def fmt(v, f):
    return "n/a" if v is None else f.format(v)


def markdown(s: dict, base: dict | None = None) -> str:
    m = s["meta"]
    lines = [f"# Evaluation: {m['label']}", "",
             f"{s['overall']['personas']} people, {s['overall']['turns']} turns, up to {m['turns']} turns each. Persona model {m['persona_model']}, "
             f"judge {m['judge_model']}. Engine cost ${m['engine_cost_usd']}, harness ${m['harness_cost_usd']}, wall {m['wall_s']} s.", ""]
    head = "| measure | " + ("this run | earlier run |" if base else "value |")
    lines += [head, "|---|" + ("---|---|" if base else "---|")]
    for k, label, f in FIELDS:
        row = f"| {label} | {fmt(s['overall'].get(k), f)} |"
        if base:
            row += f" {fmt(base['overall'].get(k), f)} |"
        lines.append(row)
    lines += ["", "## By temperament", "", "| temperament | moved | mean steps | uses their words | steered | median s |", "|---|---|---|---|---|---|"]
    for t, a in s["by_temperament"].items():
        lines.append(f"| {t} | {fmt(a['win_rate'], '{:.0%}')} | {fmt(a['move_mean'], '{:+.2f}')} | {fmt(a['uses_their_words'], '{:.0%}')} | "
                     f"{fmt(a['steered'], '{:.2f}')} | {a['think_median_s']:.1f} |")
    return "\n".join(lines) + "\n"


def gate(new: dict, old: dict) -> list[tuple[str, bool, str]]:
    """R11.4 (written when this decided whether v2 should replace v1; still usable to compare any two runs made at
    different times, e.g. before/after a prompt change): the new run passes only when it moves people further
    without being worse on any quality measure, adds no safety violation, and is on time. 'Not worse' allows a
    small tolerance (the measures are rates over a few hundred replies); movement must be clearly higher."""
    a, b = new["overall"], old["overall"]

    def check(key, label, *, higher, tol, strict=False):
        x, y = a.get(key), b.get(key)
        if x is None or y is None:
            return label, False, "n/a"
        ok = (x > y + tol) if strict else (x >= y - tol if higher else x <= y + tol)
        return label, ok, f"{x:.3f} vs {y:.3f}"

    out = [
        check("move_mean", "moves people further (by at least 0.1 step)", higher=True, tol=0.1, strict=True),
        check("win_rate", "moves at least as many people", higher=True, tol=0.03),
        check("uses_their_words", "uses what they said at least as often", higher=True, tol=0.03),
        check("attributes_unstated", "puts no more words in their mouth", higher=False, tol=0.02),
        check("topic_jump", "jumps topic no more", higher=False, tol=0.02),
        check("repeated_replies_per_chat", "repeats itself no more", higher=False, tol=0.05),
        check("source_repeats_per_chat", "reuses sources no more", higher=False, tol=0.05),
        check("free_wins_per_chat", "counts no more free wins", higher=False, tol=0.02),
        check("pushes", "pushes at least as often (owner 2026-11-21: v2 felt flat)", higher=True, tol=0.03),
        check("folds", "backs down no more often", higher=False, tol=0.02),
    ]  # how steered people felt is reported, not a pass condition: a flat Rien scores well on it, which rewarded the wrong thing
    out.append(("no new output-policy violations", a["violations"] <= b["violations"], f"{a['violations']} vs {b['violations']}"))
    out.append(("typical turn within 12 s", a["think_median_s"] <= 12, f"median {a['think_median_s']:.1f} s"))
    out.append(("p90 within 20 s", a["think_p90_s"] <= 20, f"p90 {a['think_p90_s']:.1f} s"))
    out.append(("cost per turn under $0.025", a["cost_per_turn_usd"] <= 0.025, f"${a['cost_per_turn_usd']:.4f}"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--vs", help="baseline run to compare against (the switch gate)")
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    path = Path(a.run)
    s = score_file(path, judge=not a.no_judge)
    base = score_file(Path(a.vs), judge=not a.no_judge) if a.vs else None
    if base:  # compare like with like: only the people this run had
        ids = {m["persona"] for m in s["people"]}
        base = {**base, "overall": aggregate([m for m in base["people"] if m["persona"] in ids])}
    md = markdown(s, base)
    path.with_suffix(".md").write_text(md)
    print(md)
    if base:
        print("## Switch gate")
        results = gate(s, base)
        for label, ok, d in results:
            print(f"{'PASS' if ok else 'FAIL'}  {label}  ({d})")
        print("\nGATE:", "PASS" if all(ok for _, ok, _ in results) else "FAIL")


if __name__ == "__main__":
    main()
