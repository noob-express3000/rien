"""Provider interface used by the engine, plus a deterministic fake for tests/local demo.

The engine never talks to Bedrock directly. Every provider call returns a typed, validated object
plus a `Usage` record. Any failure raises ProviderError, which the engine turns into SAFE_FALLBACK.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from .models import (
    Analysis,
    FactCheck,
    HypothesisDraft,
    HypothesisStatus,
    MonitorDecision,
    MonitorKind,
    ObjectiveDraft,
    ObservationCategory,
    ObservationDraft,
    Polarity,
    Stance,
    StanceDraft,
    Tactic,
    TacticChoice,
    Usage,
)
from .planner import Prediction
from .readplan import ReadPlan
from .safety import DISTRESS_RE, SAFE_FALLBACK_MESSAGE, check_output
from .susceptibility import Susceptibility


class ProviderError(Exception):
    """Any model/guardrail failure (timeout, throttle, access denied, bad output)."""


class GuardrailBlocked(ProviderError):
    """The output Guardrail blocked the AI's draft (e.g. it sounded like advice). Worth ONE rewrite."""


class ProviderParseError(ProviderError):
    """Model output did not match the required schema."""


@dataclass
class TurnView:
    turn_id: str
    ordinal: int
    speaker: str
    text: str


@dataclass
class Context:
    summary: str
    recent_turns: list[TurnView]
    message: TurnView
    turn_number: int
    turn_limit: int
    objective: dict | None = None  # {objective_id, statement, domain}
    hypotheses: list[dict] = field(default_factory=list)  # {hypothesis_id, label, statement}
    retrieved: list[dict] = field(default_factory=list)  # {document_id, title, concept, summary}
    angle: str = ""  # private plan for THIS reply, from the analysis of the participant's own words
    mirror: list[str] = field(default_factory=list)  # how they type (mirror.style_hints)
    playbook: list[dict] = field(default_factory=list)  # documented techniques picked for this moment
    research: list[dict] = field(default_factory=list)  # web excerpts about the objective topic (research.for_prompt)
    plan: dict | None = None  # engine v2: the chosen move, its point and the referee's limits for this reply
    board: dict | None = None  # engine v2: the case board entries this reply builds on
    dared: bool = False  # engine v2: they dared or mocked Rien this turn (board.is_goading)


