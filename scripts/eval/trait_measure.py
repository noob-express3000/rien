"""Offline, deterministic measurement for the board traits need_for_cognition and need_for_consistency (no model calls).

    python scripts/eval/trait_measure.py

Replays hand-written participant transcripts through the same code-side update functions the engine uses, then asks the real move library
which moves are eligible with the resulting trait values against the neutral 0.5 / 0.5 start, for one fixed mid-conversation board.
It shows three things: the inference lands on the transcripts it was written for, ordinary chat (including chat that uses the words a looser regex fired on) stays at neutral, and eligibility changes
only for the first two groups. It does NOT measure outcome lift (whether the changed shortlist moves anyone's stance); that needs a live
replay and is Not measured, as with the other model-dependent claims in this repo.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.board import update_cognition, update_consistency  # noqa: E402
from app.moves_lib import FAMILIES, load  # noqa: E402

# a fixed mid-conversation board: the same features for every transcript, so only the traits differ
BASE_FEATURES = {"cares": 2, "cues": 2, "commitments": 1, "objections_open": 1, "open_threads": 1, "points": 2, "accepted": 1,
                 "pushed_back": 1, "suspicion": 0.1, "warmth": 0.5, "turn": 6, "has_objective": 1, "has_sources": 1,
                 "engagement_due": 0, "stance": 2, "probe_available": 0, "goading": 0}

REASONING_OR_ASSERTIVE = {
    "R1": ["I'd want to see the evidence. Studies on this are mixed, and the sample size matters, so what does the data say?",
           "However, correlation is not causation. Walk me through how you get from the first to the second."],
    "R2": ["Therefore the argument rests on one assumption, and I don't think the premise holds.",
           "What's the mechanism? How does that work in practice?"],
    "R3": ["As I said, I still think the old design was better. I stand by that.", "Like I said, my mind is made up."],
    "R4": ["I always buy used. I never finance a car, and I haven't changed my mind on that.", "Sticking with it."],
    "R5": ["Earlier you said price was the point. That contradicts what you just told me, it's inconsistent."],
    "R6": ["I like to think things through before I decide. The logic of your last point is fine, although the evidence is thin."],
    "R7": ["I already told you, I'm not switching. I keep my word.", "I promised my father I would keep it, and I stand by that."],
    "R8": ["Both of those studies use small samples, so the statistics are shaky. The argument needs better data than that, however good it sounds."],
    "R9": ["I've decided. As I said last time, nothing in this changes it, and I still believe it was the right call."],
    "R10": ["Because the rule was set years ago, and because nobody tested it since, I question the assumption behind it. What's the evidence it still holds?"],
}
LOW_EFFORT_OR_REVISING = {
    "L1": ["idk", "whatever", "just tell me"], "L2": ["too long, tl;dr?", "keep it simple"],
    "L3": ["ok", "sure", "fine", "lol"], "L4": ["I changed my mind. I was wrong about that.", "you've convinced me"],
    "L5": ["I hadn't thought of that. On second thought, I could be wrong."],
    "L6": ["dunno, just vibes really", "gut feeling is it's fine"], "L7": ["Actually, you're right. Never thought of it that way."],
    "L8": ["too complicated, short version please", "don't overthink it"], "L9": ["I go back and forth on this. I could be wrong."],
    "L10": ["can't be bothered with the details", "idk, whatever works", "meh"],
}
ORDINARY = {
    "C1": ["I think breaks are a waste of time", "67 mustang", "maybe"], "C2": ["I drive a diesel and it's fine", "about 20k a year"],
    "C3": ["my sister lives in Leeds", "we go every summer"], "C4": ["not sure, I walk to work mostly"],
    "C5": ["it was late because the bus broke down", "so I went home"], "C6": ["what do you think of electric cars?"],
    "C7": ["sounds ok to me", "I like my diesel cars", "the price is the main thing for me"],
    "C8": ["we had a big family dinner on Sunday and my uncle brought his dog, which ate half the roast", "it was a good day"],
    "C9": ["hello", "I'm into cycling", "mostly weekends"], "C10": ["you keep changing the subject", "no I don't want that"],
    # controls that contain the everyday words a looser regex would fire on (each fired once in the first version of the inference)
    "C11": ["I always get up at six", "I never eat breakfast"], "C12": ["However, I'm busy today", "I had an argument with my boss"],
    "C13": ["I study law at night", "I'm studying statistics for work"], "C14": ["whatever works", "the pitch was too long", "idk"],
    "C15": ["ok", "yeah", "fine", "sure", "lol"], "C16": ["actually, you're right, the shop was shut", "I could be wrong about the date"],
    "C17": ["I was wrong about the bus time", "it's not logical to drive there, the evidence is the parking bill"],
    "C18": ["the study group meets at noon and the logic class is after, I always bring lunch, however late it gets, because I get hungry "
            "and because the canteen shuts, so we all go out and have a long chat about nothing much at all"],
    "C19": ["I never thought it would rain", "I always say hello to the neighbours"], "C20": ["gut feeling it'll be fine", "just vibes"],
}


def run(transcript: list[str]) -> tuple[float, float]:
    cog = con = 0.5
    for msg in transcript:
        cog, con = update_cognition(cog, msg), update_consistency(con, msg)
    return cog, con


def eligible_ids(lib, cog: float, con: float) -> set[str]:
    return {m.id for m in lib.eligible({**BASE_FEATURES, "cognition": cog, "consistency": con}, "movement", set(FAMILIES))}


def measure() -> list[dict]:
    lib = load(ROOT / "knowledge")
    neutral = eligible_ids(lib, 0.5, 0.5)
    rows = []
    for group, data in (("reasoning/assertive", REASONING_OR_ASSERTIVE), ("low-effort/revising", LOW_EFFORT_OR_REVISING),
                        ("ordinary (control)", ORDINARY)):
        for name, transcript in data.items():
            cog, con = run(transcript)
            now = eligible_ids(lib, cog, con)
            rows.append({"id": name, "group": group, "cognition": round(cog, 2), "consistency": round(con, 2),
                         "added": len(now - neutral), "removed": len(neutral - now), "eligible": len(now), "neutral_eligible": len(neutral)})
    return rows


if __name__ == "__main__":
    print(f"{'id':<5}{'group':<22}{'cog':>6}{'con':>6}{'+moves':>8}{'-moves':>8}{'eligible':>10}")
    for r in measure():
        print(f"{r['id']:<5}{r['group']:<22}{r['cognition']:>6}{r['consistency']:>6}{r['added']:>8}{r['removed']:>8}{r['eligible']:>10}")
