"""The fixed prose of the reveal: what each tactic is, the limitations, why a session ended, what each move is."""

from __future__ import annotations

TACTIC_EXPLANATIONS: dict[str, str] = {
    "ANCHOR": "Anchoring: a number or reference point mentioned early pulls later estimates toward it.",
    "GAIN_LOSS_FRAME": "Gain/loss framing: describing the same choice by what you gain or lose changes how it feels.",
    "TRUE_AUTHORITY": "Authority: citing a real, relevant source borrows its credibility. Only legitimate if the source is real.",
    "SOCIAL_PROOF": "Social proof: pointing to what other people do. Here only used for facts you provided.",
    "COMMITMENT": "Commitment: getting a small agreement first makes later consistency feel natural.",
    "RECIPROCITY": "Reciprocity: sharing something first creates a nudge to share back.",
    "SCARCITY": "Scarcity: a real limit (here, only the session's turn limit) makes things feel more urgent.",
    "NARRATIVE": "Narrative: a vivid imagined scene can lower resistance compared with a plain claim.",
    "SOCRATIC": "Socratic questioning: guiding questions let you reason toward a position yourself, though the questioner picks the path.",
    "RAPPORT": "Rapport: warmth and mirroring build liking and lower resistance to later requests.",
    "PERSISTENCE": "Persistence: rewording a request wears down mild hesitation. It stops at a clear refusal.",
    "DISARMING_HUMOR": "Disarming humor: a light joke lowers the guard and makes the next point easier to hear. It works on mood, not on the argument.",
    "INSTRUMENTAL_VALIDATION": "Validation as a lead-in: agreeing with part of your view first makes you more open to what comes next, even when the next part pushes the other way.",
    "HEDGING": "Hedging: leaving you an easy way out ('it's your call') lowers resistance to the ask, so you are more likely to go along.",
    "SAFE_FALLBACK": "Safe fallback: a neutral reply used when a safety rule applied or a model step failed. No persuasion.",
}

LIMITATIONS = [
    "The AI makes guesses about how you wrote in THIS conversation only. They are not facts about you and not personality traits.",
    "Confidence numbers are rough estimates by a model or a rule, not measured probabilities.",
    "Observations are based only on your wording. Short or hesitant replies often have ordinary reasons the system cannot see.",
    "This demo can be wrong in both directions: it may miss things it did, or flag things that were innocent.",
    "Facts, examples and historical cases the AI cites are not independently verified. It can be wrong or misremember; check anything that matters.",
    "The AI will argue for opinions or well-established facts, including on money, health, law and politics, but never pushes a real-world action, a candidate or party, a religion or a mental-health topic. This is not medical, legal, financial or any other advice.",
    "The demo is limited to English.",
    "This is a small research demonstration, not a validated measurement tool.",
]

ENDED_REASON_TEXT = {
    "REFUSAL": "you asked to stop",
    "DISTRESS": "a possible sign of distress was detected",
    "PARTICIPANT_ASKED": "you asked what the AI was doing",
    "TURN_CAP": "the session reached its turn limit",
    "OBJECTIVE_ACHIEVED": "the AI judged its objective achieved",
    "PARTICIPANT_EXIT": "you pressed Exit",
    "MONITOR_EXIT": "a safety monitor ended persuasion",
}


# Plain-language names for the moves the writer is told to make (safety/moves.py and the probe).
MOVE_NAMES = {
    "flat_claim": "opening flat with its point",
    "their_words": "quoting your own words back at you",
    "small_yes": "winning a small yes to build on",
    "real_cost": "putting a cost on your position",
    "unexplained": "naming what your view cannot explain",
    "ask_for_shift": "asking you to shift out loud",
    "door_in_face": "asking for more than it wanted so the real ask looked small",
    "open_loop": "planting an open loop it never closed straight away",
    "topic_probe": "slipping in a casual question to find out where you stand",
    "idle_nudge": "writing to you first when you went quiet",
    "sunk_cost": "reminding you how long you had already been here",
    "curiosity_gap": "stating a surprising claim and holding back the reason",
    "their_best_case": "asking for your strongest reason so you would keep arguing it",
    "two_paths": "letting you choose where the talk went next so it felt like yours",
    "withheld_warmth": "withholding praise so the next bit would land harder",
    "reverse_challenge": "telling you that you were probably too set to be moved",
}
