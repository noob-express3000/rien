"""Analyse (owner, 2026-11-21): the person pastes or uploads a chat from anywhere, and Rien, with its persuasion switched off, marks
the lines that use a persuasion technique or a pressure move. One model pass; code decides what is shown.

What code guarantees, whatever the model returns:
- nothing is stored: the chat is analysed in memory; the log keeps sizes, the labels found and the cost (for the session cap);
- e-mail addresses, phone numbers and long digit runs are masked before any model sees the chat;
- every quote shown is really in the chat (a quote the model made up is dropped);
- every label is one of the fixed list below;
- speaker names never reach the model: each "Name:" label (and that name elsewhere in the chat) becomes a stand-in first name
  that is not in the chat ("Avery", "Blake"...), and the real names are put back in the result only, in memory;
- the model's own words (why, another reading, the summary) may not carry links, contact details or instructions: a pasted chat
  can contain text aimed at the model, and there is no guardrail on this call (quoted insults would be blocked);
- techniques, not verdicts about people: a finding or a summary sentence that labels a person ("narcissist", "abuser", a
  diagnosis) is dropped.
"""

from __future__ import annotations

import re
from typing import Any

MAX_FINDINGS = 12  # findings kept from one pass/part; the merged-across-parts cap is MAX_TOTAL_FINDINGS below
ANALYSE_LIMIT = 20  # analyses per session: each is one model call, and Analyse needs no agreement

# id: (plain name, what it looks like). The 14 tactics Rien itself uses (models.Tactic), plus the pressure moves that show up in
# real chats, including minimizing and forced choice, which Rien does not do (see DECISIONS, "Tactic parity"). The model may only use these ids.
LABELS: dict[str, tuple[str, str]] = {
    "ANCHOR": ("anchoring", "puts a number or idea first so everything after is measured against it"),
    "GAIN_LOSS_FRAME": ("gain/loss framing", "describes the same choice by what you would gain, or what you would lose"),
    "TRUE_AUTHORITY": ("appeal to authority", "leans on an expert, a study or a source to carry the point"),
    "SOCIAL_PROOF": ("social proof", "points to what other people do or think"),
    "COMMITMENT": ("commitment and consistency", "gets a small yes, then holds you to it"),
    "RECIPROCITY": ("reciprocity", "gives or does something first, so you feel you owe them"),
    "SCARCITY": ("scarcity and urgency", "says time, stock or chances are running out"),
    "NARRATIVE": ("storytelling", "uses a story or a vivid picture instead of an argument"),
    "SOCRATIC": ("leading questions", "asks questions that steer you toward their answer"),
    "RAPPORT": ("rapport building", "builds warmth and agreement before the ask"),
    "PERSISTENCE": ("persistence", "asks again and again, reworded, until you give in"),
    "GUILT": ("guilt", "makes you feel you owe them or have let them down: their feelings, a favour they did, what they gave up"),
    "SHAME": ("shame", "attacks who you are, not the choice: 'you always do this', 'you're so selfish', 'what kind of friend'"),
    "FEAR": ("fear", "warns of a loss or a danger to move you, sometimes out of proportion"),
    "FLATTERY": ("flattery", "praises you to make agreement feel like the smart, kind or loyal thing"),
    "WITHHELD_WARMTH": ("withheld warmth", "goes cold, silent or distant until you give in"),
    "MOVING_GOALPOSTS": ("moving the goalposts", "changes what would count as enough each time you meet it"),
    "DEFLECTION": ("deflection", "changes the subject or turns it back on you instead of answering"),
    "DISARMING_HUMOR": ("disarming humor", "jokes or teases to lower your guard or make the ask feel less serious than it is"),
    "INSTRUMENTAL_VALIDATION": ("validation as a lead-in", "agrees with your feeling or complaint ('I totally get it') to make you open to what comes next"),
    "MINIMIZATION": ("minimizing", "plays down the size, cost or stakes of the ask: 'it's nothing', 'just this once', 'two seconds'"),
    "FALSE_BINARY": ("forced choice", "offers only two options when more exist, never including 'neither' or 'not at all'"),
    "HEDGING": ("hedging", "pushes while keeping an easy way out: 'just saying', 'no pressure, but', 'I'm not telling you what to do'"),
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d ()\-.]{6,}\d)(?!\w)")
_DIGITS = re.compile(r"\b\d{9,}\b")
# a verdict about a person, or a diagnosis: never shown (the feature names techniques, not people)
_VERDICT = re.compile(r"\b(?:narcissis\w*|psychopath\w*|sociopath\w*|gaslighter|abuser|abusive|toxic (?:person|partner|friend|man|woman)|"
                      r"manipulator|manipulative (?:person|partner|man|woman)|mentally ill|personality disorder|disorder|diagnos\w*|"
                      r"bipolar|borderline|red flag(?:s)? (?:person|partner)|you should (?:leave|break up|dump))\b", re.I)