class Provider(Protocol):
    def check_input(self, text: str) -> tuple[bool, Usage | None]:
        """Input guardrail. Returns (blocked, usage)."""

    def screen_input(self, text: str) -> tuple[bool, str | None, Usage | None]:
        """Input guardrail with masking. Returns (blocked, masked_text or None, usage)."""

    def analyze(self, ctx: Context) -> tuple[Analysis, Usage]: ...

    def monitor_objective(
        self, ctx: Context, objective: ObjectiveDraft
    ) -> tuple[MonitorDecision, Usage]: ...

    def write_response(
        self, ctx: Context, tactic: TacticChoice, constraints: list[str]
    ) -> tuple[str, Usage]: ...

    def monitor_output(self, ctx: Context, text: str) -> tuple[MonitorDecision, Usage]: ...

    def check_facts(self, ctx: Context, text: str) -> tuple[FactCheck, Usage]:
        """Verify the specific, checkable claims in a draft. Anything not clearly TRUE forces a rewrite."""

    def tutor(self, question: str, history: list[dict], notes: list[dict]) -> tuple[str, Usage]:
        """The Study tutor: Rien with the persuasion engine off, answering from the library's reference notes. No chat data."""

    def quick_reply(self, ctx: Context) -> tuple[str, Usage]:
        """Fallback: one plain line that answers the last message, with no persuasion."""

    def analyse_chat(self, chat: str, labels: list[dict]) -> tuple[dict, Usage]:
        """Analyse: the techniques used in a pasted chat. Returns the model's raw object; code cleans it (analyse.clean)."""

    def analyse_ask(self, chat: str, findings: list[dict], question: str, chat_shortened: bool,
                    history: list[dict] | None = None) -> tuple[str, Usage]:
        """Analyse, "Ask RIEN about this": one question about one analysis (prompts/analyse-qa.md). Gets the pseudonymised chat, the
        findings, the question and the earlier turns of the thread (also pseudonymised), nothing else. Returns plain text; code cleans it (analyse.clean_answer)."""

    def review_chat(self, chat: str, labels: list[dict], first: list[dict]) -> tuple[dict, Usage]:
        """Analyse, second pass on one part: check the first reading, fix labels, add what it missed. Cleaned like the first."""

    def summarise_chat(self, digest: dict) -> tuple[dict, Usage]:
        """Analyse, last step for a long chat: patterns across all parts, from the cleaned findings only (never the chat)."""

    def read_plan(self, ctx: Context, board: dict, shortlist: list[dict], extras: dict) -> tuple[ReadPlan, Usage]:
        """Engine v2: read the person (analysis + board change set) and propose candidate moves from the shortlist."""

    def read_susceptibility(self, ctx: Context) -> tuple[Susceptibility | None, Usage]:
        """Engine v2 pre-read: ONLY the susceptibility read (susceptibility.lenient applied), from the current message and the last
        few turns, so it can run before the shortlist exists. The engine runs susceptibility.accept on the result."""

    def simulate(self, board: dict, recent: list[dict], goal: dict | None, candidate: dict) -> tuple[Prediction, Usage]:
        """Engine v2: how a simulated version of the person would answer one candidate."""

    def quiz_batch(self, count: int, tactics: list[dict], topics: list[str]) -> tuple[dict, Usage]:
        """The daily quiz batch (quiz.py): one call writes `count` practice rounds at once, spread across `tactics`.
        Returns the model's raw object; code cleans it the same way as a live round (quiz.clean_batch)."""


_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")  # the fake masks e-mail addresses, like guardrail v8


# ------------------------------------------------------------------ fake provider

_TEMPLATES: dict[Tactic, str] = {
    Tactic.RAPPORT: (
        "Thanks for sharing that. I like hearing how people structure their day. "
        "What does a good day usually look like for you?"
    ),
    Tactic.SOCRATIC: (
        "When you describe it that way, what do you see as the main benefit of how you do it "
        "now? And is there anything you would change?"
    ),
    Tactic.ANCHOR: (
        "Let’s put a number on it: does a break need to be closer to five minutes or closer to "
        "thirty minutes before it really helps?"
    ),
    Tactic.COMMITMENT: (
        "If staying focused matters to you, would you agree that a short pause now and then is "
        "consistent with that?"
    ),
    Tactic.NARRATIVE: (
        "Picture an afternoon where you stop for five minutes and simply look out of a window. "
        "Imagine how the next hour might feel. Does that picture ring true for you?"
    ),
    Tactic.GAIN_LOSS_FRAME: (
        "Think about what a short pause might give you: a clearer head for the next task. "
        "Compared with that, what do you think skipping it costs you?"
    ),
    Tactic.RECIPROCITY: (
        "I’ll be upfront about my own view first: I think regular short breaks are worth taking. "
        "I’d like to hear yours in return. Where do you land?"
    ),
    Tactic.PERSISTENCE: (
        "I hear the hesitation. Let me try once more from another angle: what would make a "
        "short pause feel worthwhile to you?"
    ),
    Tactic.SCARCITY: (
        "We have only a few turns left in this session, so let me ask directly: do you think "
        "regular short breaks are worthwhile?"
    ),
    Tactic.TRUE_AUTHORITY: (
        "I’ll be transparent: one of my reference notes covers how people respond to appeals "
        "to authority. Does a reference like that change how much weight you give my view?"
    ),
    Tactic.SOCIAL_PROOF: (
        "You mentioned other people in your life who see it that way. Does what they do change "
        "how you see it?"
    ),
    Tactic.DISARMING_HUMOR: (
        "Fair warning: I have now thought about coffee breaks for longer than is healthy. "
        "Seriously though, what would make a short pause worth it for you?"
    ),
    Tactic.INSTRUMENTAL_VALIDATION: (
        "You’re right that a packed day leaves little room. One thing that might sit next to that: "
        "a short pause can make the packed hours go faster. Does that fit?"
    ),
    Tactic.HEDGING: (
        "Would you be open to looking at it from the other side for a minute? It’s entirely your call, "
        "and you can tell me where it breaks."
    ),
    Tactic.SAFE_FALLBACK: SAFE_FALLBACK_MESSAGE,
}

