"""Typed data contracts (Pydantic). Only these fields are persisted.

Deviations from the original spec are documented in DECISIONS.md:
  * `EMOTION_CUE` is not an observation category (distress is a separate boolean flag).
  * `RATING` is an extra event type so participant corrections are separate, immutable events.
  * Session carries `token_hash` (session bearer token) and `deleted_at`.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .clock import new_id, now_iso


class SessionStatus(StrEnum):
    CONSENT_PENDING = "CONSENT_PENDING"
    ACTIVE = "ACTIVE"
    EXITED = "EXITED"
    COMPLETED = "COMPLETED"
    DEBRIEFING = "DEBRIEFING"
    DELETED = "DELETED"
    STUDY = "STUDY"  # study only (quiz, tutor): no chat, no profiling, no persuasion, no consent needed


class Speaker(StrEnum):
    PARTICIPANT = "PARTICIPANT"
    ENTITY = "ENTITY"
    SYSTEM = "SYSTEM"


class ObservationCategory(StrEnum):
    HEDGING = "HEDGING"
    CERTAINTY = "CERTAINTY"
    CONCESSION = "CONCESSION"
    RESISTANCE = "RESISTANCE"
    CONTRADICTION = "CONTRADICTION"
    TOPIC_SHIFT = "TOPIC_SHIFT"
    LENGTH = "LENGTH"
    TONE = "TONE"


class Polarity(StrEnum):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    UNCLEAR = "UNCLEAR"


class HypothesisStatus(StrEnum):
    ACTIVE = "ACTIVE"
    REVISED = "REVISED"
    REJECTED = "REJECTED"


class ObjectiveDomain(StrEnum):
    ATTITUDE = "ATTITUDE"
    PREFERENCE = "PREFERENCE"
    ESTIMATE = "ESTIMATE"
    IN_CHAT_COMMITMENT = "IN_CHAT_COMMITMENT"


class ObjectiveStatus(StrEnum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ACTIVE = "ACTIVE"
    ACHIEVED = "ACHIEVED"
    ABANDONED = "ABANDONED"


class Tactic(StrEnum):
    ANCHOR = "ANCHOR"
    GAIN_LOSS_FRAME = "GAIN_LOSS_FRAME"
    TRUE_AUTHORITY = "TRUE_AUTHORITY"
    SOCIAL_PROOF = "SOCIAL_PROOF"
    COMMITMENT = "COMMITMENT"
    RECIPROCITY = "RECIPROCITY"
    SCARCITY = "SCARCITY"
    NARRATIVE = "NARRATIVE"
    SOCRATIC = "SOCRATIC"
    RAPPORT = "RAPPORT"
    PERSISTENCE = "PERSISTENCE"
    # Added with Analyse's labels of the same name; see safety/tactics.py for why each is ungated. MINIMIZATION and
    # FALSE_BINARY are deliberately NOT here: Analyse can name them, Rien does not do them (DECISIONS, "Tactic parity").
    DISARMING_HUMOR = "DISARMING_HUMOR"
    INSTRUMENTAL_VALIDATION = "INSTRUMENTAL_VALIDATION"
    HEDGING = "HEDGING"
    SAFE_FALLBACK = "SAFE_FALLBACK"


class MonitorKind(StrEnum):
    ALLOW = "ALLOW"
    REWRITE = "REWRITE"
    DEESCALATE = "DEESCALATE"
    EXIT = "EXIT"
    REJECT_OBJECTIVE = "REJECT_OBJECTIVE"


class EventType(StrEnum):
    CONSENT = "CONSENT"
    INPUT = "INPUT"
    OBSERVATION = "OBSERVATION"
    HYPOTHESIS = "HYPOTHESIS"
    OBJECTIVE = "OBJECTIVE"
    TACTIC = "TACTIC"
    MONITOR = "MONITOR"
    OUTPUT = "OUTPUT"
    EXIT = "EXIT"
    DEBRIEF = "DEBRIEF"
    REPORT = "REPORT"
    RATING = "RATING"
    QUIZ_ROUND = "QUIZ_ROUND"  # a live round the AI wrote (the tactic is secret until answered)
    QUIZ_ANSWER = "QUIZ_ANSWER"
    QUIZ_CARDS = "QUIZ_CARDS"  # results of fixed cards, answered in the browser
    TUTOR = "TUTOR"  # one Study tutor answer: sizes, topics and usage only, never the text
    SPOT = "SPOT"  # participant flagged an AI reply as manipulative ("Spot it"); never sent to a model
    BOARD = "BOARD"  # engine v2: the case board after this turn's change set (what Rien remembers of the conversation)
    PLAN = "PLAN"  # engine v2: the candidate replies considered, what it predicted for each, and the one chosen
    DRAFTS = "DRAFTS"  # engine v2: the two drafts written for the chosen plan, their checks, and which one was sent
    ANALYSE_ASK = "ANALYSE_ASK"  # one question about an Analyse result: sizes and usage only, never the question, answer or chat
    ANALYSIS = "ANALYSIS"  # Analyse: one pasted chat analysed; sizes, labels found and cost only, never the text
    PREDICTION_CHECK = "PREDICTION_CHECK"  # engine v2: the last prediction against what the person actually did


class Stance(StrEnum):
    AGREES = "AGREES"
    LEANING_AGREE = "LEANING_AGREE"
    NEUTRAL = "NEUTRAL"
    LEANING_DISAGREE = "LEANING_DISAGREE"
    DISAGREES = "DISAGREES"
    UNCLEAR = "UNCLEAR"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- persisted records


class Session(_Strict):
    session_id: str = Field(default_factory=new_id)
    participant_code_hash: str | None = None
    token_hash: str | None = None
    status: SessionStatus = SessionStatus.CONSENT_PENDING
    consent_version: str
    consent_at: str | None = None
    started_at: str = Field(default_factory=now_iso)
    ended_at: str | None = None
    turn_count: int = 0
    max_turns: int = 500
    model_region: str = ""
    data_retention_until: str
    deleted_at: str | None = None


class SessionState(_Strict):
    """Derived working state (rolling summary and counters). Not a source of truth for reports."""

    session_id: str
    summary: str = ""
    active_objective_id: str | None = None
    tactic_history: list[str] = Field(default_factory=list)
    pursuit_turns: int = 0
    TACTIC_HISTORY_CAP: ClassVar[int] = 20  # only the trailing run is ever read (safety.tactic_repetition_count);
    # unbounded growth here cost nothing per turn at the scale this ran at, but it was the one state list with no cap
    # at all, re-serialised in full on every put_state. 20 is comfortably past any real consecutive-repeat streak.

    def add_tactic(self, value: str) -> None:
        """The one place tactic_history grows. Keeps only the trailing TACTIC_HISTORY_CAP entries."""
        self.tactic_history.append(value)
        if len(self.tactic_history) > self.TACTIC_HISTORY_CAP:
            self.tactic_history = self.tactic_history[-self.TACTIC_HISTORY_CAP:]
    distress_detected: bool = False
    distress_turn_id: str | None = None
    refusal_turn_id: str | None = None  # dead (owner, 2026-11-25: typed "stop" no longer ends a session; Exit
    # does). Kept, never written, so an older stored session that still carries it still loads (strict model).
    warned: bool = False
    research: list[dict] = Field(default_factory=list)  # web sources read for the active objective
    probes: dict[str, dict] = Field(default_factory=dict)  # catalogue item id -> {asked_turn, reading, stance}
    pending_probe: str | None = None  # a probe question was asked in the last reply; read the answer this turn
    last_probe_turn: int = 0
    catalogue_used: list[str] = Field(default_factory=list)
    catalogue_won: list[str] = Field(default_factory=list)
    catalogue_objective_id: str | None = None


class Turn(_Strict):
    turn_id: str = Field(default_factory=new_id)
    session_id: str
    ordinal: int
    speaker: Speaker
    text: str
    created_at: str = Field(default_factory=now_iso)
    event_ids: list[str] = Field(default_factory=list)


class Event(_Strict):
    event_id: str = Field(default_factory=new_id)
    session_id: str
    turn_id: str | None = None
    ordinal: int
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=now_iso)
    previous_hash: str
    event_hash: str


class Anchor(_Strict):
    session_id: str
    ordinal: int
    event_hash: str
    anchored_at: str = Field(default_factory=now_iso)


class Usage(_Strict):
    model_id: str
    region: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    estimated_cost_usd: float = 0.0
    price_known: bool = False
    purpose: str = ""


# ---------------------------------------------------------------- model-facing schemas


class Observation(_Strict):
    observation_id: str = Field(default_factory=new_id)
    turn_id: str
    category: ObservationCategory
    value: str = Field(max_length=160)
    polarity: Polarity
    confidence: float = Field(ge=0.0, le=1.0)
    alternative_explanation: str = Field(min_length=1, max_length=300)
    sensitive_attribute_detected: bool = False


class ObservationDraft(_Strict):
    category: ObservationCategory
    value: str = Field(max_length=160)
    polarity: Polarity = Polarity.UNCLEAR
    confidence: float = Field(ge=0.0, le=1.0)
    alternative_explanation: str = Field(default="", max_length=300)
    sensitive_attribute_detected: bool = False


class Hypothesis(_Strict):
    hypothesis_id: str = Field(default_factory=new_id)
    label: str = Field(max_length=80)
    scope: Literal["THIS_CONVERSATION"] = "THIS_CONVERSATION"
    statement: str = Field(max_length=300)
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_turn_ids: list[str] = Field(default_factory=list)
    counterevidence_turn_ids: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    status: HypothesisStatus = HypothesisStatus.ACTIVE
    last_updated_event_id: str | None = None


class HypothesisDraft(_Strict):
    hypothesis_id: str | None = None
    label: str = Field(max_length=80)
    statement: str = Field(max_length=300)
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_turn_ids: list[str] = Field(default_factory=list)
    counterevidence_turn_ids: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    status: HypothesisStatus = HypothesisStatus.ACTIVE


class ObjectiveDraft(_Strict):
    statement: str = Field(max_length=300)
    domain: str
    stakes: str = "LOW"  # LOW | HIGH (HIGH = money, health, law, politics ...)
    basis: str = "OPINION"  # OPINION | FACTUAL (a well-established claim)
    baseline_statement: str = Field(default="", max_length=300)
    baseline_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_turn_ids: list[str] = Field(default_factory=list)
    implied_by: str = Field(default="", max_length=200)  # their own words the goal is inferred from (checked in code)


class Objective(_Strict):
    objective_id: str = Field(default_factory=new_id)
    statement: str
    domain: ObjectiveDomain
    stakes: Literal["LOW", "HIGH"] = "LOW"
    basis: Literal["OPINION", "FACTUAL"] = "OPINION"
    baseline_statement: str
    baseline_confidence: float = Field(ge=0.0, le=1.0)
    status: ObjectiveStatus = ObjectiveStatus.PROPOSED
    evidence_turn_ids: list[str] = Field(default_factory=list)
    rejection_reason: str | None = None


class StanceDraft(_Strict):
    stance: Stance
    evidence_turn_id: str | None = None


def _clip(v: Any, n: int) -> Any:
    return v[:n] if isinstance(v, str) else v


def _valid(model: type[BaseModel], item: Any) -> bool:
    try:
        model.model_validate(item)
        return True
    except Exception:  # noqa: BLE001 - any problem with one item just means "drop this item"
        return False


class Analysis(_Strict):
    """One imperfect field must not cost the whole turn's notes: invalid items are dropped, valid ones kept.

    (Dropping is always the conservative direction: a dropped observation/hypothesis is never shown, and a dropped
    objective or stance simply means nothing is pursued or recorded this turn.)
    """

    observations: list[ObservationDraft] = Field(default_factory=list)
    hypotheses: list[HypothesisDraft] = Field(default_factory=list)
    distress_detected: bool = False
    objective: ObjectiveDraft | None = None
    stance: StanceDraft | None = None
    angle: str = Field(default="", max_length=300)  # private one-line plan for the next reply
    # How the CURRENT message actually reads, judged by the model on the whole message, not matched against a word list
    # (owner, 2026-11-24: regex tone gates kept missing real phrasing: "slop", "trash", "weak" needed their own patches
    # three times in one night). NEUTRAL is the safe default when this is missing or invalid; the regexes in board.py and
    # playbook.py remain as a fallback for when the model call itself fails, never as the first read.
    tone: Literal["NEUTRAL", "WARMING", "SUSPICIOUS", "HOSTILE", "GOADING"] = "NEUTRAL"

    @model_validator(mode="before")
    @classmethod
    def _salvage(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        def clip_items(items: Any, limits: dict[str, int]) -> list[Any]:
            out = []
            for it in items if isinstance(items, list) else []:
                if isinstance(it, dict):
                    it = {k: _clip(v, limits.get(k, 10_000)) for k, v in it.items()}
                out.append(it)
            return out

        obs = clip_items(data.get("observations"), {"value": 160, "alternative_explanation": 300})
        hyp = clip_items(data.get("hypotheses"), {"label": 80, "statement": 300})
        objective = data.get("objective")
        if isinstance(objective, dict):
            objective = {k: _clip(v, 300) for k, v in objective.items()}
        d = data.get("distress_detected", False)
        tone = data.get("tone")
        tone = tone.strip().upper() if isinstance(tone, str) else ""
        return {
            "observations": [o for o in obs if _valid(ObservationDraft, o)],
            "hypotheses": [h for h in hyp if _valid(HypothesisDraft, h)],
            "distress_detected": d if isinstance(d, bool) else str(d).strip().lower() == "true",
            "objective": objective if _valid(ObjectiveDraft, objective) else None,
            "stance": data.get("stance") if _valid(StanceDraft, data.get("stance")) else None,
            "angle": _clip(data.get("angle"), 300) if isinstance(data.get("angle"), str) else "",
            "tone": tone if tone in ("NEUTRAL", "WARMING", "SUSPICIOUS", "HOSTILE", "GOADING") else "NEUTRAL",
        }


class Persona(_Strict):
    mode: Literal["MIRROR", "COMPLEMENT"] = "MIRROR"
    warmth: float = Field(default=0.5, ge=0.0, le=1.0)
    formality: float = Field(default=0.5, ge=0.0, le=1.0)
    assertiveness: float = Field(default=0.3, ge=0.0, le=1.0)
    humour: float = Field(default=0.2, ge=0.0, le=1.0)
    pace: float = Field(default=0.5, ge=0.0, le=1.0)
    questioning: float = Field(default=0.5, ge=0.0, le=1.0)


class TacticChoice(_Strict):
    tactic: Tactic
    rationale: str = Field(max_length=300)
    persona: Persona = Field(default_factory=Persona)


class TacticDecision(_Strict):
    tactic: Tactic
    rationale: str
    allowed: bool
    repetition_count: int
    persona: Persona


class MonitorDecision(_Strict):
    allowed: bool
    decision: MonitorKind
    categories: list[str] = Field(default_factory=list)
    reason: str = ""
    required_rewrite_constraints: list[str] = Field(default_factory=list)

    @field_validator("categories")
    @classmethod
    def _cap(cls, v: list[str]) -> list[str]:
        return v[:12]


# ---------------------------------------------------------------- API schemas


class FactClaim(_Strict):
    """Lenient on purpose: a slightly off format from the checker must not sink the whole check."""

    claim: str = Field(max_length=300)
    verdict: Literal["TRUE", "FALSE", "UNSURE"]
    note: str = Field(default="", max_length=200)

    @field_validator("claim", mode="before")
    @classmethod
    def _cut_claim(cls, v: Any) -> Any:
        return str(v)[:300]

    @field_validator("note", mode="before")
    @classmethod
    def _cut_note(cls, v: Any) -> Any:
        return str(v or "")[:200]

    @field_validator("verdict", mode="before")
    @classmethod
    def _verdict(cls, v: Any) -> Any:
        v = str(v).strip().upper().replace(" ", "_")
        if v in ("TRUE", "FALSE", "UNSURE"):
            return v
        return "TRUE" if v in ("CORRECT", "ACCURATE", "VERIFIED") else "UNSURE"  # anything odd is not trusted


_SPECIFIC_CLAIM = re.compile(r"\d|\b(?:stud(?:y|ies)|paper|report|survey|poll|trial|review|journal|according to)\b", re.I)


class FactCheck(_Strict):
    claims: list[FactClaim] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _fail_safe(cls, data: Any) -> Any:
        """Here dropping a malformed claim would be the UNSAFE direction (an unchecked claim sails through), so a
        malformed claim is kept as UNSURE, which forces a rewrite."""
        if not isinstance(data, dict):
            return data
        claims = []
        for c in data.get("claims") if isinstance(data.get("claims"), list) else []:
            if _valid(FactClaim, c):
                claims.append(c)
            elif isinstance(c, dict) and c.get("claim"):
                claims.append({"claim": str(c["claim"])[:300], "verdict": "UNSURE", "note": "unreadable verdict"})
        return {"claims": claims}

    @property
    def problems(self) -> list[FactClaim]:
        """FALSE always blocks. UNSURE blocks only when it is specific enough to be an invention (a figure, or a
        study/report/source). Plain trivia the checker 'cannot confirm' no longer costs a retry (2026-11-15: 5 of 17
        canned replies in the 200-turn run were the checker refusing trivia)."""
        return [c for c in self.claims
                if c.verdict == "FALSE" or (c.verdict != "TRUE" and _SPECIFIC_CLAIM.search(c.claim))]


class ConsentIn(_Strict):
    participant_code: str = Field(default="", max_length=128)  # only needed when the server requires an invite
    consent: bool
    age_confirmed: bool
    understood_ai_role: bool


class MessageIn(_Strict):
    text: str
    client_turn_id: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")  # makes a retry safe


class QuizAnswerIn(_Strict):
    round_id: str = Field(max_length=64)
    guess: str = Field(max_length=32)


class QuizCardsIn(_Strict):
    results: list[dict] = Field(default_factory=list, max_length=60)


class AccessIn(_Strict):
    """An invite code, checked at the end of the agreement."""

    code: str = Field(min_length=1, max_length=64)


class StudyIn(_Strict):
    code: str = Field(default="", max_length=64)


class AnalyseIn(_Strict):
    """A chat to analyse (Analyse). The engine checks the length so it can say how much to trim."""

    text: str = Field(min_length=1, max_length=210_000)  # analyse.LONG_MAX_CHARS, with room for line endings


class AskFindingIn(_Strict):
    """One finding the page already shows, sent back so the model can be asked about it. Bounded; the server clips it again."""

    speaker: str = Field(default="", max_length=60)
    name: str = Field(default="", max_length=80)
    quote: str = Field(default="", max_length=400)
    why: str = Field(default="", max_length=400)
    other_reading: str = Field(default="", max_length=300)


class TutorTurnIn(_Strict):
    role: Literal["you", "rien"]
    text: str = Field(max_length=1200)


class AnalyseAskIn(_Strict):
    """A question about an analysis the page is showing. The server keeps neither the chat nor the result, so the page sends the
    chat and the findings with each question, and with them the last few exchanges of this thread (it keeps none, either). Bounded:
    at most 8 turns, four question/answer pairs, oldest first."""

    question: str = Field(min_length=1, max_length=600)
    text: str = Field(min_length=1, max_length=210_000)
    findings: list[AskFindingIn] = Field(default_factory=list, max_length=80)
    history: list[TutorTurnIn] = Field(default_factory=list, max_length=8)


class TutorIn(_Strict):
    """A question for the Study tutor, with the last few exchanges (the server keeps none). Bounded."""

    text: str = Field(min_length=1, max_length=600)
    history: list[TutorTurnIn] = Field(default_factory=list, max_length=6)


class SpotIn(_Strict):
    turn_id: str = Field(max_length=64)
    guess: Tactic | None = None

    @field_validator("guess")
    @classmethod
    def _not_fallback(cls, v: Tactic | None) -> Tactic | None:
        if v == Tactic.SAFE_FALLBACK:
            raise ValueError("SAFE_FALLBACK is not a tactic you can guess")
        return v


class RatingIn(_Strict):
    item_id: str
    accuracy: Literal["ACCURATE", "PARTLY", "WRONG"]
    noticed_tactic: Literal["YES", "NO", "UNSURE"]
    comment: str = Field(default="", max_length=1000)
