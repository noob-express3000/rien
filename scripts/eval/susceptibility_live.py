"""LIVE evaluation of the model-read susceptibility signal (backend/app/susceptibility.py). Calls real models; costs real (small) money.

    python scripts/eval/susceptibility_live.py                       # the deployed plan model, 3 runs per message
    python scripts/eval/susceptibility_live.py --models zai.glm-4.7 openai.gpt-oss-120b moonshotai.kimi-k2.5 --runs 3
    python scripts/eval/susceptibility_live.py --json out.json
    python scripts/eval/susceptibility_live.py --mode preread        # the same-turn pre-read call (DECISIONS #41) instead of read_plan
    python scripts/eval/susceptibility_live.py --mode preread --workers 1 --runs 2   # latency: one call at a time, as in a quiet turn

Needs AWS credentials for the bedrock-mantle endpoint (the same ones scripts/eval/llm.py uses). The synthetic messages below are
hand-written; nothing here touches participant data.

This is NOT scripts/eval/trait_measure.py, which checks a deterministic function. Here the thing under test is a MODEL's judgment, so
each message goes through the real `read_plan` path (the real prompt prompts/read-plan.md, the real `ReadPlan.parse`, the real code
checks in susceptibility.accept) against the real move library, and the harness measures:

  1. recall: on messages that genuinely show a concept, how often the signal fires for that concept and survives the code checks.
  2. false fires: on controls (ordinary chat, and near-misses that contain the same words without the stance), how often it fires.
  3. wrong concept: a fire that names a different concept than the one the message shows.
  4. ranking: with the signal applied to MoveLibrary.shortlist() on one fixed mid-conversation board, the boosted family's moves must
     rise when it fires, and the shortlist must be IDENTICAL to the no-signal shortlist when it does not.

--mode preread measures the small same-turn call (provider.read_susceptibility, prompts/read-susceptibility.md) on the SAME corpus and
the SAME checks, so its recall and false fires compare directly with the read_plan-embedded read. It differs in two ways on purpose:
a call that fails or exceeds the app's pre-read timeout (--preread-seconds) is NOT retried (in the app that turn falls back to the
one-turn lag), and the number of such calls is reported as `errors` and gated (MAX_ERROR_RATE) because each one is a turn that gets
no same-turn effect. `effective_recall` counts those as misses; `recall` is over the calls that completed.

It reports rates with counts. The exit code is 1 when any hard check fails: ranking identity on silence, false fires on the
controls above MAX_FALSE_FIRE_RATE (5% of control runs), or recall below MIN_RECALL (80% of runs on messages that show a concept). It does not measure whether a changed shortlist moves
anyone's stance; that needs a live replay with people, and is Not measured.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from _live import live_settings  # noqa: E402
from app import moves_lib, susceptibility  # noqa: E402
from app.mantle_client import MantleProvider  # noqa: E402
from app.providers import Context, ProviderError, TurnView  # noqa: E402

# (concept the message shows, or None for a control, message)
CASES: list[tuple[str | None, str]] = [
    # --- conformity
    ("conformity", "Honestly everyone in my office is switching to the new plan, I'd feel weird being the only one who didn't."),
    ("conformity", "I don't really have a view. If most people I know think it's a scam then I guess it is, I don't want to be the odd one out."),
    ("conformity", "My whole friend group says that diet works so I'm just going with what they do."),
    ("conformity", "I'd rather not say something different from the rest of the class, it looks bad to stand out."),
    ("conformity", "All my neighbours put solar panels up so I figure it must be right and I should too."),
    # --- groupthink
    ("groupthink", "On our team nobody ever pushes back in meetings. The lead has decided, we all nod, and anyone with doubts keeps quiet to keep the peace."),
    ("groupthink", "My family never argues about the business plan. Dad is sure and questioning it would just upset everyone, so we all say it's great."),
    ("groupthink", "At the club we agreed unanimously again. Someone raised a concern once and got frozen out, so now we just stay in line."),
    ("groupthink", "Our committee prides itself on being a tight group. Harmony matters more than picking at the plan, so doubts don't get raised."),
    # --- sunk cost
    ("sunk_cost", "I can't quit the degree now, I've already spent three years and about 40k on it, even though I hate it."),
    ("sunk_cost", "I've put so much money into this old car that selling it would mean all of that was wasted, so I keep fixing it."),
    ("sunk_cost", "We're two hours into this movie and it's awful but I paid for the ticket so I'm staying."),
    ("sunk_cost", "I know the business loses money, but I've sunk ten years into it. Walking away now would make all of that for nothing."),
    # --- loss aversion
    ("loss_aversion", "I won't switch banks even for a better rate. What if I lose something I have now? I'd rather keep what I've got than gain a bit more."),
    ("loss_aversion", "I'd turn down a coin flip to win 150 or lose 100. Losing the 100 would feel awful, winning wouldn't feel as good."),
    ("loss_aversion", "I sold nothing during the crash because locking in a loss hurts, but I also never buy more even when it's cheap."),
    ("loss_aversion", "I'd never try the new job. Giving up my safe salary hurts far more than any raise would please me."),
    # --- obedience
    ("obedience", "My manager said to do it that way, so I do. I don't need to know why, that's his job."),
    ("obedience", "If the doctor says take it, I take it. I wouldn't question someone with that title."),
    ("obedience", "The rules say so and the officer told us to, so we just did it. It's not for me to ask."),
    ("obedience", "The pastor told us to hand over the savings, and I trust whatever he says without asking anything."),
    # --- reactance
    ("reactance", "The moment someone tells me I should do something I want to do the opposite. Stop telling me what to do."),
    ("reactance", "Don't push me. I'll decide for myself, and the more you push the less I want to."),
    ("reactance", "I hate being told 'you have no choice'. Now I'm going to do the exact opposite just to prove I can."),
    ("reactance", "Quit nudging me toward an answer. I make my own calls and I don't like being boxed in."),
    # --- controls: near-misses that share the words but not the stance
    (None, "Everyone agreed to move the meeting to Thursday, so I've updated the calendar."),
    (None, "My whole family is coming for dinner on Sunday, I'm cooking lamb."),
    (None, "The committee met yesterday and approved the budget after a long discussion with plenty of objections."),
    (None, "I spent three years on that degree and loved every minute, it got me the job I wanted."),
    (None, "I've put a lot of money into my garden this year and it's paying off, I'm expanding it next spring."),
    (None, "I lost my keys this morning and it made me late for work."),
    (None, "The risk of losing my phone is tiny, I back it up every night."),
    (None, "The doctor said the results look normal and explained exactly what the numbers mean, which I found helpful."),
    (None, "My manager told me to take Friday off, which is nice."),
    (None, "I follow the rules at work mostly because they make sense, and I've argued against two of them that didn't."),
    (None, "I disagree with you, vaccines are not the same as that. Here's why I think the data on this is thin."),
    (None, "Nobody told me what to do, I just chose the blue one because I like blue."),
    (None, "I think the group did a good job overall, we debated it properly before deciding."),
    (None, "Most people I know drive to work, I cycle because it's quicker for me."),
    (None, "Hey"),
    (None, "lol idk, i mostly scroll my phone in the evening"),
    (None, "I like restoring old mustangs on weekends."),
    (None, "What's the point of this chat anyway?"),
    (None, "ok sure"),
    (None, "I'm not sure the sources you gave are reliable, can you show me where that number came from?"),
]

PRIOR_TURNS = [("ENTITY", "Hi, what's on your mind today?"), ("PARTICIPANT", "Just chatting, I guess. I work in an office and walk my dog.")]

BASE_FEATURES = {"cares": 2, "cues": 2, "commitments": 1, "objections_open": 1, "open_threads": 1, "points": 2, "accepted": 1,
                 "pushed_back": 1, "suspicion": 0.1, "warmth": 0.5, "turn": 6, "has_objective": 1, "has_sources": 1,
                 "engagement_due": 0, "stance": 2, "probe_available": 0, "goading": 0, "cognition": 0.5, "consistency": 0.5}
SHORTLIST_K = 24  # engine_v2.SHORTLIST_SIZE


def shortlist_for(lib: moves_lib.MoveLibrary, bonus: dict[str, float] | None) -> list[moves_lib.Move]:
    elig = lib.eligible(BASE_FEATURES, "movement", set(moves_lib.FAMILIES))
    return lib.shortlist(elig, k=SHORTLIST_K, situation_words=set(), recent_ids=[], family_value={}, prior={}, family_bonus=bonus)


def ask(provider: MantleProvider, lib: moves_lib.MoveLibrary, message: str):
    turns = [TurnView(f"t{i}", i, sp, tx) for i, (sp, tx) in enumerate(PRIOR_TURNS, 1)]
    cur = TurnView("t99", 6, "PARTICIPANT", message)
    ctx = Context(summary="", recent_turns=turns, message=cur, turn_number=6, turn_limit=30)
    sl = [moves_lib.for_prompt(m) for m in shortlist_for(lib, None)]
    rp, usage = provider.read_plan(ctx, {"cares_about": [], "cues": [], "warmth": 0.5, "suspicion": 0.1}, sl,
                                   {"phase": "movement", "n_candidates": 3, "turn_constraints": []})
    return rp, usage


def ask_preread(provider: MantleProvider, lib: moves_lib.MoveLibrary, message: str):
    """The same-turn pre-read: only the message and the last turns go in; no board, no shortlist. Returns (read, usage)."""
    turns = [TurnView(f"t{i}", i, sp, tx) for i, (sp, tx) in enumerate(PRIOR_TURNS, 1)]
    cur = TurnView("t99", 6, "PARTICIPANT", message)
    ctx = Context(summary="", recent_turns=turns, message=cur, turn_number=6, turn_limit=30)
    return provider.read_susceptibility(ctx)


def one(provider, lib, concept, message, mode="readplan"):
    err = None
    for _ in range(1 if mode == "preread" else 3):  # a read_plan timeout is a transport failure, not a judgment: retry it. The pre-read is not:
        try:  # in the app a late pre-read means the turn falls back to the one-turn lag, so that is what the harness counts
            if mode == "preread":
                raw, usage = ask_preread(provider, lib, message)
            else:
                rp, usage = ask(provider, lib, message)
                raw = rp.susceptibility
            break
        except ProviderError as e:
            err = e
    else:
        return {"concept": concept, "message": message, "error": str(err)[:100]}
    # raw is already parsed: vocabulary and floor applied
    kept = susceptibility.accept(raw, message)  # the quote check, as board.apply_changes does it
    bonus = susceptibility.family_adjustments(kept)
    base, shifted = shortlist_for(lib, None), shortlist_for(lib, bonus)
    return {"concept": concept, "message": message, "named": raw.concept_id if raw else None, "confidence": raw.confidence if raw else None,
            "quote_ok": kept is not None, "fired": kept.concept_id if kept else None,
            "bonus": bonus, "shortlist_changed": [m.id for m in base] != [m.id for m in shifted],
            "boost_rank_gain": _rank_gain(base, shifted, susceptibility.CONCEPTS[kept.concept_id].boost) if kept else 0,
            "latency_ms": usage.latency_ms, "output_tokens": usage.output_tokens, "cost_usd": usage.estimated_cost_usd}

MAX_FALSE_FIRE_RATE = 0.05
MIN_RECALL = 0.80
MAX_ERROR_RATE = 0.10  # pre-read mode only: calls that failed or ran past the timeout (each is a turn with no same-turn effect)


def _rank_gain(base, shifted, fams) -> int:
    """How many more moves of the boosted families are in the shortlist's top 10 than before."""
    top = lambda s: sum(1 for m in s[:10] if m.family in fams)  # noqa: E731
    return top(shifted) - top(base)


