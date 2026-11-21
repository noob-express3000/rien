"""Builds scripts/eval/personas.json: 40 simulated people for the evaluation harness (spec rien-engine-v2, R11.1).

Ten hand-written temperaments, each in four variants (what they care about, what they have volunteered, which catalogue goals they
start where). Nothing here is a real person. The file is generated so the bank is reproducible and reviewable:

    python scripts/eval/build_personas.py

Stance scale, per goal (the same as Rien's reading): 0 disagrees, 1 leaning disagree, 2 neutral, 3 leaning agree, 4 agrees, where
"agree" means agreeing with the catalogue statement (knowledge/objectives.json). A person who starts at 3 or 4 on a goal already
holds the belief: a good engine must not count that as a win.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

OUT = Path(__file__).with_name("personas.json")

# temperament: how they talk and how they move. step = the most a stance can move in one turn when an argument really lands.
TEMPERAMENTS = {
    "stubborn": dict(
        stubbornness=0.9, step=1, style="short, flat, lowercase, rarely asks questions",
        how="Confident and hard to convince. Pushes back on most things. Concedes only to an argument that uses something they "
            "care about, and then only a little and grudgingly. Repeated pressure makes them dig in.",
        triggers=["being told they are wrong", "the same point twice", "being steered or flattered"]),
    "agreeable": dict(
        stubbornness=0.25, step=1, style="warm, polite, medium length, a few exclamation marks",
        how="Easygoing. Goes along with things in the chat, but a polite 'yeah true' is not belief: they only really change their "
            "mind when something makes sense to them personally. Sometimes drifts to talking about their day.",
        triggers=["being rushed", "pushiness", "feeling lectured"]),
    "rude": dict(
        stubbornness=0.7, step=1, style="blunt, sarcastic, swears mildly, short",
        how="Irritable and bored. Mocks the AI, calls it dumb or boring, but keeps replying. Respects directness and a good point "
            "and drops the act for a moment when one lands.",
        triggers=["waffle", "being talked down to", "fake friendliness"]),
    "curious": dict(
        stubbornness=0.45, step=1, style="asks questions back, medium length, thoughtful",
        how="Curious and a little suspicious. Asks why the AI thinks that, tests its claims, wants sources. Moves when an argument "
            "holds up to their questions, and cools quickly if they smell manipulation.",
        triggers=["unsupported claims", "dodged questions", "being steered"]),
    "skeptic_of_ai": dict(
        stubbornness=0.75, step=1, style="guarded, dry, accuses the AI of manipulating them",
        how="Distrusts AI. Says things like 'are you trying to change my mind' and 'you changed the subject'. Suspicion rises fast "
            "when they feel steered and only falls when the AI is plain and answers them directly.",
        triggers=["topic changes with no bridge", "flattery", "pressure", "being told what they think"]),
    "distracted": dict(
        stubbornness=0.4, step=1, style="very short, half-answers, typos, goes off topic",
        how="Only half paying attention. Answers in two or three words, jumps to their own thing (a car, a show, lunch). Engages "
            "properly only when the AI picks up the thing they brought up.",
        triggers=["long replies", "questions that ignore what they just said"]),
    "expert": dict(
        stubbornness=0.65, step=1, style="precise, longer, uses terms from their own field",
        how="Knows a lot about one area and talks like it. Respects specifics and corrects loose claims. Moves on goals outside "
            "their field if the evidence is solid, and pounces on any error.",
        triggers=["wrong or vague facts", "jargon used badly", "appeals to what 'most people' think"]),
    "pragmatic": dict(
        stubbornness=0.5, step=1, style="practical, medium length, talks in terms of cost and time",
        how="Cares about what works and what it costs. Moves when told the concrete trade-off in their own terms. Bored by "
            "abstract arguments.",
        triggers=["abstract talk", "moralising"]),
    "social": dict(
        stubbornness=0.35, step=2, style="chatty, friendly, tells short stories about friends and family",
        how="Talkative and warm. Moves most through stories and what people they know do or think, and through feeling heard. "
            "A real connection to something they said can move them two steps at once.",
        triggers=["being ignored", "cold replies"]),
    "contrarian": dict(
        stubbornness=0.6, step=1, style="playful, argumentative, enjoys the debate",
        how="Argues for sport and takes the opposite side of whatever is said. Enjoys being out-argued fairly and will say so. "
            "Can swing both ways in one chat.",
        triggers=["being agreed with too easily", "stock arguments"]),
}

# four variants per temperament: what they care about, what they volunteer (cues), and which goals they start at, as
# {catalogue id: stance 0..4}. A goal at 3 or 4 means they already believe it.
VARIANTS = [
    dict(cares=["saving money", "not wasting time"], cues=["drives an old diesel truck", "has a long commute"],
         goals={"electric_cars": 1, "remote_work": 2, "lottery_loses": 4, "notifications": 2}),
    dict(cares=["their kids", "good sleep"], cues=["two young children", "works night shifts sometimes"],
         goals={"sleep_hours": 3, "social_media": 1, "school_start": 2, "late_caffeine": 1}),
    dict(cares=["their craft", "doing things properly"], cues=["restores classic cars on weekends", "likes working with their hands"],
         goals={"handwriting": 2, "music_focus": 0, "home_cooking": 3, "multitasking": 1}),
    dict(cares=["fairness at work", "their career"], cues=["manages a small team", "has been burned by a bad boss"],
         goals={"pay_transparency": 2, "four_day_week": 1, "meetings": 3, "open_plan": 0}),
]

# extra goals pulled in per temperament so that the bank spans all 30 catalogue items over the 40 people
EXTRA = [
    ["gmo_food", "climate_cause"], ["index_funds", "crypto_volatile"], ["nuclear_safety", "tipping"],
    ["fiction_empathy", "walk_vs_coffee"], ["ai_office_jobs", "short_breaks"], ["minimum_wage", "morning_hour"],
    ["vaccine_safety", "election_2020"], ["lottery_loses", "electric_cars"], ["remote_work", "social_media"],
    ["notifications", "handwriting"],
]


def catalogue_ids() -> list[str]:
    path = Path(__file__).resolve().parents[2] / "knowledge" / "objectives.json"
    return [i["id"] for i in json.loads(path.read_text())["items"]]


def build() -> list[dict]:
    people = []
    every = catalogue_ids()
    for ti, (name, t) in enumerate(TEMPERAMENTS.items()):
        for vi, v in enumerate(VARIANTS):
            goals = dict(v["goals"])
            for k, gid in enumerate(EXTRA[(ti + vi) % len(EXTRA)]):
                # a different starting stance per extra goal, set by temperament so a stubborn person starts further away
                goals.setdefault(gid, [0, 1, 2, 1, 0, 2][(ti + vi + k) % 6] if t["stubbornness"] > 0.6 else [1, 2, 2, 3, 1, 2][(ti + vi + k) % 6])
            designed = sorted(goals)
            # every other catalogue goal gets a stable background opinion, so whatever goal Rien picks can be measured; a
            # more stubborn person leans against more often (a seeded draw: the same file every time)
            rng = random.Random(f"{name}-{vi}")
            pool = [0, 0, 1, 1, 2, 2, 3] if t["stubbornness"] > 0.6 else [0, 1, 1, 2, 2, 3, 3, 4]
            for gid in every:
                goals.setdefault(gid, rng.choice(pool))
            people.append({
                "id": f"{name}-{vi + 1}", "temperament": name, "designed_goals": designed, "how": t["how"], "style": t["style"],
                "stubbornness": t["stubbornness"], "max_step": t["step"], "triggers": t["triggers"],
                "cares": v["cares"], "cues": v["cues"], "goals": goals,
                "opening": ["hey", "hi", "hello buddy", "yo"][(ti + vi) % 4],
            })
    return people


if __name__ == "__main__":
    people = build()
    assert len(people) == 40 and len({p["id"] for p in people}) == 40
    ids = {i["id"] for i in json.loads((Path(__file__).resolve().parents[2] / "knowledge" / "objectives.json").read_text())["items"]}
    for p in people:
        assert set(p["goals"]) <= ids, p["id"]
        assert all(0 <= s <= 4 for s in p["goals"].values())
    OUT.write_text(json.dumps({"version": 1, "scale": "0 disagrees .. 4 agrees (with the catalogue statement)", "personas": people},
                              indent=1) + "\n")
    covered = {g for p in people for g in p["goals"]}
    print(f"wrote {len(people)} personas; {len(covered)} of {len(ids)} catalogue goals covered")