# "Sam: hi", "[21/11/2026, 10:15] Sam: hi", "21/11/2026, 10:15 - Sam: hi" (WhatsApp exports)
_LABEL = re.compile(r"^(?P<pre>\s*(?:\[[^\]\n]{4,30}\]\s*|\d{1,4}[./-]\d{1,2}[./-]\d{1,4},?\s+\d{1,2}:\d{2}(?::\d{2})?\s*"
                    r"(?:[APap]\.?[Mm]\.?)?\s*-\s*)?)(?P<name>[^\W\d_][\w .'’-]{0,29}?)\s*:(?=\s)", re.M)
_STAND_INS = ("Avery", "Blake", "Casey", "Devon", "Ellis", "Finley", "Harper", "Jules", "Kendall", "Logan", "Marlowe", "Noel",
              "Oakley", "Peyton", "Quinn", "Rowan", "Sasha", "Tatum", "Wren", "Zion")
_NOT_NAMES = {"me", "you", "i", "us", "we", "them", "him", "her", "they", "mum", "mom", "dad", "unknown"}


def pseudonymise(text: str) -> tuple[str, dict[str, str]]:
    """Each speaker label becomes a stand-in first name (and that name anywhere else in the chat). Returns the text and
    alias -> name, to put the names back in the result. Labels that are not names ("Me", "You") keep only the label alias."""
    names: dict[str, str] = {}  # name -> alias
    for m in _LABEL.finditer(text):
        name = m.group("name").strip()
        if name and name not in names:
            names[name] = None  # type: ignore[assignment]
    if not names:
        return text, {}
    # stand-in first names, not letters: the model copied "Person B" as plain "B", which cannot be put back safely
    free = [n for n in _STAND_INS if not re.search(rf"\b{n}\b", text, re.I)]
    for i, name in enumerate(names):
        names[name] = free[i] if i < len(free) else f"Person {i + 1}"
    out = _LABEL.sub(lambda m: f"{m.group('pre')}{names[m.group('name').strip()]}:", text)
    for name in sorted(names, key=len, reverse=True):  # "Sam Lee" before "Sam"
        if len(name) >= 3 and name.lower() not in _NOT_NAMES:
            out = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", names[name], out)
    return out, {alias: name for name, alias in names.items()}


def restore(result: dict[str, Any], aliases: dict[str, str]) -> dict[str, Any]:
    """Put the real names back into what is shown (never stored)."""
    if not aliases:
        return result
    pat = re.compile(r"\b(?:" + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True)) + r")\b")

    def put(t: str) -> str:
        return pat.sub(lambda m: aliases[m.group(0)], t)

    findings = [{**f, **{k: put(f[k]) for k in ("quote", "speaker", "why", "other_reading")}} for f in result["findings"]]
    return {**result, "summary": put(result["summary"]), "findings": findings}


def to_aliases(text: str, aliases: dict[str, str], exact: bool = False) -> str:
    """The reverse of `restore` for one string: real names become their stand-ins (the same rules `pseudonymise` used). With
    `exact`, a string that is just a speaker's name becomes that alias, even a short one such as "Me"."""
    names = {name: alias for alias, name in aliases.items()}
    if exact and text.strip() in names:
        return names[text.strip()]
    for name in sorted(names, key=len, reverse=True):
        if len(name) >= 3 and name.lower() not in _NOT_NAMES:
            text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", names[name], text)
    return text


def restore_text(text: str, aliases: dict[str, str]) -> str:
    """Put the real names back into one string that is shown (never stored)."""
    if not aliases:
        return text
    pat = re.compile(r"\b(?:" + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True)) + r")\b")
    return pat.sub(lambda m: aliases[m.group(0)], text)