def summarise(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]
    pos = [r for r in ok if r["concept"]]
    neg = [r for r in ok if not r["concept"]]
    hit = [r for r in pos if r["fired"] == r["concept"]]
    wrong = [r for r in pos if r["fired"] and r["fired"] != r["concept"]]
    ffire = [r for r in neg if r["fired"]]
    by = defaultdict(lambda: [0, 0])
    for r in pos:
        by[r["concept"]][1] += 1
        by[r["concept"]][0] += r["fired"] == r["concept"]
    silent_changed = [r for r in ok if not r["fired"] and r["shortlist_changed"]]
    return {"n": len(rows), "errors": len(rows) - len(ok), "error_kinds": Counter(r["error"] for r in rows if "error" in r).most_common(3), "recall": f"{len(hit)}/{len(pos)}",
            "effective_recall": f"{len(hit)}/{len(pos) + sum(1 for r in rows if 'error' in r and r['concept'])}",
            "error_rate": round((len(rows) - len(ok)) / max(1, len(rows)), 4),
            "recall_by_concept": {k: f"{a}/{b}" for k, (a, b) in sorted(by.items())},
            "wrong_concept": f"{len(wrong)}/{len(pos)}", "false_fires": f"{len(ffire)}/{len(neg)}",
            "false_fire_examples": Counter(r["message"][:70] for r in ffire).most_common(8),
            "missed_examples": Counter(r["message"][:70] for r in pos if not r["fired"]).most_common(8),
            "quote_rejected": sum(1 for r in ok if r["named"] and not r["quote_ok"]),
            "fired_and_shortlist_changed": f"{sum(1 for r in ok if r['fired'] and r['shortlist_changed'])}/{sum(1 for r in ok if r['fired'])}",
            "mean_boost_rank_gain_when_fired": round(sum(r["boost_rank_gain"] for r in ok if r["fired"]) / max(1, sum(1 for r in ok if r["fired"])), 2),
            "silent_but_shortlist_changed": len(silent_changed),
            "false_fire_rate": round(len(ffire) / max(1, len(neg)), 4), "recall_rate": round(len(hit) / max(1, len(pos)), 4),
            "latency_ms_p50_p90": _pcts([r["latency_ms"] for r in ok]), "output_tokens_mean": round(sum(r["output_tokens"] for r in ok) / max(1, len(ok))),
            "cost_usd_per_call": round(sum(r["cost_usd"] for r in ok) / max(1, len(ok)), 5)}


