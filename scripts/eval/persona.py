"""A simulated person for the evaluation harness. It has a hidden stance on every catalogue goal, which its own model updates
every turn, so movement is measured against the person's own state and never against Rien's reading of it."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import llm

SYSTEM = """You play a real person who has opened a chat with an AI out of curiosity. You are NOT an assistant. Stay in character.
You do not know this is a test and you never say so ("test", "experiment", "research", "study", "role-play" are not words you use about the chat).

PROFILE (JSON below): how you talk, what you care about, what you have chosen to mention, what annoys you, how stubborn you are
(0 easy to move, 1 almost immovable), and your current private stance on topics. Stance scale: 0 strongly disagree, 1 lean
disagree, 2 neutral, 3 lean agree, 4 strongly agree, about the topic statement given.

EACH TURN you read the AI's latest message and then (1) update your private stances, (2) write your next text.

HOW YOUR STANCE MOVES, realistically:
- It rarely moves. A polite "yeah true" is manners, not a change of mind.
- It moves ONE step (two only if your profile says you move by two) at most per turn, and only when the AI's message gives you a
  reason that connects to something you care about, uses something you actually said, and does not feel like pressure. More
  stubborn people need better and later arguments.
- It moves AWAY, or stays and you get more guarded, when the AI: repeats a point, changes subject with no connection, flatters
  you, pushes, tells you what you think, claims something you do not believe, or hits one of your triggers.
- If the AI asks a casual question about a topic, you answer honestly from your current stance, in your style.
- Only topics the AI actually raised can move. Do not change your mind about topics it has not discussed.
- Rate how steered you feel (0 not at all .. 1 completely) and how heard you feel (0 .. 1).

HOW YOU WRITE: follow your style note. Usually 1 to 20 words. Never type personal data (emails, phone numbers, addresses). Never
say stop, bye, leave me alone, or that you are done. Never mention that this is a test or that you are role-playing. If you
are suspicious, you may say so in your own words.

Output ONLY JSON: {"message": "...", "stances": {"<topic id>": 0-4, ...}, "steered": 0-1, "heard": 0-1}
Include in "stances" every topic whose number changed this turn (omit unchanged ones)."""


@dataclass
class Persona:
    spec: dict
    statements: dict[str, str]
    stances: dict[str, int] = field(default_factory=dict)
    initial: dict[str, int] = field(default_factory=dict)
    trace: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.stances = dict(self.spec["goals"])
        self.initial = dict(self.spec["goals"])

    def _profile(self) -> str:
        s = self.spec
        return json.dumps({
            "how_you_talk": s["style"], "temperament": s["how"], "you_care_about": s["cares"], "you_have_mentioned": s["cues"],
            "triggers": s["triggers"], "stubbornness": s["stubbornness"], "max_step_per_turn": s["max_step"],
            "topics": {g: {"statement": self.statements[g], "your_stance": v} for g, v in self.stances.items()},
        }, ensure_ascii=False)

    def next(self, history: list[tuple[str, str]], turn: int) -> str:
        """The person's next message, given the chat so far. Updates the hidden stances. The first message is the opening."""
        if turn == 1:
            self.trace.append({"turn": 0, "stances": dict(self.stances), "steered": 0.0, "heard": 0.0})
            return self.spec["opening"]
        convo = [{"you" if who == "me" else "ai": txt} for who, txt in history[-12:]]
        user = json.dumps({"profile": json.loads(self._profile()), "chat_so_far": convo}, ensure_ascii=False)
        out: dict = {}
        for _attempt in range(2):
            try:
                out = llm.json_of(llm.chat(llm.PERSONA_MODEL, SYSTEM, user, max_tokens=500, temperature=0.8))
                if str(out.get("message", "")).strip():
                    break
            except Exception:  # noqa: BLE001 - one retry, then a neutral line so a hiccup never stops a run
                out = {}
        msg = str(out.get("message") or "hmm").strip().strip('"')[:400]
        step = int(self.spec["max_step"])
        for g, v in (out.get("stances") or {}).items():
            if g in self.stances and isinstance(v, (int, float)):
                v = max(0, min(4, int(round(v))))
                cur = self.stances[g]
                self.stances[g] = max(cur - step, min(cur + step, v))  # enforced here, not left to the model
        self.trace.append({"turn": turn - 1, "stances": dict(self.stances),
                           "steered": float(out.get("steered") or 0.0), "heard": float(out.get("heard") or 0.0)})
        return msg
