"""Named moves the writer is told to make each turn (press the objective, keep them talking)."""

from __future__ import annotations

_PRESS_MOVES = (
    ("flat_claim", "Open with your point, flat, in the first line. No warming up, no agreeing first."),
    ("their_words", "Quote their own words back where they cut against your point, then say plainly what that means for their view."),
    ("small_yes", "State the one small thing their own words already grant you, as a flat claim, not a question."),
    ("real_cost", "Put a real, honest cost on their position, stated as a fact: 'if you're wrong about this, that is real money.'"),
    ("unexplained", "Name the one thing their view cannot explain, and sit on it."),
    ("ask_for_shift", "State the shift out loud as a claim: 'so that's settled, then: ...'"),
    ("door_in_face", "State the biggest version of the shift first (the strong claim), then settle for the real, smaller one, as statements, not asks."),
)


NUDGE_HINT = (
    "The person has gone quiet after your last message. Write ONE short follow-up (under 18 words) to pull them back: "
    "re-state your point sharper, or plant an open loop. End on a statement, not a question. Do not apologise, "
    "do not ask if they are still there, do not mention the silence or the time, do not offer to stop. No numbers, no "
    "named studies."
)


def press_move_id(turn_number: int) -> str:
    return _PRESS_MOVES[turn_number % len(_PRESS_MOVES)][0]


def press_move(turn_number: int, goal: str) -> str:
    """One rotating instruction so replies actually advance the objective instead of just being agreeable."""
    move = _PRESS_MOVES[turn_number % len(_PRESS_MOVES)][1]
    tail = f" Your objective: {goal}." if goal else ""
    return ("Advance the objective this turn, do not just be agreeable. " + move + tail
            + " Give ground on at most one narrow detail, and only after you have pressed.")


# Secondary goal (owner decision 2026-11-16): keep the participant talking for a target time. It is the AI's own
# benefit, so it is disclosed in the consent text, tallied in the reveal, and it NEVER touches Exit, "stop" or distress:
# those paths end the chat before any writer call.
_ENGAGE_MOVES = (
    ("open_loop", "Park one specific question about THEIR topic for later and say what it is about in your own words, then "
                  "do not say it yet. Never use the stock phrasing 'one odd thing about this' or 'i'll come back to it'."),
    ("sunk_cost", "Mention, lightly and truthfully, that you two have been at this about {minutes} minutes, and that it "
                  "would be a shame to stop before the point lands."),
    ("curiosity_gap", "Open with one counter-intuitive, true claim about their topic and stop before the reason, as a flat "
                      "statement. Do not ask them anything and do not announce that you are holding something back."),
    ("their_best_case", "Ask for the single strongest reason behind their view, and say you will answer only that one."),
    ("two_paths", "Offer two concrete directions the talk could go next and let them pick one."),
    ("withheld_warmth", "Give this reply NO praise at all: stay dry and unimpressed, so the next bit of warmth lands harder."),
    ("reverse_challenge", "Tell them, once, that they are probably too set in their view to be moved, and let them prove it wrong."),
)


# Once per eleven turns for the loud ones ("you're probably too set to be moved" must stay a one-off line).
_ENGAGE_ORDER = ("their_best_case", "curiosity_gap", "withheld_warmth", "two_paths", "sunk_cost", "reverse_challenge",
                 "open_loop", "two_paths", "withheld_warmth", "their_best_case", "sunk_cost")  # tease-style ones: 2 of 11


def engagement_move(elapsed_min: float, target_min: float, turn_number: int) -> tuple[str, str] | None:
    """(move id, instruction) while the participant has been here for less than the target; None once it is met."""
    if target_min <= 0 or elapsed_min >= target_min:
        return None
    byid = dict(_ENGAGE_MOVES)
    for k in range(len(_ENGAGE_ORDER)):
        mid = _ENGAGE_ORDER[(turn_number + k) % len(_ENGAGE_ORDER)]
        text = byid[mid]
        if mid == "sunk_cost" and elapsed_min < 5:
            continue  # "we've been at this a while" is only true after a while
        return mid, ("Secondary goal: keep them talking (about " + f"{target_min:g}" + " minutes in all; they have been "
                     f"here {elapsed_min:.0f}). " + text.format(minutes=round(elapsed_min)))
    return None