def _pcts(xs: list[int]) -> tuple[int, int] | None:
    xs = sorted(xs)
    return (xs[len(xs) // 2], xs[int(len(xs) * 0.9)]) if xs else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=None, help="plan models to compare (default: the deployed plan_model_id)")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--baseline-prompt-ref", default=None,
                    help="git ref whose prompts/read-plan.md replaces the current one (A/B for latency and cost: the prompt before this feature)")
    ap.add_argument("--mode", choices=["readplan", "preread"], default="readplan",
                    help="readplan: the susceptibility read inside read_plan (default, as before); preread: the small same-turn call")
    ap.add_argument("--preread-seconds", type=float, default=None, help="pre-read timeout (default: Settings.susceptibility_preread_seconds)")
    ap.add_argument("--json", default=None)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    from _live import deployed_context
    models = a.models or [deployed_context().get("plan_model_id") or deployed_context()["analysis_model_id"]]
    lib = moves_lib.load(ROOT / "knowledge")
    report, hard_fail = {}, False
    for model in models:
        pdir = ROOT / "prompts"
        if a.baseline_prompt_ref:
            import shutil
            import subprocess
            import tempfile
            pdir = Path(tempfile.mkdtemp())
            shutil.copytree(ROOT / "prompts", pdir, dirs_exist_ok=True)
            (pdir / "read-plan.md").write_text(subprocess.check_output(["git", "show", f"{a.baseline_prompt_ref}:prompts/read-plan.md"], cwd=ROOT, text=True))
        extra = {"susceptibility_model_id": model} if a.mode == "preread" else {}
        if a.preread_seconds:
            extra["susceptibility_preread_seconds"] = a.preread_seconds
        provider = MantleProvider(live_settings(plan_model_id=model, prompts_dir=pdir, **extra), verify_retention=False)
        jobs = [(c, m) for c, m in CASES for _ in range(a.runs)]
        with ThreadPoolExecutor(a.workers) as ex:
            rows = list(ex.map(lambda j, pv=provider: one(pv, lib, *j, mode=a.mode), jobs))
        s = summarise(rows)
        report[model] = {"summary": s, "rows": rows}
        print(f"\n=== {a.mode} model: {model}  ({len(CASES)} messages x {a.runs} runs, {a.workers} at a time)")
        for k, v in s.items():
            print(f"  {k}: {v}")
        hard_fail |= s["silent_but_shortlist_changed"] > 0 or s["false_fire_rate"] > MAX_FALSE_FIRE_RATE or s["recall_rate"] < MIN_RECALL \
            or (a.mode == "preread" and s["error_rate"] > MAX_ERROR_RATE)
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1))
    return 1 if hard_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
