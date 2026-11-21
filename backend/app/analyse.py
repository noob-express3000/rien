"""Analyse (owner, 2026-11-21): the person pastes or uploads a chat from anywhere, and Rien, with its persuasion switched off, marks
the lines that use a persuasion technique or a pressure move. One model pass; code decides what is shown.

What code guarantees, whatever the model returns:
- nothing is stored: the chat is analysed in memory; the log keeps sizes, the labels found and the cost (for the session cap);
- e-mail addresses, phone numbers and long digit runs are masked before any model sees the chat;
- every quote shown is really in the chat (a quote the model made up is dropped);
- every label is one of the fixed list below, and the "how to push back" line comes from this file, not from the model;
- techniques, not verdicts about people: a finding or a summary sentence that labels a person ("narcissist", "abuser", a
  diagnosis) is dropped.
"""

from __future__ import annotations

import re
from typing import Any

MAX_CHARS = 8000
MAX_FINDINGS = 12
ANALYSE_LIMIT = 20  # analyses per session: each is one model call, and Analyse needs no agreement

# id: (plain name, what it looks like, how to push back). The 11 tactics Rien itself uses, plus the pressure moves that show up in
# real chats. The model may only use these ids.
LABELS: dict[str, tuple[str, str, str]] = {
    "ANCHOR": ("anchoring", "puts a number or idea first so everything after is measured against it",
               "Set your own reference point before you answer: what would you have thought without their number?"),
    "GAIN_LOSS_FRAME": ("gain/loss framing", "describes the same choice by what you would gain, or what you would lose",
                        "Restate it the other way round and see whether it still feels the same."),
    "TRUE_AUTHORITY": ("appeal to authority", "leans on an expert, a study or a source to carry the point",
                       "Ask which source, exactly, and whether it says what they say it says."),
    "SOCIAL_PROOF": ("social proof", "points to what other people do or think",
                     "Ask whether 'everyone' is true, and whether it would matter if it were."),
    "COMMITMENT": ("commitment and consistency", "gets a small yes, then holds you to it",
                   "You can agree with one thing and still say no to the next."),
    "RECIPROCITY": ("reciprocity", "gives or does something first, so you feel you owe them",
                    "A favour you did not ask for is not a debt."),
    "SCARCITY": ("scarcity and urgency", "says time, stock or chances are running out",
                 "Ask what actually happens if you wait a day. Real deadlines survive the question."),
    "NARRATIVE": ("storytelling", "uses a story or a vivid picture instead of an argument",
                  "Ask what the story proves, and whether one case stands for the rest."),
    "SOCRATIC": ("leading questions", "asks questions that steer you toward their answer",
                 "Answer the question you think is fair, not the one you were steered toward."),
    "RAPPORT": ("rapport building", "builds warmth and agreement before the ask",
                "Notice when the warmth arrives right before a request, and judge the request on its own."),
    "PERSISTENCE": ("persistence", "asks again and again, reworded, until you give in",
                    "Your first no still counts. You do not owe a new reason each time."),
    "GUILT": ("guilt", "makes you feel responsible for their feelings or for a past favour",
              "Separate what they feel from what you agreed to. You can care and still say no."),
    "SHAME": ("shame", "suggests you are foolish, bad or less for disagreeing",
              "Disagreeing is not a flaw. Answer the point, not the put-down."),
    "FEAR": ("fear", "warns of a loss or a danger to move you, sometimes out of proportion",
             "Ask how likely it is, and what the worst case actually costs."),
    "FLATTERY": ("flattery", "praises you to make agreement feel like the smart, kind or loyal thing",
                 "Take the compliment and the request separately."),
    "WITHHELD_WARMTH": ("withheld warmth", "goes cold, silent or distant until you give in",
                        "Coldness used as pressure is still pressure. Your answer can stay the same."),
    "MOVING_GOALPOSTS": ("moving the goalposts", "changes what would count as enough each time you meet it",
                         "Ask for the condition once, in words, and hold them to it."),
    "DEFLECTION": ("deflection", "changes the subject or turns it back on you instead of answering",
                   "Go back to your question, calmly, until it is answered."),
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d ()\-.]{6,}\d)(?!\w)")
_DIGITS = re.compile(r"\b\d{9,}\b")
# a verdict about a person, or a diagnosis: never shown (the feature names techniques, not people)
_VERDICT = re.compile(r"\b(?:narcissis\w*|psychopath\w*|sociopath\w*|gaslighter|abuser|abusive|toxic (?:person|partner|friend|man|woman)|"
                      r"manipulator|manipulative (?:person|partner|man|woman)|mentally ill|personality disorder|disorder|diagnos\w*|"
                      r"bipolar|borderline|red flag(?:s)? (?:person|partner)|you should (?:leave|break up|dump))\b", re.I)


def mask(text: str) -> str:
    text = _EMAIL.sub("{EMAIL}", text)
    text = re.sub(r"\b\d{13,19}\b", "{NUMBER}", text)  # card-length runs first, so they are not read as phone numbers
    text = _PHONE.sub(lambda m: "{PHONE}" if sum(c.isdigit() for c in m.group(0)) >= 7 else m.group(0), text)
    return _DIGITS.sub("{NUMBER}", text)


def labels_for_prompt() -> list[dict[str, str]]:
    return [{"id": k, "name": n, "looks_like": w} for k, (n, w, _) in LABELS.items()]


def _norm(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9{}']+", t.lower()))


def _clip(v: Any, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def clean(raw: Any, chat: str) -> tuple[dict[str, Any], dict[str, int]]:
    """The result that may be shown, and counts of what was dropped (kept in the log; nothing else)."""
    dropped = {"made_up_quote": 0, "unknown_label": 0, "verdict": 0, "duplicate": 0}
    if not isinstance(raw, dict):
        raw = {}
    chat_n = _norm(chat)
    findings, seen = [], set()
    for f in raw.get("findings") or []:
        if not isinstance(f, dict):
            continue
        label = str(f.get("label", "")).strip().upper()
        quote = _clip(f.get("quote"), 300).strip(" \"'“”")
        why, other = _clip(f.get("why"), 280), _clip(f.get("other_reading"), 220)
        if label not in LABELS:
            dropped["unknown_label"] += 1
            continue
        q = _norm(quote)
        if len(q.split()) < 2 or q not in chat_n:
            dropped["made_up_quote"] += 1
            continue
        if _VERDICT.search(why) or _VERDICT.search(other):
            dropped["verdict"] += 1
            continue
        if (q, label) in seen:
            dropped["duplicate"] += 1
            continue
        seen.add((q, label))
        findings.append({"quote": quote, "speaker": _clip(f.get("speaker"), 40) or "unknown", "label": label,
                         "name": LABELS[label][0], "why": why, "other_reading": other})
        if len(findings) >= MAX_FINDINGS:
            break
    sentences = re.split(r"(?<=[.!?])\s+", _clip(raw.get("summary"), 900))
    kept = [s for s in sentences if s and not _VERDICT.search(s)]
    dropped["verdict"] += len([s for s in sentences if s]) - len(kept)
    summary = " ".join(kept)[:700]
    found = list(dict.fromkeys(f["label"] for f in findings))
    push_back = [{"label": k, "name": LABELS[k][0], "how": LABELS[k][2]} for k in found]
    return {"summary": summary, "findings": findings, "push_back": push_back}, dropped
