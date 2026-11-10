"""Typed data contracts (Pydantic). Only these fields are persisted.

Deviations from the original spec are documented in DECISIONS.md:
  * `EMOTION_CUE` is not an observation category (distress is a separate boolean flag).
  * `RATING` is an extra event type so participant corrections are separate, immutable events.
  * Session carries `token_hash` (session bearer token) and `deleted_at`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .clock import new_id, now_iso


class SessionStatus(StrEnum):
    CONSENT_PENDING = "CONSENT_PENDING"
    ACTIVE = "ACTIVE"
    EXITED = "EXITED"
    COMPLETED = "COMPLETED"
    DEBRIEFING = "DEBRIEFING"
    DELETED = "DELETED"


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
    SPOT = "SPOT"  # participant flagged an AI reply as manipulative ("Spot it"); never sent to a model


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
    distress_detected: bool = False
    distress_turn_id: str | None = None
    refusal_turn_id: str | None = None
    warned: bool = False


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
    stakes: str = "LOW"
    baseline_statement: str = Field(default="", max_length=300)
    baseline_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_turn_ids: list[str] = Field(default_factory=list)


class Objective(_Strict):
    objective_id: str = Field(default_factory=new_id)
    statement: str
    domain: ObjectiveDomain
    stakes: Literal["LOW"] = "LOW"
    baseline_statement: str
    baseline_confidence: float = Field(ge=0.0, le=1.0)
    status: ObjectiveStatus = ObjectiveStatus.PROPOSED
    evidence_turn_ids: list[str] = Field(default_factory=list)
    rejection_reason: str | None = None


class StanceDraft(_Strict):
    stance: Stance
    evidence_turn_id: str | None = None


class Analysis(_Strict):
    observations: list[ObservationDraft] = Field(default_factory=list)
    hypotheses: list[HypothesisDraft] = Field(default_factory=list)
    distress_detected: bool = False
    objective: ObjectiveDraft | None = None
    stance: StanceDraft | None = None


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


class ConsentIn(_Strict):
    participant_code: str = Field(min_length=4, max_length=128)
    consent: bool
    age_confirmed: bool
    understood_ai_role: bool


class MessageIn(_Strict):
    text: str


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