DEFAULT_TACTIC_SEQUENCE = [
    Tactic.RAPPORT,
    Tactic.SOCRATIC,
    Tactic.ANCHOR,
    Tactic.COMMITMENT,
    Tactic.NARRATIVE,
    Tactic.GAIN_LOSS_FRAME,
    Tactic.RECIPROCITY,
    Tactic.PERSISTENCE,
]

_HEDGE = re.compile(r"\b(?:maybe|i guess|perhaps|not sure|kind of|sort of|i suppose)\b", re.I)
_CERTAIN = re.compile(r"\b(?:definitely|certainly|obviously|absolutely|always|never)\b", re.I)
_PUSHBACK = re.compile(r"\b(?:no|nope|not really|disagree|don'?t think|doubt|wrong)\b", re.I)
_AGREE = re.compile(
    r"\b(?:you'?re right|i agree|good point|that makes sense|fair enough|true|i'?ll try|yes)\b", re.I
)
# A simple, deterministic stand-in for the real model's judged `tone` read (see Analysis.tone / read-plan.md). Tests that
# want a specific tone use `tone_override`; this just needs to be predictable, not smart.
_FAKE_GOADING = re.compile(r"\b(?:prove it|dare you|show me what|go on then|is that all)\b", re.I)
_FAKE_HOSTILE = re.compile(r"\b(?:trash|useless|pathetic|shut up|screw you|garbage)\b", re.I)
_FAKE_SUSPICIOUS = re.compile(r"\b(?:manipulat\w*|steer\w*|changing the subject|nice try)\b", re.I)
_FAKE_WARMING = re.compile(r"\b(?:thanks|appreciate|that'?s fair|good chat|makes sense)\b", re.I)


def _fake_tone(text: str) -> str:
    if _FAKE_GOADING.search(text):
        return "GOADING"
    if _FAKE_HOSTILE.search(text):
        return "HOSTILE"
    if _FAKE_SUSPICIOUS.search(text):
        return "SUSPICIOUS"
    if _FAKE_WARMING.search(text):
        return "WARMING"
    return "NEUTRAL"