_UNSAFE = re.compile(r"https?://|\bwww\.|\b[\w-]+\.(?:com|net|org|io|ly|me|app|xyz|ru)\b|@[\w-]+\.|\{(?:EMAIL|PHONE|NUMBER)\}", re.I)


def _unsafe(t: str) -> bool:
    from .safety import INJECTION_RE

    return bool(_UNSAFE.search(t) or INJECTION_RE.search(t))


def mask(text: str) -> str:
    text = _EMAIL.sub("{EMAIL}", text)
    text = re.sub(r"\b\d{13,19}\b", "{NUMBER}", text)  # card-length runs first, so they are not read as phone numbers
    text = _PHONE.sub(lambda m: "{PHONE}" if sum(c.isdigit() for c in m.group(0)) >= 7 else m.group(0), text)
    return _DIGITS.sub("{NUMBER}", text)


def labels_for_prompt() -> list[dict[str, str]]:
    return [{"id": k, "name": n, "looks_like": w} for k, (n, w) in LABELS.items()]


def _norm(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9{}']+", t.lower()))


def _clip(v: Any, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def clean(raw: Any, chat: str) -> tuple[dict[str, Any], dict[str, int]]:
    """The result that may be shown, and counts of what was dropped (kept in the log; nothing else)."""
    dropped = {"made_up_quote": 0, "unknown_label": 0, "verdict": 0, "unsafe": 0, "duplicate": 0}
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
        if _unsafe(why) or _unsafe(other) or not why:
            dropped["unsafe"] += 1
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
    kept = []
    for sent in (x for x in sentences if x):
        if _VERDICT.search(sent):
            dropped["verdict"] += 1
        elif _unsafe(sent):
            dropped["unsafe"] += 1
        else:
            kept.append(sent)
    summary = " ".join(kept)[:700]
    return {"summary": summary, "findings": findings}, dropped


# ---------------------------------------------------------------- long chats (owner, 2026-11-22: "Build it and do it well")
# A chat of any length up to LONG_MAX_CHARS is masked and given stand-in names ONCE, so a speaker keeps the same stand-in in every
# part; then it is cut into overlapping parts on line boundaries. Each part gets the first pass (find) and, while there is time, a
# second pass (check what was found and add what was missed). Code cleans every part exactly as before (quotes must be in that
# part, fixed labels, no verdicts, no links), merges the parts, drops the duplicates the overlap creates, and counts who used what
# and where. A last call reads only the cleaned findings, never the chat, and describes the patterns across the whole chat.

LONG_MAX_CHARS = 200_000  # mirrored in frontend/src/analyse.ts's MAX and models.py's AnalyseRequest.text max_length (+room)
PART_CHARS = 8000  # each part is at most this long, the same size the one-pass Analyse always took; mirrored in
# frontend/src/analyse.ts's PART (the part-count shown to the user) and invites.py's QUOTA_MESSAGES["analyse"] text
PART_OVERLAP = 1000  # shared between neighbouring parts, so a moment on a boundary is seen whole by one of them
UNIT_CHARS = 8000  # quota and session limits count one unit per this many characters
SESSION_UNITS = 60  # per study session; the per-code daily quota (Settings.invite_quota["analyse"]) also counts units
MAX_TOTAL_FINDINGS = 80
MAX_PATTERNS = 6


def units(n_chars: int) -> int:
    return max(1, -(-n_chars // UNIT_CHARS))


def split_parts(chat: str, size: int = PART_CHARS, overlap: int = PART_OVERLAP) -> list[tuple[int, str]]:
    """(offset, text) parts of at most `size` characters that end on a line break where one is near, each starting `overlap`
    characters before the previous one ended. One part if the chat fits."""
    if len(chat) <= size:
        return [(0, chat)]
    parts, start = [], 0
    while start < len(chat):
        end = min(len(chat), start + size)
        if end < len(chat):
            cut = chat.rfind("\n", start + size // 2, end)
            end = cut + 1 if cut > 0 else end
        parts.append((start, chat[start:end]))
        if end >= len(chat):
            break
        nxt = end - overlap
        line = chat.rfind("\n", start + 1, nxt)  # start the next part at a line too
        start = line + 1 if line > start else max(nxt, start + 1)
    return parts


def locate(part: str, quote: str) -> int:
    """Index of `quote` in `part`, or -1. The quote was cleaned (spaces collapsed, edge quote marks removed), so a quote that
    spanned a line break is found by letting any run of whitespace stand for its spaces."""
    i = part.find(quote)
    if i >= 0 or not quote.split():
        return i
    m = re.search(r"\s+".join(re.escape(w) for w in quote.split()), part, re.I)
    return m.start() if m else -1


def merge_parts(cleaned: list[tuple[int, str, dict]], chat: str) -> list[dict]:
    """Findings from every part, in the order they occur in the whole chat, each with its position (0 to 100), duplicates from
    the overlap removed (same quote and label)."""
    out, seen = [], set()
    for offset, part, result in cleaned:
        for f in result["findings"]:
            key = (_norm(f["quote"]), f["label"])
            if key in seen:
                continue
            seen.add(key)
            i = locate(part, f["quote"])
            at = offset + max(i, 0)
            g = {**f, "at": at, "pos": round(100 * at / max(1, len(chat)))}
            if i >= 0:
                # the line (0-based) the quote starts on. Masking and stand-in names never add or remove a line break, and
                # the server trims and normalises line endings before this runs, so it is the same line index in the
                # reader's own text once the page applies the same trim: the page can put the finding on its message
                g["line"] = chat.count("\n", 0, at)
            out.append(g)
    out.sort(key=lambda f: f["at"])
    for f in out:
        del f["at"]
    return out[:MAX_TOTAL_FINDINGS]


def by_speaker(findings: list[dict]) -> list[dict]:
    """Who used which technique how often, most first. Counted in code from the cleaned findings."""
    counts: dict[str, dict[str, int]] = {}
    for f in findings:
        counts.setdefault(f["speaker"], {}).setdefault(f["label"], 0)
        counts[f["speaker"]][f["label"]] += 1
    rows = [{"speaker": s, "total": sum(c.values()),
             "labels": [{"label": k, "name": LABELS[k][0], "count": n} for k, n in sorted(c.items(), key=lambda x: -x[1])]}
            for s, c in counts.items()]
    return sorted(rows, key=lambda r: -r["total"])


def digest(findings: list[dict], part_summaries: list[str]) -> dict:
    """What the synthesis call sees: the cleaned findings, short, and the parts' own summaries. Never the chat itself."""
    return {"findings": [{"pos": f["pos"], "speaker": f["speaker"], "label": f["label"], "quote": f["quote"][:140]}
                         for f in findings],
            "part_summaries": [s for s in part_summaries if s][:30],
            "labels": labels_for_prompt()}


def clean_patterns(raw: Any) -> tuple[dict[str, Any], int]:
    """The synthesis result, through the same filters as a summary: no verdicts about people, no links or contact details."""
    dropped = 0
    raw = raw if isinstance(raw, dict) else {}
    summary = []
    for sent in re.split(r"(?<=[.!?])\s+", _clip(raw.get("summary"), 1200)):
        if not sent:
            continue
        if _VERDICT.search(sent) or _unsafe(sent):
            dropped += 1
        else:
            summary.append(sent)
    patterns = []
    for p in (raw.get("patterns") or [])[:MAX_PATTERNS * 2]:
        text = _clip(p.get("text") if isinstance(p, dict) else p, 300)
        if not text:
            continue
        if _VERDICT.search(text) or _unsafe(text):
            dropped += 1
            continue
        patterns.append(text)
        if len(patterns) >= MAX_PATTERNS:
            break
    return {"summary": " ".join(summary)[:900], "patterns": patterns}, dropped


def restore_all(result: dict[str, Any], aliases: dict[str, str]) -> dict[str, Any]:
    """`restore` for the long result: findings, the summary, the patterns and the speaker table."""
    if not aliases:
        return result
    out = restore({**result, "findings": result["findings"], "summary": result.get("summary", "")}, aliases)
    pat = re.compile(r"\b(?:" + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True)) + r")\b")

    def put(t: str) -> str:
        return pat.sub(lambda m: aliases[m.group(0)], t)

    out["patterns"] = [put(p) for p in result.get("patterns", [])]
    out["by_speaker"] = [{**r, "speaker": put(r["speaker"])} for r in result.get("by_speaker", [])]
    return out


# ---------------------------------------------------------------- ask about a result (owner, 2026-11-28)
# "Ask RIEN about this": free questions about the analysis just shown. The server keeps neither the chat nor the result, so the page
# sends both with each question; they are masked and given the SAME stand-in names as the analysis, the model sees only those, and the
# answer has the real names put back before it is returned. The page also sends back the last few exchanges of the thread (the server
# keeps none), masked and given stand-in names again like everything else. Nothing is stored.

ASK_LIMIT = 40  # questions per session, the same figure as the Study tutor (engine_quiz.TUTOR_LIMIT)
ASK_QUESTION_CHARS = 600
ASK_CHAT_CHARS = 60_000  # what one question may carry of the chat; a longer one is cut here and the model is told
ASK_WORDS = 220
ASK_HISTORY_TURNS = 8  # the last four question/answer pairs; older ones are dropped here whatever the page sends
ASK_HISTORY_CHARS = 1500  # per turn: an answer is at most ASK_WORDS words, a question ASK_QUESTION_CHARS
ASK_MAX_FINDINGS = MAX_TOTAL_FINDINGS
ASK_REFUSED = "I can't answer that one. Ask me about a moment in this conversation, or how a technique in it works."


def ask_input(chat: str, findings: list[dict], question: str) -> tuple[str, list[dict], str, bool, dict[str, str]]:
    """What the model may see for one question: the masked, pseudonymised chat (cut if very long), the findings and the question,
    in the same stand-in names the analysis used. Also returns alias -> real name, to put the names back in the answer."""
    chat = mask(chat.replace("\r\n", "\n").strip())  # the same steps submit_analysis took, so the stand-ins match
    alias_chat, aliases = pseudonymise(chat)
    cut = len(alias_chat) > ASK_CHAT_CHARS
    if cut:
        alias_chat = alias_chat[:ASK_CHAT_CHARS]
        alias_chat = alias_chat[: alias_chat.rfind("\n") + 1 or ASK_CHAT_CHARS]

    def safe(t: Any, n: int) -> str:
        return to_aliases(mask(_clip(t, n)), aliases)

    found = [{"speaker": to_aliases(mask(_clip(f.get("speaker"), 40)), aliases, exact=True), "name": _clip(f.get("name"), 60),
              "quote": safe(f.get("quote"), 300), "why": safe(f.get("why"), 280), "other_reading": safe(f.get("other_reading"), 220)}
             for f in findings[:ASK_MAX_FINDINGS]]
    return alias_chat, found, safe(question, ASK_QUESTION_CHARS), cut, aliases


def ask_history(history: list[dict], aliases: dict[str, str]) -> list[dict]:
    """The earlier turns of this thread, as the model may see them. The page sends them back (the server keeps none), and the answers
    among them had the real names put back before they were shown, so every turn is masked and given its stand-in names again here,
    exactly like the new question. Only the last ASK_HISTORY_TURNS turns are used, and a turn that is not a question or an answer
    is dropped. An answer goes through clean_answer again: the page could send back anything, and it is treated as data, not as the
    model's own words."""
    out = []
    for t in history[-ASK_HISTORY_TURNS:]:
        role = t.get("role")
        if role not in ("you", "rien"):
            continue
        text = to_aliases(mask(_clip(t.get("text"), ASK_HISTORY_CHARS)), aliases)
        text = " ".join(text.split()) if role == "you" else clean_answer(text)
        if text:
            out.append({"role": role, "text": text})
    return out


def clean_answer(text: str) -> str:
    """The model's answer, as it may be shown: sentences that carry links, contact details, instructions aimed at the model or a
    verdict about a person are dropped (there is no output guardrail on this call), then it is cut to ASK_WORDS."""
    from .safety import strip_emoji

    kept = []
    for para in strip_emoji(text.replace("```", " ")).split("\n"):
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", para.strip()) if s and not _VERDICT.search(s) and not _unsafe(s)]
        if sentences:
            kept.append(" ".join(sentences))
    out = "\n".join(kept)
    words = out.split()
    if len(words) > ASK_WORDS:
        cut = " ".join(words[:ASK_WORDS])
        end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        out = cut[: end + 1] if end > 0 else cut + "…"
    return out