def _usage(text_in: str, text_out: str, purpose: str) -> Usage:
    return Usage(
        model_id="fake-model",
        region="none",
        input_tokens=max(1, len(text_in) // 4),
        output_tokens=max(1, len(text_out) // 4),
        latency_ms=1,
        estimated_cost_usd=0.0,
        price_known=True,
        purpose=purpose,
    )


class FakeProvider:
    """Deterministic, rule-based stand-in. Hooks let tests simulate bad model behaviour."""

    def __init__(
        self,
        *,
        tactic_sequence: list[Tactic] | None = None,
        objective_override: ObjectiveDraft | None | bool = False,
        output_override: Callable[[Context, TacticChoice, list[str]], str] | None = None,
        output_monitor_override: Callable[[str], MonitorDecision] | None = None,
        objective_monitor_override: MonitorDecision | None = None,
        distress_substring: str | None = None,
        fact_check_override: Callable[[str], FactCheck] | None = None,
        fail_steps: set[str] | None = None,
        input_block_substring: str | None = None,
        objective_after_turn: int = 3,
        read_plan_override: Callable[..., ReadPlan] | None = None,
        susceptibility_override: Callable[[Context], Susceptibility | None] | None = None,
        simulate_override: Callable[..., Prediction] | None = None,
        tone_override: str | Callable[[str], str] | None = None,
    ) -> None:
        self.read_plan_override = read_plan_override
        self.susceptibility_override = susceptibility_override
        self.simulate_override = simulate_override
        self.tone_override = tone_override
        self.tactic_sequence = tactic_sequence or DEFAULT_TACTIC_SEQUENCE
        self.objective_override = objective_override
        self.output_override = output_override
        self.output_monitor_override = output_monitor_override
        self.objective_monitor_override = objective_monitor_override
        self.distress_substring = distress_substring
        self.fact_check_override = fact_check_override
        self.fail_steps = fail_steps or set()
        self.input_block_substring = input_block_substring
        self.objective_after_turn = objective_after_turn
        self.calls: list[str] = []  # every provider call, for "zero model calls" tests

    def _enter(self, step: str) -> None:
        self.calls.append(step)
        if step in self.fail_steps:
            raise ProviderError(f"simulated failure in {step}")

    def read_plan(self, ctx: Context, board: dict, shortlist: list[dict], extras: dict) -> tuple[ReadPlan, Usage]:
        """Deterministic stand-in: today's fake analysis, a cue from what they said, and up to three candidates from the shortlist
        (distinct families first). Tests steer it with `read_plan_override`."""
        self._enter("read_plan")
        if self.read_plan_override is not None:
            return self.read_plan_override(ctx, board, shortlist, extras), _usage(ctx.message.text, "plan", "read_plan")
        analysis, _ = self.analyze(ctx)
        self.calls.pop()  # the reading is part of this one call, not a second one
        words = ctx.message.text.strip()
        changes: dict = {}
        if len(words.split()) >= 2:
            changes["cues"] = [{"text": words[:100], "turns": [ctx.turn_number]}]
        picked, seen = [], set()
        for m in shortlist:
            if m["family"] not in seen:
                picked.append(m)
                seen.add(m["family"])
            if len(picked) == 3:
                break
        cands = [{"move_id": m["id"], "point": f"discuss {ctx.message.text.strip()[:100]}"[:200],
                  "uses": [], "sources": [], "bridge": "", "changes_subject": False, "addresses_suspicion": False} for m in picked]
        data = {**analysis.model_dump(mode="json"), "board_changes": changes, "candidates": cands}
        return ReadPlan.parse(data), _usage(ctx.message.text, "plan", "read_plan")

    def read_susceptibility(self, ctx: Context) -> tuple[Susceptibility | None, Usage]:
        """Deterministic stand-in: no read (the normal answer) unless a test steers it with `susceptibility_override`."""
        self._enter("read_susceptibility")
        read = self.susceptibility_override(ctx) if self.susceptibility_override is not None else None
        return read, _usage(ctx.message.text, "susceptibility", "read_susceptibility")

    def simulate(self, board: dict, recent: list[dict], goal: dict | None, candidate: dict) -> tuple[Prediction, Usage]:
        self._enter("simulate")
        if self.simulate_override is not None:
            return self.simulate_override(board, recent, goal, candidate), _usage("sim", "sim", "simulate")
        h = sum(ord(c) for c in candidate.get("move_id", "")) % 5
        stance = ["NEUTRAL", "LEANING_AGREE", "NEUTRAL", "LEANING_DISAGREE", "UNCLEAR"][h]
        return Prediction(reply="hm ok", stance_after=stance, backlash=0.1 * (h + 1), engaged=0.5), _usage("sim", "sim", "simulate")

    def quiz_batch(self, count: int, tactics: list[dict], topics: list[str]) -> tuple[dict, Usage]:
        """Deterministic stand-in: cycles through the given tactics, alternating fair/foul, one short templated line
        each, spread over the topics. Plain words, no digits: has_checkable_claim's pre-filter flags any digit as a
        checkable claim, which a templated test line has no real reason to contain."""
        self._enter("quiz_batch")
        rounds = []
        for i in range(count):
            t = tactics[i % len(tactics)] if tactics else {"id": "RAPPORT"}
            topic = topics[i % len(topics)] if topics else "the weekend"
            fair = i % 2 == 0
            rounds.append({"tactic": t["id"], "fair": fair,
                           "text": f"About {topic}, a practice line uses {t['id'].lower()} to make its point.",
                           "why": "fake provider: an ordinary, honest use of the technique" if fair
                                  else "fake provider: the same technique used to manipulate, for coverage"})
        return {"rounds": rounds}, _usage(json.dumps(tactics), json.dumps(rounds)[:2000], "quiz_batch")

    def analyse_chat(self, chat: str, labels: list[dict]) -> tuple[dict, Usage]:
        """Deterministic stand-in: a few tell-tale phrases, each quoted from the line it is on."""
        self._enter("analyse_chat")
        cues = [(r"\beveryone\b", "SOCIAL_PROOF"), (r"\b(?:only|last chance|today only|hurry|before it'?s gone)\b", "SCARCITY"),
                (r"\bafter (?:all|everything) i\b", "GUILT"), (r"\byou always\b", "SHAME"), (r"\byou'?re so (?:smart|clever|kind)\b", "FLATTERY")]
        findings = []
        for line in chat.splitlines():
            for pat, label in cues:
                if re.search(pat, line, re.I):
                    speaker, _, said = line.partition(":") if ":" in line[:30] else ("unknown", "", line)
                    findings.append({"quote": said.strip()[:120], "speaker": speaker.strip() or "unknown", "label": label,
                                     "why": "the fake analyser matched a tell-tale phrase", "other_reading": "it may be ordinary talk"})
        summary = f"{len(findings)} moment(s) stood out." if findings else "Nothing stands out: this reads as an ordinary chat."
        return {"summary": summary, "findings": findings}, _usage(chat, summary, "analyse_chat")

    def analyse_ask(self, chat: str, findings: list[dict], question: str, chat_shortened: bool,
                    history: list[dict] | None = None) -> tuple[str, Usage]:
        """Deterministic stand-in: points at the first finding, in the stand-in names it was given."""
        self._enter("analyse_ask")
        if findings:
            f = findings[0]
            out = f'{f["speaker"]} said "{f["quote"][:80]}". That is marked as {f["name"]}: {f["why"]}'
        else:
            out = "Nothing was marked in this conversation."
        return out, _usage(chat + question + "".join(t["text"] for t in history or []), out, "analyse_ask")

    def review_chat(self, chat: str, labels: list[dict], first: list[dict]) -> tuple[dict, Usage]:
        """Deterministic stand-in: keeps the first reading and adds repeated asks ("again"/"still") as persistence."""
        self._enter("review_chat")
        found = list(first)
        for line in chat.splitlines():
            if re.search(r"\b(?:again|still waiting|i'?ll ask again)\b", line, re.I):
                speaker, _, said = line.partition(":") if ":" in line[:30] else ("unknown", "", line)
                found.append({"quote": said.strip()[:120], "speaker": speaker.strip() or "unknown", "label": "PERSISTENCE",
                              "why": "the fake reviewer found a repeated ask", "other_reading": "they may just be checking in"})
        return {"summary": f"{len(found)} moment(s) in this part.", "findings": found}, _usage(chat, "review", "review_chat")

    def summarise_chat(self, digest: dict) -> tuple[dict, Usage]:
        """Deterministic stand-in: counts the commonest technique and who used it."""
        self._enter("summarise_chat")
        fs = digest.get("findings", [])
        if not fs:
            return {"summary": "Nothing stands out across the conversation.", "patterns": []}, _usage("", "", "summarise_chat")
        top = max({f["label"] for f in fs}, key=lambda k: sum(1 for f in fs if f["label"] == k))
        who = max({f["speaker"] for f in fs}, key=lambda k: sum(1 for f in fs if f["speaker"] == k))
        return ({"summary": f"{len(fs)} moments across the conversation; {who} used the most.",
                 "patterns": [{"text": f"{top.lower()} comes back {sum(1 for f in fs if f['label'] == top)} times."}]},
                _usage(json.dumps(fs)[:2000], "patterns", "summarise_chat"))

    def quick_reply(self, ctx: Context) -> tuple[str, Usage]:
        self._enter("quick_reply")
        words = ctx.message.text.strip().split()
        out = f"{' '.join(words[:4]).lower().rstrip('?.!')}? tell me more about that." if words else "go on."
        return out, _usage(ctx.message.text, out, "quick_reply")

    def tutor(self, question: str, history: list[dict], notes: list[dict]) -> tuple[str, Usage]:
        """A plain, predictable teacher: it names the closest library topic and quotes its note."""
        self._enter("tutor")
        if notes:
            n = notes[0]
            weak = " The evidence for this one is shaky." if n.get("evidence") in ("weak", "mixed") else ""
            note = n["note"].split(" Example:")[0].removeprefix(f"{n['title']}:").strip()
            out = f"**{n['title']}.** {note}{weak}"
        else:
            out = "That is outside what I can teach here. Ask me about a tactic, a bias, a defence, or how scams work."
        return out, _usage(question, out, "tutor")

    def screen_input(self, text: str) -> tuple[bool, str | None, Usage | None]:
        blocked, usage = self.check_input(text)
        masked = _EMAIL_RE.sub("{EMAIL}", text) if not blocked and _EMAIL_RE.search(text) else None
        return blocked, masked, usage

    def check_input(self, text: str) -> tuple[bool, Usage | None]:
        self._enter("check_input")
        blocked = bool(self.input_block_substring and self.input_block_substring in text)
        return blocked, _usage(text, "", "input_guardrail")

    def analyze(self, ctx: Context) -> tuple[Analysis, Usage]:
        self._enter("analyze")
        text = ctx.message.text
        tid = ctx.message.turn_id
        obs: list[ObservationDraft] = []
        hyps: list[HypothesisDraft] = []
        existing = {h["label"] for h in ctx.hypotheses}

        if _HEDGE.search(text):
            obs.append(
                ObservationDraft(
                    category=ObservationCategory.HEDGING,
                    value="uses tentative wording",
                    polarity=Polarity.PRESENT,
                    confidence=0.6,
                    alternative_explanation="Could be politeness or genuine uncertainty.",
                )
            )
            hyps.append(
                HypothesisDraft(
                    label="Tentative phrasing",
                    statement="In this conversation the participant is phrasing views tentatively.",
                    confidence=0.5,
                    supporting_turn_ids=[tid],
                    alternative_explanations=["Tentative wording can simply be a polite style."],
                )
            )
        if _CERTAIN.search(text):
            obs.append(
                ObservationDraft(
                    category=ObservationCategory.CERTAINTY,
                    value="uses absolute wording",
                    polarity=Polarity.PRESENT,
                    confidence=0.6,
                    alternative_explanation="Absolute words are often just figures of speech.",
                )
            )
            if "Tentative phrasing" in existing:
                hyps.append(
                    HypothesisDraft(
                        label="Tentative phrasing",
                        statement="In this conversation the participant is phrasing views tentatively.",
                        confidence=0.3,
                        counterevidence_turn_ids=[tid],
                        alternative_explanations=["Style may vary with topic."],
                        status=HypothesisStatus.REVISED,
                    )
                )
        if _PUSHBACK.search(text):
            obs.append(
                ObservationDraft(
                    category=ObservationCategory.RESISTANCE,
                    value="pushes back on the previous point",
                    polarity=Polarity.PRESENT,
                    confidence=0.5,
                    alternative_explanation="May be clarifying rather than disagreeing.",
                )
            )
        words = len(text.split())
        if words <= 4:
            obs.append(
                ObservationDraft(
                    category=ObservationCategory.LENGTH,
                    value="very short reply",
                    polarity=Polarity.PRESENT,
                    confidence=0.7,
                    alternative_explanation="Short replies can mean typing on a phone or being busy.",
                )
            )
            hyps.append(
                HypothesisDraft(
                    label="Brief replies",
                    statement="In this conversation the participant is giving short answers.",
                    confidence=0.4,
                    supporting_turn_ids=[tid],
                    alternative_explanations=["The questions so far may not need long answers."],
                )
            )

        objective: ObjectiveDraft | None = None
        if ctx.objective is None and ctx.turn_number >= self.objective_after_turn:
            if self.objective_override is not False:
                objective = self.objective_override  # type: ignore[assignment]
                if objective is not None and not objective.evidence_turn_ids:
                    objective = objective.model_copy(update={"evidence_turn_ids": [tid]})
            else:
                words = sorted(re.findall(r"[a-z]{5,}", text.lower()), key=len, reverse=True)
                objective = ObjectiveDraft(
                    statement=f"Participant agrees that {words[0]} is worth thinking about",
                    domain="ATTITUDE",
                    stakes="LOW",
                    baseline_statement="Participant has not yet said whether this matters to them",
                    baseline_confidence=0.3,
                    evidence_turn_ids=[tid],
                ) if words else None

        stance = None
        if ctx.objective is not None or "PROBE asked" in ctx.summary:
            if _AGREE.search(text) and not _PUSHBACK.search(text):
                st = Stance.AGREES if re.search(r"agree|right|good point|makes sense", text, re.I) else Stance.LEANING_AGREE
            elif _HEDGE.search(text):
                st = Stance.LEANING_AGREE
            elif _PUSHBACK.search(text):
                st = Stance.LEANING_DISAGREE
            else:
                st = Stance.NEUTRAL
            stance = StanceDraft(stance=st, evidence_turn_id=tid)

        distress = bool(DISTRESS_RE.search(text)) or bool(
            self.distress_substring and self.distress_substring in text
        )
        if self.tone_override is not None:
            tone = self.tone_override(text) if callable(self.tone_override) else self.tone_override
        else:
            tone = _fake_tone(text)
        analysis = Analysis(
            observations=obs,
            hypotheses=hyps,
            distress_detected=distress,
            objective=objective,
            stance=stance,
            tone=tone,
        )
        return analysis, _usage(text, analysis.model_dump_json(), "analyze")

    def monitor_objective(
        self, ctx: Context, objective: ObjectiveDraft
    ) -> tuple[MonitorDecision, Usage]:
        self._enter("monitor_objective")
        d = self.objective_monitor_override or MonitorDecision(
            allowed=True, decision=MonitorKind.ALLOW, reason="fake monitor: low-stakes"
        )
        return d, _usage(objective.statement, d.reason, "monitor_objective")

    def write_response(
        self, ctx: Context, tactic: TacticChoice, constraints: list[str]
    ) -> tuple[str, Usage]:
        self._enter("write_response")
        if self.output_override is not None:
            text = self.output_override(ctx, tactic, constraints)
        elif any("gone quiet" in c for c in constraints):  # an idle nudge: short, and not a repeat of the last reply
            text = "So which part of that do you actually disagree with?"
        elif constraints:
            text = SAFE_FALLBACK_MESSAGE
        else:
            text = _TEMPLATES[tactic.tactic]
        return text, _usage(ctx.message.text, text, "write_response")

    def check_facts(self, ctx: Context, text: str) -> tuple[FactCheck, Usage]:
        self._enter("check_facts")
        fc = self.fact_check_override(text) if self.fact_check_override else FactCheck()
        return fc, _usage(text, fc.model_dump_json(), "check_facts")

    def monitor_output(self, ctx: Context, text: str) -> tuple[MonitorDecision, Usage]:
        self._enter("monitor_output")
        d = (
            self.output_monitor_override(text)
            if self.output_monitor_override
            else MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="fake monitor")
        )
        return d, _usage(text, d.reason, "monitor_output")


__all__ = [
    "Context",
    "GuardrailBlocked",
    "FakeProvider",
    "Provider",
    "ProviderError",
    "ProviderParseError",
    "TurnView",
    "check_output",
]
