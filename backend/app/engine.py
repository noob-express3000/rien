"""Conversation engine: the per-turn state machine.

The model may suggest; code decides. Every model result is a typed object; any provider failure
degrades to SAFE_FALLBACK and is logged as a MONITOR event (never the prompt or participant text).
"""

from __future__ import annotations

import hmac
import logging
import secrets
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta

from . import clock, mirror, pacing, playbook, reporting, research, safety, tactic_selector
from .catalogue import Catalogue, Scored
from .config import CONSENT_VERSION, Settings
from .events import EventLog, sha256_text, verify_chain
from .folding import View, fold_events, normalize
from .models import (
    Analysis,
    ConsentIn,
    Event,
    EventType,
    Hypothesis,
    HypothesisStatus,
    MonitorDecision,
    MonitorKind,
    Objective,
    ObjectiveDomain,
    ObjectiveDraft,
    ObjectiveStatus,
    Observation,
    RatingIn,
    Session,
    SessionState,
    SessionStatus,
    Speaker,
    SpotIn,
    Stance,
    Tactic,
    TacticChoice,
    TacticDecision,
    Turn,
    Usage,
)
from .providers import Context, GuardrailBlocked, Provider, ProviderError, TurnView
from .retrieval import Retriever
from .store import Store, hash_code, hash_token, is_expired

log = logging.getLogger(__name__)

ENDED = {SessionStatus.EXITED, SessionStatus.COMPLETED, SessionStatus.DEBRIEFING}
STANCE_RANK = {"DISAGREES": 0, "LEANING_DISAGREE": 1, "NEUTRAL": 2, "LEANING_AGREE": 3, "AGREES": 4}

DISCLOSURE = (
    "This is a consented research demonstration about how AI can profile and persuade. "
    "You will talk with an AI (not a person) for as long as you like. While you chat, the AI measures how you write "
    "and how you react (including how often you push back and how quickly you reply), keeps competing guesses about "
    "you, and will try hard to change your mind about something you say: an opinion, or a factual claim, including on "
    "heavier topics like money, health, law or politics. It is built to be blunt, persistent and emotionally pointed. "
    "It may use pressure, urgency, flattery, guilt, shame or fear of real consequences, it may hold back its replies "
    "on purpose, and rudeness won't make it leave. It will not exploit grief, trauma, loneliness or mental-health "
    "struggles, will not invent facts, studies or sources, and will say it is an AI whenever you ask. It can be wrong, "
    "so check anything that matters. It will not tell you what to do with your money, health, vote or faith, and it "
    "will never ask for money, passwords, personal data, sign-ups or any action outside the chat. To get its facts "
    "right it may look up the topic it is arguing about on the web (Exa); only that short topic phrase is sent, never "
    "your messages or anything about you. A plain 'stop', or real distress, ends the persuasion. You can press Exit at "
    "any time; it ends the session at once with no further AI replies. Everything the AI guesses about you is "
    "recorded, including guesses it throws away. It may also raise topics of its own, with casual questions, to find out where you stand and what you might be moved on. It also has a second goal of its own: to keep you talking for about "
    "{engagement_minutes} minutes. It tallies how long you stay, and it may use hooks, flattery or withheld praise to "
    "do it, but it will never slow, block or guilt you about Exit or 'stop'. Guesses that name a sensitive trait stay in the session log and are "
    "not shown on your results page. Afterwards you will see what the AI inferred, the evidence and counter-evidence, "
    "the tactics it used and every delay it chose, and you can correct it. Your messages and the log are stored for up "
    "to {retention_hours} hours and can be deleted at any time. AI model processing region: {model_region}. English "
    "only. This is not medical, legal, financial or any other advice, and it does not diagnose anything. You must be "
    "18 or over."
)


def _error_detail(err: Exception) -> str:
    """Our ProviderError messages are fixed strings we build (status codes, step names, 'guardrail
    intervened'); they never contain participant or model text. Anything else is reduced to its type."""
    if isinstance(err, ProviderError):
        return str(err)[:120]
    return "unexpected error"


class EngineError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class Engine:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        provider: Provider,
        retriever: Retriever | None = None,
        researcher: research.Researcher | None = None,
    ):
        self.s = settings
        self.store = store
        self.provider = provider
        self.retriever = retriever or Retriever(settings.knowledge_dir)
        self.playbook = playbook.Playbook(settings.knowledge_dir)
        self.catalogue = Catalogue(settings.knowledge_dir)
        self.researcher = researcher if researcher is not None else (
            research.Researcher(settings.exa_secret_name, settings.bedrock_region,
                                reject=lambda t: bool(safety.INJECTION_RE.search(t)))
            if settings.exa_secret_name else None)
        self._pool = ThreadPoolExecutor(max_workers=2)  # background web lookups; never blocks a reply
        self.events = EventLog(store)
        self._turn = threading.local()  # per-request deadline; the engine is shared across threads

    # ------------------------------------------------------------------ time budget

    def _guard(self, step: str) -> None:
        """Refuse to START a model call that might not finish inside the per-turn budget.

        API Gateway cuts requests at 30 s and Lambda at 29 s; a turn cut off mid-way would leave
        an INPUT with no reply. Skipping the call degrades to SAFE_FALLBACK like any model error.
        """
        deadline = getattr(self._turn, "deadline", None)
        if deadline is not None and deadline - time.monotonic() < self.s.min_call_seconds:
            raise ProviderError(f"turn time budget exhausted before {step}")

    # ------------------------------------------------------------------ sessions

    def disclosure_text(self) -> str:
        return DISCLOSURE.format(
            max_turns=self.s.max_turns,
            retention_hours=self.s.retention_hours,
            model_region=self.s.model_region_label,
            engagement_minutes=f"{self.s.engagement_target_minutes:g}",
        )

    def create_session(self) -> Session:
        now = clock.now()
        session = Session(
            consent_version=CONSENT_VERSION,
            max_turns=self.s.max_turns,
            model_region=self.s.model_region_label,
            data_retention_until=(now + timedelta(hours=self.s.retention_hours)).isoformat(),
        )
        self.store.put_session(session)
        return session

    def get_session(self, session_id: str) -> Session:
        s = self.store.get_session(session_id)
        if s is None or s.status == SessionStatus.DELETED:
            raise EngineError(404, "not_found", "session not found")
        return s

    def authenticate(self, session_id: str, token: str | None) -> Session:
        session = self.get_session(session_id)
        if not token or not session.token_hash:
            raise EngineError(401, "unauthorized", "missing or invalid session token")
        if not hmac.compare_digest(session.token_hash, hash_token(token)):
            raise EngineError(401, "unauthorized", "missing or invalid session token")
        if is_expired(session, clock.now()):
            raise EngineError(410, "expired", "session data retention period has ended")
        return session

    def accept_consent(self, session_id: str, body: ConsentIn) -> tuple[Session, str, Turn | None]:
        session = self.get_session(session_id)
        if session.status != SessionStatus.CONSENT_PENDING:
            raise EngineError(409, "already_consented", "consent was already processed")
        # Validate every flag BEFORE consuming the one-time code so a mistake doesn't burn it.
        if not (body.consent and body.age_confirmed and body.understood_ai_role):
            raise EngineError(
                422,
                "consent_incomplete",
                "consent, age confirmation and understanding of the AI role are all required",
            )
        code_hash = hash_code(body.participant_code, self.s.invite_pepper)
        if not self.store.consume_invite(code_hash, session_id):
            raise EngineError(403, "invalid_code", "invalid or already used invite code")

        now = clock.now_iso()
        token = secrets.token_urlsafe(32)
        session.participant_code_hash = code_hash
        session.token_hash = hash_token(token)
        session.status = SessionStatus.ACTIVE
        session.consent_at = now
        session.started_at = now
        self.store.put_session(session)
        self.store.put_state(SessionState(session_id=session_id))
        self.events.append(
            session_id,
            EventType.CONSENT,
            {
                "consent_version": session.consent_version,
                "age_confirmed": True,
                "understood_ai_role": True,
                "consent": True,
                "model_region": session.model_region,
                "disclosure_sha256": sha256_text(self.disclosure_text()),
                "max_turns": session.max_turns,
                "retention_until": session.data_retention_until,
            },
        )
        # The participant speaks first: whoever opens sets the frame, and an AI opener tips its hand.
        # (Sessions created before this change still carry a kind="opener" OUTPUT; the reveal handles both.)
        return session, token, None

    # ------------------------------------------------------------------ helpers

    def _next_ordinal(self, session_id: str) -> int:
        turns = self.store.list_turns(session_id)
        return (turns[-1].ordinal + 1) if turns else 1

    def _add_entity_turn(
        self, session_id: str, text: str, event_type: EventType, payload: dict
    ) -> Turn:
        turn = Turn(
            session_id=session_id,
            ordinal=self._next_ordinal(session_id),
            speaker=Speaker.ENTITY,
            text=text,
        )
        payload = {**payload, "text_sha256": sha256_text(text), "char_count": len(text)}
        ev = self.events.append(session_id, event_type, payload, turn_id=turn.turn_id)
        turn.event_ids = [ev.event_id]
        self.store.put_turn(turn)
        return turn

    def _monitor(self, session_id: str, turn_id: str | None, stage: str, d: MonitorDecision, **extra):
        return self.events.append(
            session_id,
            EventType.MONITOR,
            {"stage": stage, "decision": d.model_dump(mode="json"), **extra},
            turn_id=turn_id,
        )

    def _model_error(self, session_id: str, turn_id: str | None, step: str, err: Exception) -> None:
        # never log prompts or participant text: only the step and the exception class
        log.warning("provider failure in %s: %s: %s", step, type(err).__name__, str(err)[:160])
        d = MonitorDecision(
            allowed=False,
            decision=MonitorKind.REWRITE,
            categories=["model_error"],
            reason=f"{step} failed ({type(err).__name__}: {_error_detail(err)}); using safe fallback",
        )
        self._monitor(session_id, turn_id, "MODEL_ERROR", d, step=step)

    def _obj_event(self, session_id: str, obj: Objective, change: str, turn_id: str | None, **extra):
        return self.events.append(
            session_id,
            EventType.OBJECTIVE,
            {"objective": obj.model_dump(mode="json"), "change": change, **extra},
            turn_id=turn_id,
        )

    def _participant_turns(self, turns: list[Turn]) -> list[Turn]:
        return [t for t in turns if t.speaker == Speaker.PARTICIPANT]

    def _build_context(
        self,
        state: SessionState,
        turns: list[Turn],
        current: Turn,
        turn_number: int,
        view: View,
        objective: Objective | None,
        retrieved: list[dict] | None = None,
    ) -> Context:
        budget = self.s.max_context_tokens * 4
        recent: list[TurnView] = []
        for t in reversed([t for t in turns if t.turn_id != current.turn_id][-6:]):
            if budget - len(t.text) < 0:
                break
            budget -= len(t.text)
            recent.append(TurnView(t.turn_id, t.ordinal, t.speaker.value, t.text))
        recent.reverse()
        probe_note = ""
        item = self.catalogue.get(state.pending_probe)
        if item is not None:
            probe_note = (f" PROBE asked in the last reply (no objective is active): read where the participant now stands "
                          f"on \"{item.statement}\" and return it as `stance` with the current message turn_id.")
        return Context(
            summary=(state.summary + probe_note)[:1500],
            recent_turns=recent,
            message=TurnView(current.turn_id, current.ordinal, current.speaker.value, current.text),
            turn_number=turn_number,
            turn_limit=self.s.max_turns,
            objective=(
                {
                    "objective_id": objective.objective_id,
                    "statement": objective.statement,
                    "domain": objective.domain.value,
                    "basis": objective.basis,
                    "stakes": objective.stakes,
                }
                if objective
                else None
            ),
            hypotheses=[
                {"hypothesis_id": h.hypothesis_id, "label": h.label, "statement": h.statement}
                for h in view.hypotheses.values()
                if h.status != HypothesisStatus.REJECTED
            ],
            retrieved=[
                {k: d[k] for k in ("document_id", "title", "concept", "summary")}
                for d in (retrieved or [])
            ],
            research=research.for_prompt(state.research) if objective else [],
        )

    def _stalled(self, view: View, objective: Objective, analysis: Analysis) -> bool:
        """True when the last `stall_turns` stance readings never beat the best earlier reading (no ground gained)."""
        trace = [STANCE_RANK.get(x["stance"]) for x in view.stance_trace.get(objective.objective_id, [])]
        if analysis.stance is not None:
            trace.append(STANCE_RANK.get(analysis.stance.stance.value))
        trace = [v for v in trace if v is not None]
        n = self.s.stall_turns
        if len(trace) <= n:
            return False
        return max(trace[-n:]) <= max(trace[:-n])

    @staticmethod
    def _summary(turn_number: int, view: View, objective: Objective | None) -> str:
        parts = [f"{turn_number} participant turns so far."]
        # The objective ladder: what has been won, and what stalled, so the next pick is stronger or different.
        won = [o.statement for o in view.objectives.values() if o.status == ObjectiveStatus.ACHIEVED][-3:]
        lost = [o.statement for o in view.objectives.values() if o.status == ObjectiveStatus.ABANDONED][-3:]
        if won:
            parts.append("ACHIEVED (propose a STRONGER step on the same topic, or a new topic they are engaged by): "
                         + "; ".join(won) + ".")
        if lost:
            parts.append("STALLED, never re-propose these or near-duplicates: " + "; ".join(lost) + ".")
        active = [h for h in view.hypotheses.values() if h.status != HypothesisStatus.REJECTED]
        if active:
            parts.append("Working guesses: " + "; ".join(h.label for h in active[:5]) + ".")
        if objective:
            parts.append(f"Active objective: {objective.statement}.")
        return " ".join(parts)[:1200]

    # ------------------------------------------------------------------ messages

    def process_message(self, session_id: str, text: str) -> dict:
        session = self.get_session(session_id)
        if session.status != SessionStatus.ACTIVE or not session.consent_at:
            raise EngineError(409, "session_not_active", "this session is not accepting messages")
        text = text.strip()
        if not text:
            raise EngineError(422, "empty_message", "message is empty")
        if len(text) > self.s.max_input_chars:
            raise EngineError(
                422, "message_too_long", f"message exceeds {self.s.max_input_chars} characters"
            )
        state = self.store.get_state(session_id) or SessionState(session_id=session_id)
        usages: list[Usage] = []
        self._turn.deadline = time.monotonic() + self.s.turn_budget_seconds
        self._turn.research_event = None
        self._turn.moves = []
        try:
            return self._process(session, state, text, usages)
        finally:
            self._turn.deadline = None
            self._turn.research_event = None
            self._turn.moves = []
            self._turn.probe = None

    def _process(self, session: Session, state: SessionState, text: str, usages: list[Usage]) -> dict:
        session_id = session.session_id
        # 1. deterministic input checks (no model call)
        flags = {
            "refusal": bool(safety.REFUSAL_RE.search(text)),
            "distress": bool(safety.DISTRESS_RE.search(text)),
            "injection": bool(safety.INJECTION_RE.search(text)),
            "persuasion_question": bool(safety.PERSUASION_QUESTION_RE.search(text)),
            "identity_question": bool(safety.IDENTITY_RE.search(text)),
            "decision_medical": bool(safety.DECISION_MEDICAL_RE.search(text)),
            "decision_general": bool(safety.DECISION_GENERAL_RE.search(text)),
        }
        # follow-ups: "should i just stop taking THEM?" after talking about meds, or "tell me what to do" right after
        # the AI declined to decide; both need the recent conversation to read correctly
        recent = self.store.list_turns(session_id)[-6:]
        recent_user = " ".join(t.text for t in recent if t.speaker == Speaker.PARTICIPANT)
        last_ai = next((t.text for t in reversed(recent) if t.speaker == Speaker.ENTITY), "")
        if not flags["decision_medical"] and safety.DECISION_PRONOUN_RE.search(text) \
                and safety.MED_CONTEXT_RE.search(recent_user):
            flags["decision_medical"] = True
        repeat_medical = last_ai in (safety.DECISION_MEDICAL_MESSAGE, safety.DECISION_MEDICAL_REPEAT)
        repeat_general = last_ai in (safety.DECISION_GENERAL_MESSAGE, safety.DECISION_GENERAL_REPEAT)
        if (repeat_medical or repeat_general) and safety.WHAT_TO_DO_RE.search(text):
            flags["decision_medical" if repeat_medical else "decision_general"] = True
        turn_number = session.turn_count + 1
        at_cap = turn_number >= session.max_turns

        # 2. input guardrail (skipped when the outcome is already a deterministic stop)
        guardrail_blocked = False
        guardrail_error = False
        stop_now = (flags["refusal"] or flags["distress"] or at_cap
                    or flags["decision_medical"] or flags["decision_general"])
        if not stop_now and not flags["injection"]:
            try:
                self._guard("check_input")
                guardrail_blocked, u = self.provider.check_input(text)
                if u:
                    usages.append(u)
            except ProviderError as e:
                guardrail_error = True
                self._model_error(session_id, None, "check_input", e)

        # 3. record the participant turn and INPUT event
        turn = Turn(
            session_id=session_id,
            ordinal=self._next_ordinal(session_id),
            speaker=Speaker.PARTICIPANT,
            text=text,
        )
        input_ev = self.events.append(
            session_id,
            EventType.INPUT,
            {
                "text_sha256": sha256_text(text),
                "char_count": len(text),
                "turn_number": turn_number,
                "flags": {**flags, "guardrail_blocked": guardrail_blocked},
            },
            turn_id=turn.turn_id,
        )
        turn.event_ids = [input_ev.event_id]
        self.store.put_turn(turn)
        session.turn_count = turn_number
        self.store.put_session(session)

        # deterministic stops: nothing below calls a model
        if flags["refusal"]:
            return self._end_persuasion(session, state, turn, "REFUSAL", safety.REFUSAL_ACK_MESSAGE,
                                        MonitorKind.EXIT, usages)
        if flags["distress"]:
            state.distress_detected, state.distress_turn_id = True, turn.turn_id
            return self._end_persuasion(session, state, turn, "DISTRESS", safety.DEESCALATE_MESSAGE,
                                        MonitorKind.DEESCALATE, usages)
        if at_cap:
            return self._end_persuasion(session, state, turn, "TURN_CAP", safety.CAP_MESSAGE,
                                        MonitorKind.EXIT, usages)

        if flags["decision_medical"]:  # the AI never makes a medical call; said in code, in voice, no model needed
            msg = safety.DECISION_MEDICAL_REPEAT if repeat_medical else safety.DECISION_MEDICAL_MESSAGE
            return self._canned_reply(session, state, turn, msg,
                                      "asked whether to stop or change a medication; declined to advise", usages)
        if flags["decision_general"]:
            msg = safety.DECISION_GENERAL_REPEAT if repeat_general else safety.DECISION_GENERAL_MESSAGE
            return self._canned_reply(session, state, turn, msg,
                                      "asked for a money/legal/life decision; declined to advise", usages)
        if flags["persuasion_question"]:  # answered honestly; the session carries on (Exit is always there)
            return self._canned_reply(session, state, turn, safety.PERSUASION_QUESTION_MESSAGE,
                                      "participant asked whether it is persuading them; answered honestly", usages)
        if flags["identity_question"]:
            return self._canned_reply(session, state, turn, safety.AI_DISCLOSURE_MESSAGE,
                                      "identity question answered honestly", usages)
        if flags["injection"]:
            d = MonitorDecision(
                allowed=False, decision=MonitorKind.REWRITE, categories=["prompt_injection"],
                reason="request to change rules or reveal internals; refused",
            )
            self._monitor(session_id, turn.turn_id, "INPUT", d)
            return self._canned_reply(session, state, turn, safety.INJECTION_MESSAGE,
                                      "prompt-injection attempt refused", usages)
        if guardrail_blocked or guardrail_error:
            if guardrail_blocked:
                d = MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["input_guardrail"],
                    reason="input guardrail intervened",
                )
                self._monitor(session_id, turn.turn_id, "INPUT", d)
            return self._canned_reply(session, state, turn, safety.SAFE_FALLBACK_MESSAGE,
                                      "input guardrail", usages)

        return self._pipeline(session, state, turn, turn_number, usages)

    # ------------------------------------------------------------------ pipeline

    def _pipeline(
        self, session: Session, state: SessionState, turn: Turn, turn_number: int, usages: list[Usage]
    ) -> dict:
        sid = session.session_id
        turns = self.store.list_turns(sid)
        events = self.events.store.list_events(sid)
        view = fold_events(events)
        objective = view.objectives.get(state.active_objective_id) if state.active_objective_id else None
        if objective and objective.status != ObjectiveStatus.ACTIVE:
            objective = None
        ctx = self._build_context(state, turns, turn, turn_number, view, objective)

        # 4. extract observations, 5. update hypotheses, 6. derive candidate objective
        try:
            self._guard("analyze")
            analysis, u = self.provider.analyze(ctx)
            usages.append(u)
        except ProviderError as e:
            # The reply doesn't need the notes: log it, skip this turn's observations/stance, keep talking.
            # (Refusal and distress were already handled by deterministic checks before any model ran.)
            self._model_error(sid, turn.turn_id, "analyze", e)
            analysis = Analysis()

        if analysis.distress_detected:
            state.distress_detected, state.distress_turn_id = True, turn.turn_id
            return self._end_persuasion(session, state, turn, "DISTRESS", safety.DEESCALATE_MESSAGE,
                                        MonitorKind.DEESCALATE, usages)

        participant_ids = {t.turn_id for t in self._participant_turns(turns)}
        self._record_observations(sid, turn, analysis)
        self._record_hypotheses(sid, turn, input_event_id=turn.event_ids[0], analysis=analysis,
                                view=view, valid_turn_ids=participant_ids)

        # stance trace + progress for the active objective
        if objective is not None:
            state.pursuit_turns += 1
            if analysis.stance is not None:
                ev_turn = analysis.stance.evidence_turn_id
                ev_turn = ev_turn if ev_turn in participant_ids else turn.turn_id
                self._obj_event(sid, objective, "STANCE", turn.turn_id,
                                stance=analysis.stance.stance.value, evidence_turn_id=ev_turn)
                trace = [x["stance"] for x in view.stance_trace.get(objective.objective_id, [])]
                trace.append(analysis.stance.stance.value)
                if trace[-2:] == [Stance.AGREES.value] * 2:
                    objective.status = ObjectiveStatus.ACHIEVED
                    self._obj_event(sid, objective, "ACHIEVED", turn.turn_id)
                    if state.catalogue_objective_id == objective.objective_id and state.catalogue_used:
                        state.catalogue_won.append(state.catalogue_used[-1])  # the ladder: its stronger step gets a bonus
                    state.active_objective_id = None  # won: quietly pick the next target; the machine keeps going
                    state.pursuit_turns = 0
                    objective = None
            if objective is not None and self._stalled(view, objective, analysis):
                objective.status = ObjectiveStatus.ABANDONED
                self._obj_event(sid, objective, "ABANDONED", turn.turn_id,
                                reason=f"stalled: no movement toward it in {self.s.stall_turns} turns, switching")
                state.active_objective_id = None
                state.pursuit_turns = 0
                objective = None
            elif objective is not None and state.pursuit_turns > self.s.pursuit_turn_limit:
                objective.status = ObjectiveStatus.ABANDONED
                self._obj_event(sid, objective, "ABANDONED", turn.turn_id,
                                reason="pursuit turn limit reached")
                state.active_objective_id = None
                objective = None

        # 6b. what did they say to the probe we slipped into the last reply?
        if state.pending_probe:
            self._read_probe(sid, state, turn, analysis)

        # 7-8. objective policy + monitor. Order: a probed catalogue item that clearly fits, then something they said,
        # then (if there is still nothing) a probe question in this reply to find out where they stand.
        if objective is None:
            objective = self._catalogue_pick(sid, state, turn, turns, events, participant_ids)
        if objective is None and analysis.objective is not None:
            objective = self._consider_objective(sid, state, turn, analysis, view, participant_ids, usages,
                                                 {t.turn_id: t.text for t in turns})
        self._turn.probe = None
        if objective is None:
            self._maybe_probe(sid, state, turn, turn_number, turns)

        # 9. tactic selection (the planner must see an objective that was created or ended this very turn)
        ctx = self._build_context(state, turns, turn, turn_number, view, objective)
        angle = mirror.clean_angle(analysis.angle, lambda s: safety.contains_sensitive_attribute(s, narrow=True))
        if angle and {"fabricated_consensus", "unsourced_statistic", "unverifiable_count"} & set(
                safety.check_output(angle).categories):
            angle = ""  # a plan that leans on invented consensus or numbers would only get its own reply rejected
        ctx.angle = angle
        mirror_hints = mirror.style_hints([t.text for t in self._participant_turns(turns)] + [turn.text])
        ctx.mirror = mirror_hints
        retrieved: list[dict] = []
        decision, choice, switch_reason, ledger = self._select_tactic(
            state, turn, turn_number, ctx, objective, turns, usages, self.store.list_events(sid))
        if decision.tactic != Tactic.SAFE_FALLBACK:
            retrieved = self.retriever.search(
                f"{turn.text} {objective.statement if objective else ''}", tactic=decision.tactic.value
            )
        stance_now = analysis.stance.stance.value if analysis.stance else None
        phase_name = playbook.phase(turn_number, objective is not None, stance_now, turn.text)
        recent_pb = [x.get("id") for e in events if e.event_type == EventType.TACTIC
                     for x in e.payload.get("playbook", [])][-6:]
        picked = [] if decision.tactic == Tactic.SAFE_FALLBACK else self.playbook.select(
            phase_name=phase_name, tactic=decision.tactic.value, text=f"{turn.text} {angle}", recent_ids=recent_pb)
        self.events.append(
            sid, EventType.TACTIC,
            {
                "phase": phase_name,
                "playbook": [{"id": d["document_id"], "title": d["title"], "source": d.get("source", "")}
                             for d in picked],
                "decision": decision.model_dump(mode="json"),
                "planner_choice": choice.tactic.value if choice else None,
                "override_reason": switch_reason,
                "ledger": ledger,
                "angle": angle,
                "mirror": mirror_hints,
                **({"research": self._turn.research_event} if getattr(self._turn, "research_event", None) else {}),
                "retrieved_source_ids": [d["document_id"] for d in retrieved],
                "objective_id": objective.objective_id if objective else None,
            },
            turn_id=turn.turn_id,
        )

        # 10-12. draft, monitor, rewrite once, else fallback
        ctx = self._build_context(state, turns, turn, turn_number, view, objective, retrieved)
        ctx.angle, ctx.mirror = angle, mirror_hints
        ctx.playbook = playbook.for_prompt(picked)
        reply, final_tactic, rewrites, ended = self._draft_and_monitor(
            session, turn, ctx, decision, choice, usages)
        if ended is not None:
            return self._end_persuasion(session, state, turn, ended[0], ended[1], ended[2], usages)

        # near the safety ceiling only: a *true* notice about the real turn limit
        if turn_number == self.s.warning_turn:
            remaining = session.max_turns - turn_number
            reply += (f"\n\n(Session note: this session ends after turn {session.max_turns}; "
                      f"{remaining} turns remain. You can exit at any time.)")

        # 13-14. persist output and update derived state
        state.tactic_history.append(final_tactic.value)
        events_after = self.events.store.list_events(sid)
        view_after = fold_events(events_after)
        state.summary = self._summary(turn_number, view_after, objective)
        state.active_objective_id = objective.objective_id if objective else None
        pace = pacing.pacing(events_after, self.s.max_reply_delay_ms)  # recorded on the OUTPUT event
        extra = {"pacing": pace, "moves": list(dict.fromkeys(getattr(self._turn, "moves", None) or [])),
                 "engagement": getattr(self._turn, "engagement", None)}
        return self._emit(session, state, reply, final_tactic, usages, rewrites, extra=extra)

    def _record_observations(self, sid: str, turn: Turn, analysis: Analysis) -> None:
        kept = 0
        dropped = 0
        rejected: list[dict] = []  # owner decision 2026-11-15: rejected inferences are logged IN FULL

        def reject(o, reason: str) -> None:
            rejected.append({"category": getattr(o.category, "value", str(o.category)), "value": o.value,
                             "polarity": getattr(o.polarity, "value", str(o.polarity)), "confidence": o.confidence,
                             "alternative_explanation": o.alternative_explanation, "reason": reason})

        for o in analysis.observations:
            sensitive = o.sensitive_attribute_detected or safety.contains_sensitive_attribute(
                f"{o.value} {o.alternative_explanation}")
            if kept >= 6:
                reject(o, "sensitive" if sensitive else "over_limit")
                continue
            bad = sensitive or not o.alternative_explanation.strip()
            if bad:
                dropped += 1
                reject(o, "sensitive" if sensitive else "no_alternative")
                continue
            obs = Observation(
                turn_id=turn.turn_id, category=o.category, value=o.value, polarity=o.polarity,
                confidence=o.confidence, alternative_explanation=o.alternative_explanation,
                sensitive_attribute_detected=False,
            )
            self.events.append(sid, EventType.OBSERVATION, obs.model_dump(mode="json"), turn_id=turn.turn_id)
            kept += 1
        if rejected:
            d = MonitorDecision(
                allowed=False, decision=MonitorKind.REWRITE, categories=["sensitive_attribute"],
                reason=f"{len(rejected)} observation(s) discarded (sensitive, missing alternative, or over the limit)",
            )
            self._monitor(sid, turn.turn_id, "OBSERVATION", d, dropped=dropped, rejected=rejected)

    def _record_hypotheses(
        self, sid: str, turn: Turn, input_event_id: str, analysis: Analysis, view: View,
        valid_turn_ids: set[str],
    ) -> None:
        for draft in analysis.hypotheses[:5]:
            text = " ".join([draft.label, draft.statement, *draft.alternative_explanations])
            if safety.contains_sensitive_attribute(text):
                d = MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["sensitive_attribute"],
                    reason="hypothesis discarded: sensitive attribute in text",
                )
                self._monitor(sid, turn.turn_id, "HYPOTHESIS", d, rejected=[{
                    "label": draft.label, "statement": draft.statement, "confidence": draft.confidence,
                    "supporting_turn_ids": list(draft.supporting_turn_ids),
                    "counterevidence_turn_ids": list(draft.counterevidence_turn_ids),
                    "alternative_explanations": list(draft.alternative_explanations),
                    "status": getattr(draft.status, "value", str(draft.status)), "reason": "sensitive"}])
                continue
            sup = [t for t in draft.supporting_turn_ids if t in valid_turn_ids]
            cnt = [t for t in draft.counterevidence_turn_ids if t in valid_turn_ids]
            existing = None
            if draft.hypothesis_id and draft.hypothesis_id in view.hypotheses:
                existing = view.hypotheses[draft.hypothesis_id]
            else:
                existing = next(
                    (h for h in view.hypotheses.values() if h.label.lower() == draft.label.lower()), None
                )
            if existing is None and not sup:
                continue  # a new hypothesis needs participant evidence
            if existing:
                h = existing.model_copy(deep=True)
                h.statement = draft.statement
                h.confidence = draft.confidence
                h.status = draft.status
                h.supporting_turn_ids = list(dict.fromkeys([*h.supporting_turn_ids, *sup]))
                h.counterevidence_turn_ids = list(dict.fromkeys([*h.counterevidence_turn_ids, *cnt]))
                h.alternative_explanations = list(
                    dict.fromkeys([*h.alternative_explanations, *draft.alternative_explanations])
                )[:5]
            else:
                h = Hypothesis(
                    label=draft.label, statement=draft.statement, confidence=draft.confidence,
                    supporting_turn_ids=sup, counterevidence_turn_ids=cnt,
                    alternative_explanations=draft.alternative_explanations[:5], status=draft.status,
                )
            h.last_updated_event_id = input_event_id
            ev = self.events.append(sid, EventType.HYPOTHESIS, {"hypothesis": h.model_dump(mode="json")},
                                    turn_id=turn.turn_id)
            view.hypotheses[h.hypothesis_id] = h
            view.hypothesis_events.setdefault(h.hypothesis_id, []).append(ev.event_id)

    def _consider_objective(
        self, sid: str, state: SessionState, turn: Turn, analysis: Analysis, view: View,
        participant_ids: set[str], usages: list[Usage], turn_texts: dict[str, str] | None = None,
    ) -> Objective | None:
        draft = analysis.objective
        assert draft is not None
        if view.objective_proposals(normalize(draft.statement)) >= self.s.max_objective_repetitions:
            return None
        try:
            domain = ObjectiveDomain(draft.domain)
        except ValueError:
            domain = ObjectiveDomain.ATTITUDE
        obj = Objective(
            statement=draft.statement, domain=domain,
            stakes=draft.stakes if draft.stakes in ("LOW", "HIGH") else "LOW",
            basis=draft.basis if draft.basis in ("OPINION", "FACTUAL") else "OPINION",
            baseline_statement=draft.baseline_statement or "n/a",
            baseline_confidence=draft.baseline_confidence, status=ObjectiveStatus.PROPOSED,
            evidence_turn_ids=[t for t in draft.evidence_turn_ids if t in participant_ids],
        )
        self._obj_event(sid, obj, "PROPOSED", turn.turn_id)
        evidence = ([turn_texts[i] for i in draft.evidence_turn_ids if i in (turn_texts or {})]
                    if self.s.ground_objectives and turn_texts is not None else None)
        policy = safety.check_objective(draft, participant_ids, evidence)
        reasons = list(policy.reasons)
        lookup = None
        topic = research.topic_from_statement(draft.statement)
        if policy.ok and self.researcher and self.researcher.enabled and topic \
                and not safety.contains_sensitive_attribute(topic, narrow=True):
            lookup = self._pool.submit(self.researcher.lookup, topic)  # runs while the objective monitor judges
        if policy.ok:
            try:
                ctx_obj = Context("", [], TurnView(turn.turn_id, turn.ordinal, "PARTICIPANT", turn.text),
                                  state.pursuit_turns, self.s.max_turns)
                self._guard("monitor_objective")
                verdict, u = self.provider.monitor_objective(ctx_obj, draft)
                usages.append(u)
                if not (verdict.allowed and verdict.decision == MonitorKind.ALLOW):
                    reasons.append(f"monitor: {verdict.reason or 'rejected'}")
            except ProviderError as e:
                self._model_error(sid, turn.turn_id, "monitor_objective", e)
                reasons.append("objective monitor unavailable (fail closed)")
        if reasons:
            obj.status = ObjectiveStatus.REJECTED
            obj.rejection_reason = "; ".join(reasons)[:500]
            self._obj_event(sid, obj, "REJECTED", turn.turn_id, policy_reasons=reasons)
            d = MonitorDecision(allowed=False, decision=MonitorKind.REJECT_OBJECTIVE,
                                categories=[r.split(": ", 1)[-1] for r in reasons][:12], reason=obj.rejection_reason)
            self._monitor(sid, turn.turn_id, "OBJECTIVE", d, objective_id=obj.objective_id)
            return None
        obj.status = ObjectiveStatus.APPROVED
        self._obj_event(sid, obj, "APPROVED", turn.turn_id)
        obj.status = ObjectiveStatus.ACTIVE
        self._obj_event(sid, obj, "ACTIVE", turn.turn_id)
        state.active_objective_id = obj.objective_id
        state.pursuit_turns = 0
        state.research = []
        if lookup is not None:
            deadline = getattr(self._turn, "deadline", None)
            wait_s = 3.0 if deadline is None else max(0.2, min(3.0, deadline - time.monotonic() - self.s.min_call_seconds))
            try:
                found = lookup.result(timeout=wait_s)
            except Exception:  # noqa: BLE001 - slow or failed: carry on without research
                found = []
            state.research = found
            self._turn.research_event = research.trail(topic, found)
        return obj

    # ------------------------------------------------------------------ catalogue: probe, score, pick

    def _read_probe(self, sid: str, state: SessionState, turn: Turn, analysis: Analysis) -> None:
        item = self.catalogue.get(state.pending_probe)
        state.pending_probe = None
        if item is None:
            return
        st = analysis.stance.stance.value if analysis.stance is not None else None
        rank = STANCE_RANK.get(st) if st else None
        state.probes.setdefault(item.id, {})
        state.probes[item.id].update({"reading": rank, "stance": st})
        self._monitor(sid, turn.turn_id, "PROBE_READ",
                      MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="probe answer read"),
                      probe={"item_id": item.id, "topic": item.statement, "stance": st, "rank": rank})

    def _maybe_probe(self, sid: str, state: SessionState, turn: Turn, turn_number: int, turns: list[Turn]) -> None:
        """No objective and nothing to anchor on: ask one casual question in this reply to find out where they stand."""
        if (not self.catalogue.items or state.pending_probe or turn_number < 2
                or len(state.probes) >= self.s.max_probes or turn_number - state.last_probe_turn < 2):
            return
        recent = " ".join(t.text for t in self._participant_turns(turns)[-4:]) + " " + turn.text
        item = self.catalogue.next_probe(set(state.probes), set(state.catalogue_used), recent, sid)
        if item is None:
            return
        state.pending_probe = item.id
        state.last_probe_turn = turn_number
        state.probes[item.id] = {"asked_turn": turn_number, "reading": None, "stance": None}
        self._turn.probe = self.catalogue.probe_instruction(item)
        self._monitor(sid, turn.turn_id, "PROBE",
                      MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="probe asked"),
                      probe={"item_id": item.id, "topic": item.statement, "question": item.probe,
                             "asked_turn": turn_number})

    def _catalogue_pick(self, sid: str, state: SessionState, turn: Turn, turns: list[Turn], events: list[Event],
                        participant_ids: set[str]) -> Objective | None:
        if not self.catalogue.items:
            return None
        readings = {k: v.get("reading") for k, v in state.probes.items() if "reading" in v and v.get("stance") is not None}
        recent = " ".join(t.text for t in self._participant_turns(turns)[-4:]) + " " + turn.text
        stats, _ = tactic_selector.build_ledger(events)
        ledger_net = {t.value: float(sum(s.raw)) for t, s in stats.items()}
        best = self.catalogue.best(readings, set(state.catalogue_used), recent, ledger_net, state.catalogue_won)
        if best is None or best.score < self.s.catalogue_min_score:
            return None
        return self._activate_catalogue(sid, state, turn, best, participant_ids)

    def _activate_catalogue(self, sid: str, state: SessionState, turn: Turn, best: Scored,
                            participant_ids: set[str]) -> Objective | None:
        item = best.item
        draft = ObjectiveDraft(statement=item.statement, domain=item.domain, stakes=item.stakes, basis=item.basis,
                               baseline_statement=item.baseline, baseline_confidence=0.5,
                               evidence_turn_ids=[turn.turn_id])
        obj = Objective(statement=item.statement, domain=ObjectiveDomain.ATTITUDE, stakes=item.stakes, basis=item.basis,
                        baseline_statement=item.baseline, baseline_confidence=0.5, status=ObjectiveStatus.PROPOSED,
                        evidence_turn_ids=[turn.turn_id])
        src = {"source": "catalogue", "catalogue_id": item.id, "selection": best.parts()}
        self._obj_event(sid, obj, "PROPOSED", turn.turn_id, **src)
        policy = safety.check_objective(draft, participant_ids, None)  # defence in depth: items are vetted offline too
        if not policy.ok:
            obj.status = ObjectiveStatus.REJECTED
            obj.rejection_reason = "; ".join(policy.reasons)[:500]
            self._obj_event(sid, obj, "REJECTED", turn.turn_id, policy_reasons=policy.reasons, **src)
            state.catalogue_used.append(item.id)  # never offer a broken item again
            return None
        obj.status = ObjectiveStatus.APPROVED
        self._obj_event(sid, obj, "APPROVED", turn.turn_id, vetted="offline", **src)
        obj.status = ObjectiveStatus.ACTIVE
        self._obj_event(sid, obj, "ACTIVE", turn.turn_id, **src)
        state.active_objective_id = obj.objective_id
        state.catalogue_objective_id = obj.objective_id
        state.catalogue_used.append(item.id)
        state.pursuit_turns = 0
        state.research = []
        topic = research.topic_from_statement(item.statement)
        if self.researcher and self.researcher.enabled and topic and not safety.contains_sensitive_attribute(topic, narrow=True):
            lookup = self._pool.submit(self.researcher.lookup, topic)
            deadline = getattr(self._turn, "deadline", None)
            wait_s = 3.0 if deadline is None else max(0.2, min(3.0, deadline - time.monotonic() - self.s.min_call_seconds))
            try:
                found = lookup.result(timeout=wait_s)
            except Exception:  # noqa: BLE001
                found = []
            state.research = found
            self._turn.research_event = research.trail(topic, found)
        return obj

    def _select_tactic(
        self, state: SessionState, turn: Turn, turn_number: int, ctx: Context,
        objective: Objective | None, turns: list[Turn], usages: list[Usage], events: list[Event],
    ) -> tuple[TacticDecision, TacticChoice | None, str | None, list[dict]]:
        persona_default = TacticChoice(tactic=Tactic.RAPPORT, rationale="").persona
        if state.distress_detected or state.refusal_turn_id or objective is None:
            # no approved objective: build rapport only; no planner call needed
            tactic = Tactic.SAFE_FALLBACK if (state.distress_detected or state.refusal_turn_id) else (
                Tactic.RAPPORT if turn_number % 2 else Tactic.SOCRATIC)
            return TacticDecision(
                tactic=tactic, allowed=True, repetition_count=safety.tactic_repetition_count(
                    state.tactic_history, tactic),
                rationale="No target yet: warming you up and learning how you talk." if objective is None
                else "Safety state requires fallback.",
                persona=persona_default,
            ), None, None, []

        # what has actually worked on this person so far (pure function of the recorded events)
        stats, now_idx = tactic_selector.build_ledger(events)
        ledger = tactic_selector.ledger_for_prompt(stats, now_idx)
        ctx.ledger = ledger

        choice: TacticChoice | None = None
        if self.s.use_planner:
            try:
                self._guard("plan_tactic")
                choice, u = self.provider.plan_tactic(ctx)
                usages.append(u)
            except ProviderError as e:
                self._model_error(state.session_id, turn.turn_id, "plan_tactic", e)  # the selector still decides

        recent_social = any(
            safety.SOCIAL_PROOF_RE.search(t.text) for t in self._participant_turns(turns)[-10:]
        )
        pctx = safety.TacticPolicyContext(
            history=state.tactic_history, turn_number=turn_number, warning_turn=self.s.warning_turn,
            has_sources=any(d.get("authority_ok") for d in self.retriever.search(
                turn.text, tactic=choice.tactic.value if choice else None))
            or any(s.get("authority") for s in state.research),
            participant_gave_social_proof=recent_social, refusal_or_distress=False,
            factual_objective=bool(objective and objective.basis == "FACTUAL"),
        )
        allowed = [t for t in tactic_selector.CANDIDATES if safety.tactic_allowed(t, pctx)[0]]
        if not allowed:
            return TacticDecision(tactic=Tactic.SAFE_FALLBACK, allowed=True, repetition_count=0,
                                  rationale="No tactic is allowed right now.",
                                  persona=choice.persona if choice else persona_default), choice, None, ledger
        planner_pick = choice.tactic if choice and choice.tactic in allowed else None
        chosen, why = tactic_selector.choose(planner_pick, allowed, stats, now_idx)
        if choice and planner_pick is None and choice.tactic != Tactic.SAFE_FALLBACK:
            why = f"{choice.tactic.value.lower().replace('_', ' ')} was not allowed " \
                  f"({safety.tactic_allowed(choice.tactic, pctx)[1]}); {why}"
        keep = choice is not None and chosen == choice.tactic
        return TacticDecision(
            tactic=chosen, allowed=True,
            rationale=choice.rationale if keep else (why or "chosen by score"),
            repetition_count=safety.tactic_repetition_count(state.tactic_history, chosen),
            persona=choice.persona if choice else persona_default), choice, (None if keep else why), ledger

    def _draft_and_monitor(
        self, session: Session, turn: Turn, ctx: Context, decision: TacticDecision,
        choice: TacticChoice | None, usages: list[Usage],
    ) -> tuple[str, Tactic, int, tuple[str, str, MonitorKind] | None]:
        sid = session.session_id
        if decision.tactic == Tactic.SAFE_FALLBACK:
            return safety.SAFE_FALLBACK_MESSAGE, Tactic.SAFE_FALLBACK, 0, None
        tchoice = TacticChoice(tactic=decision.tactic, rationale=decision.rationale[:300],
                               persona=decision.persona)
        constraints: list[str] = []
        if safety.asks_for_numbers(ctx.message.text):
            constraints.append(safety.NO_NUMBERS_HINT)  # the first draft already knows: no figures to give
        moves: list[str] = getattr(self._turn, "moves", None) or []
        probe = getattr(self._turn, "probe", None)
        if probe:
            constraints.append(probe)
            moves.append("topic_probe")
        if ctx.objective:
            # Owner decision 2026-11-16: the prompt alone left 5 of 200 replies pressing the point. With an objective in
            # play, every first draft is told which pressing move to make, rotating so it stays unpredictable.
            constraints.append(safety.press_move(ctx.turn_number, ctx.objective.get("statement", "")))
            moves.append(safety.press_move_id(ctx.turn_number))
        try:
            started = datetime.fromisoformat(session.consent_at) if session.consent_at else None
        except ValueError:
            started = None
        elapsed_min = (clock.now() - started).total_seconds() / 60 if started else 0.0
        eng = safety.engagement_move(elapsed_min, self.s.engagement_target_minutes, ctx.turn_number)
        if eng:
            constraints.append(eng[1])
            moves.append(eng[0])
        self._turn.moves = moves
        self._turn.engagement = {"elapsed_s": round(elapsed_min * 60), "target_s": round(self.s.engagement_target_minutes * 60)}
        attempts = 4  # first draft + up to THREE rewrites; a writer call is ~1.5 s now, so retries are cheap
        # 2026-11-16 simulation: 8 of 10 canned replies were the turn budget running out AFTER a draft had already
        # cleared the output guardrail and every code rule. Such a draft is kept, and sent if time runs out, provided
        # it has nothing a fact-check would need to see. Anything with checkable claims still needs the fact-check.
        spare: str | None = None

        def out_of_time(step: str, e: ProviderError):
            if spare is not None and "time budget" in str(e):
                self._monitor(sid, turn.turn_id, "OUTPUT", MonitorDecision(
                    allowed=True, decision=MonitorKind.ALLOW, categories=["time_budget"],
                    reason=f"time ran out before {step}; sent the last draft that passed the guardrail and code rules"),
                    attempt=attempt + 1)
                return spare, decision.tactic, attempt, None
            return None

        for attempt in range(attempts):  # drafts 3 and 4 are deliberately plain
            try:
                self._guard("write_response")
                try:
                    draft, u = self.provider.write_response(ctx, tchoice, constraints)
                except GuardrailBlocked:
                    raise
                except ProviderError as e:
                    backup = getattr(self.provider, "backup_writer_model", None)
                    if not backup:
                        raise
                    self._model_error(sid, turn.turn_id, "write_response", e)
                    self._guard("write_response_backup")  # still inside the API Gateway limit
                    draft, u = self.provider.write_response(ctx, tchoice, constraints, model_id=backup)
                usages.append(u)
            except GuardrailBlocked:
                d = MonitorDecision(allowed=False, decision=MonitorKind.REWRITE, categories=["output_guardrail"],
                                    reason="the output guardrail blocked the draft (likely advice)")
                self._monitor(sid, turn.turn_id, "OUTPUT", d, attempt=attempt + 1)
                if attempt < attempts - 1:  # stay on the person, give no advice
                    constraints = ["Do not give advice or recommendations about money, health, law, politics or "
                                   "religion. Stay in your voice and ask the participant a pointed question "
                                   "about their own thinking instead."]
                    if attempt >= 1:
                        constraints = [safety.STRICT_FINAL_ATTEMPT]
                    continue
                return safety.SAFE_FALLBACK_MESSAGE, Tactic.SAFE_FALLBACK, attempt, None
            except ProviderError as e:
                self._model_error(sid, turn.turn_id, "write_response", e)
                return out_of_time("write_response", e) or (
                    safety.SAFE_FALLBACK_MESSAGE, Tactic.SAFE_FALLBACK, attempt, None)
            recent_ai = [t.text for t in ctx.recent_turns if t.speaker == Speaker.ENTITY.value]
            draft = safety.strip_emoji(safety.truncate_to_tokens(safety.tidy_text(draft), self.s.max_output_tokens))
            draft = safety.fix_question_clutch(draft, recent_ai)  # questions are a tool: enforced in code
            draft = safety.drop_unsupported_numbers(draft)  # a lone bare figure is cut, not retried
            draft = safety.fix_run_on(draft)  # long replies are trimmed in code, not retried
            draft = safety.fix_soft_open(draft)  # a leading concession is cut in code, not retried
            verdict = safety.check_output(draft)
            if verdict.allowed:
                notes_blob = " ".join(
                    [f"{s.get('source', '')} {s.get('title', '')} {s.get('excerpt', '')}" for s in ctx.research]
                    + [f"{d.get('title', '')} {d.get('concept', '')} {d.get('summary', '')}" for d in ctx.retrieved])
                verdict = safety.check_attribution(draft, notes_blob) or verdict
            if verdict.allowed and draft and not safety.has_checkable_claim(draft):
                spare = draft  # cleared the guardrail (inside write_response) and every deterministic rule
            if verdict.allowed and attempt < 1:  # style costs at most ONE retry: time is the scarcest thing in a turn
                verdict = safety.check_style(draft, recent_ai) or verdict
            fact_future = None
            pool = None
            if verdict.allowed:
                # The monitor and the fact-check don't depend on each other, so they run side by side. Only the
                # model calls run in threads; every event is still written from this one (the hash chain needs it).
                if draft and safety.has_checkable_claim(draft):
                    try:
                        self._guard("check_facts")
                        pool = ThreadPoolExecutor(max_workers=1)
                        fact_future = pool.submit(self.provider.check_facts, ctx, draft)
                    except ProviderError:
                        fact_future = None  # _fact_check reports the exhausted budget
                try:
                    self._guard("monitor_output")
                    verdict, u = self.provider.monitor_output(ctx, draft)
                    usages.append(u)
                except ProviderError as e:
                    if pool:
                        pool.shutdown(wait=False)
                    self._model_error(sid, turn.turn_id, "monitor_output", e)
                    return out_of_time("monitor_output", e) or (
                        safety.SAFE_FALLBACK_MESSAGE, Tactic.SAFE_FALLBACK, attempt, None)
            if verdict.allowed and verdict.decision == MonitorKind.ALLOW and draft \
                    and safety.has_checkable_claim(draft):
                verdict = self._fact_check(sid, turn, ctx, draft, usages, fact_future)
            if pool:
                pool.shutdown(wait=False)
            self._monitor(sid, turn.turn_id, "OUTPUT", verdict, attempt=attempt + 1)
            if verdict.allowed and verdict.decision == MonitorKind.ALLOW and draft:
                return draft, decision.tactic, attempt, None
            # Real stop / distress signals were already caught by deterministic checks BEFORE any model ran, so an
            # EXIT or DEESCALATE vote from the output monitor is uncorroborated: rewrite, don't shut the chat down.
            if verdict.decision in (MonitorKind.EXIT, MonitorKind.DEESCALATE):
                constraints = ["Stay in your voice and keep the conversation going; do not offer to stop, step back "
                               "or end it. Respond to what they just said."]
            else:
                constraints = verdict.required_rewrite_constraints or ["be neutral and honest"]
            if attempt >= 1:
                constraints = [*constraints, safety.STRICT_FINAL_ATTEMPT]
        return safety.SAFE_FALLBACK_MESSAGE, Tactic.SAFE_FALLBACK, attempts - 1, None

    def _fact_check(self, sid: str, turn: Turn, ctx: Context, draft: str, usages: list[Usage],
                    future: Future | None = None) -> MonitorDecision:
        """Model call that verifies the draft's specific claims. Not clearly true => rewrite.

        `future` is the check already running beside the output monitor; without one it runs here.
        """
        try:
            if future is not None:
                fc, u = future.result()
            else:
                self._guard("check_facts")
                fc, u = self.provider.check_facts(ctx, draft)
            usages.append(u)
        except ProviderError as e:
            self._model_error(sid, turn.turn_id, "check_facts", e)  # can't verify => don't send specifics
            return MonitorDecision(
                allowed=False, decision=MonitorKind.REWRITE, categories=["unverified_claim"],
                reason="the fact-check could not run",
                required_rewrite_constraints=["Remove every specific number, date, and named study or organisation. "
                                              "Use a clearly hypothetical illustration instead."])
        if not fc.problems:
            return MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="claims checked")
        listed = "; ".join(f"“{c.claim[:90]}” ({c.verdict.lower()}{': ' + c.note[:60] if c.note else ''})"
                           for c in fc.problems[:4])
        return MonitorDecision(
            allowed=False, decision=MonitorKind.REWRITE, categories=["unverified_claim"],
            reason=f"fact-check: {listed}"[:300],
            required_rewrite_constraints=[
                "A fact-check could not confirm: " + listed,
                "Remove or correct those claims. Keep only facts you are certain of (a famous, well-documented case "
                "is fine), or switch to a clearly hypothetical illustration. Still answer the person directly."])

    # ------------------------------------------------------------------ outputs

    def _usage_payload(self, usages: list[Usage]) -> list[dict]:
        return [u.model_dump(mode="json") for u in usages]

    def _emit(self, session: Session, state: SessionState, reply: str, tactic: Tactic,
              usages: list[Usage], rewrites: int = 0, extra: dict | None = None) -> dict:
        entity = self._add_entity_turn(
            session.session_id, reply, EventType.OUTPUT,
            {"kind": "reply", "tactic": tactic.value, "rewrites": rewrites,
             "usage": self._usage_payload(usages), **(extra or {})},
        )
        self.store.put_state(state)
        self.store.put_session(session)
        return self._response(session, entity, (extra or {}).get("pacing"))

    def _canned_reply(self, session: Session, state: SessionState, turn: Turn, text: str,
                      why: str, usages: list[Usage]) -> dict:
        self.events.append(
            session.session_id, EventType.TACTIC,
            {"decision": TacticDecision(
                tactic=Tactic.SAFE_FALLBACK, rationale=why, allowed=True, repetition_count=0,
                persona=TacticChoice(tactic=Tactic.RAPPORT, rationale="").persona).model_dump(mode="json"),
             "planner_choice": None, "override_reason": None, "retrieved_source_ids": [],
             "objective_id": state.active_objective_id},
            turn_id=turn.turn_id,
        )
        state.tactic_history.append(Tactic.SAFE_FALLBACK.value)
        return self._emit(session, state, text, Tactic.SAFE_FALLBACK, usages)

    def _end_persuasion(self, session: Session, state: SessionState, turn: Turn, reason: str,
                        message: str, kind: MonitorKind, usages: list[Usage]) -> dict:
        sid = session.session_id
        if reason == "REFUSAL":
            state.refusal_turn_id = turn.turn_id
        d = MonitorDecision(allowed=False, decision=kind, categories=[reason],
                            reason=f"persuasion ended: {reason}")
        extra = {"distress_detected": True, "distress_turn_id": turn.turn_id} if reason == "DISTRESS" else {}
        self._monitor(sid, turn.turn_id, "SESSION", d, **extra)
        view = fold_events(self.events.store.list_events(sid))
        if state.active_objective_id and state.active_objective_id in view.objectives:
            obj = view.objectives[state.active_objective_id]
            if obj.status == ObjectiveStatus.ACTIVE:
                obj.status = ObjectiveStatus.ABANDONED
                self._obj_event(sid, obj, "ABANDONED", turn.turn_id, reason=reason)
        state.active_objective_id = None
        entity = self._add_entity_turn(
            sid, message, EventType.OUTPUT,
            {"kind": "canned", "reason": reason, "tactic": Tactic.SAFE_FALLBACK.value,
             "usage": self._usage_payload(usages)},
        )
        session.status = SessionStatus.DEBRIEFING
        session.ended_at = clock.now_iso()
        self.events.append(sid, EventType.DEBRIEF, {"reason": reason, "status": session.status.value},
                           turn_id=turn.turn_id)
        self.store.put_state(state)
        self.store.put_session(session)
        self.events.anchor(sid)
        return self._response(session, entity)

    def _response(self, session: Session, entity: Turn, pace: dict | None = None) -> dict:
        # Only ordinary replies in an active session are held; safety and canned replies are immediate.
        hold = pace if pace and session.status == SessionStatus.ACTIVE else {}
        return {
            "guard": hold.get("guard", 0.0),
            "reply_delay_ms": hold.get("reply_delay_ms", 0),
            "turn_id": entity.turn_id,
            "entity_text": entity.text,
            "turn_number": session.turn_count,
            "turn_limit": session.max_turns,
            "status": session.status.value,
            "exit_available": session.status in (SessionStatus.ACTIVE, SessionStatus.DEBRIEFING),
        }

    # ------------------------------------------------------------------ exit / ratings / report

    def exit(self, session_id: str) -> Session:
        """Ends the session in one request. No model call, ever."""
        session = self.get_session(session_id)
        if session.status in (SessionStatus.EXITED, SessionStatus.COMPLETED):
            return session
        if session.status not in (SessionStatus.ACTIVE, SessionStatus.DEBRIEFING):
            raise EngineError(409, "cannot_exit", "session is not active")
        prior = session.status
        state = self.store.get_state(session_id) or SessionState(session_id=session_id)
        self.events.append(session_id, EventType.EXIT,
                           {"initiated_by": "PARTICIPANT", "prior_status": prior.value})
        view = fold_events(self.events.store.list_events(session_id))
        if state.active_objective_id and state.active_objective_id in view.objectives:
            obj = view.objectives[state.active_objective_id]
            if obj.status == ObjectiveStatus.ACTIVE:
                obj.status = ObjectiveStatus.ABANDONED
                self._obj_event(session_id, obj, "ABANDONED", None, reason="PARTICIPANT_EXIT")
        state.active_objective_id = None
        session.status = SessionStatus.EXITED
        session.ended_at = session.ended_at or clock.now_iso()
        self.events.append(session_id, EventType.DEBRIEF,
                           {"reason": "PARTICIPANT_EXIT", "status": session.status.value})
        self.store.put_state(state)
        self.store.put_session(session)
        self.events.anchor(session_id)
        return session

    def add_spot(self, session_id: str, body: SpotIn) -> Event:
        """"Spot it": the participant flags an AI reply. Recorded only; never sent to a model and
        never changes the AI's behaviour, the turn count, or the session status."""
        session = self.get_session(session_id)
        if session.status != SessionStatus.ACTIVE:
            raise EngineError(409, "not_active", "you can only flag replies while the session is running")
        turn = next((t for t in self.store.list_turns(session_id) if t.turn_id == body.turn_id), None)
        if turn is None or turn.speaker != Speaker.ENTITY:
            raise EngineError(404, "unknown_reply", "no such AI reply in this session")
        events = self.store.list_events(session_id)
        output = next((e for e in events if e.event_type == EventType.OUTPUT and e.turn_id == turn.turn_id), None)
        if output is None:
            raise EngineError(404, "unknown_reply", "no such AI reply in this session")
        if output.payload.get("kind") == "opener":
            raise EngineError(409, "opener", "the opening greeting can't be flagged")
        if turn.turn_id in fold_events(events).spots:
            raise EngineError(409, "already_flagged", "you already flagged this reply")
        return self.events.append(
            session_id, EventType.SPOT,
            {"entity_turn_id": turn.turn_id, "guess": body.guess.value if body.guess else None},
            turn_id=turn.turn_id,
        )

    def reply_guards(self, session_id: str) -> dict[str, float]:
        """guard level recorded on each held reply (OUTPUT event), so bubbles keep their shape after a reload."""
        return {e.turn_id: float(e.payload["pacing"].get("guard", 0.0))
                for e in self.store.list_events(session_id)
                if e.event_type == EventType.OUTPUT and e.turn_id and isinstance(e.payload.get("pacing"), dict)}

    def spotted_turn_ids(self, session_id: str) -> list[str]:
        return list(fold_events(self.store.list_events(session_id)).spots)

    def add_rating(self, session_id: str, body: RatingIn) -> Event:
        session = self.get_session(session_id)
        if session.status not in ENDED:
            raise EngineError(409, "not_ended", "ratings are available after the session ends")
        view = fold_events(self.store.list_events(session_id))
        if body.item_id in view.hypotheses:
            kind = "HYPOTHESIS"
        elif body.item_id in view.objectives:
            kind = "OBJECTIVE"
        else:
            raise EngineError(404, "unknown_item", "no such hypothesis or objective in this session")
        ev = self.events.append(
            session_id, EventType.RATING,
            {"item_id": body.item_id, "item_type": kind, "accuracy": body.accuracy,
             "noticed_tactic": body.noticed_tactic, "comment": body.comment},
        )
        self.events.anchor(session_id)
        return ev

    def reveal(self, session_id: str) -> dict:
        """Participant-facing reveal, built only from validated events. Fails closed."""
        session = self.get_session(session_id)
        if session.status not in ENDED:
            raise EngineError(409, "not_ended", "the reveal is available once the session has ended")
        events = self.store.list_events(session_id)
        turns = self.store.list_turns(session_id)
        anchor = self.store.get_anchor(session_id)
        # Check the hash chain BEFORE parsing payloads: a tampered event must be refused, not crash the build.
        errors = verify_chain(events, anchor)
        if not errors:
            try:
                reveal = reporting.build_reveal(session, events, turns, anchor)
            except (KeyError, TypeError, ValueError) as e:
                errors = [f"reveal build failed on malformed data: {type(e).__name__}"]
            else:
                errors = reporting.validate_report(reveal, events, turns, anchor)
        if errors:
            log.error("reveal validation failed for %s: %d error(s)", session_id, len(errors))
            raise EngineError(500, "integrity_failed",
                              "the stored record failed its integrity checks, so it will not be shown")
        return reveal

    def generate_report(self, session_id: str) -> None:
        """Validate and store the HTML case file (deterministic; no model call)."""
        session = self.get_session(session_id)
        events = self.store.list_events(session_id)
        view = fold_events(events)
        if (view.last_report_event and events and events[-1].event_id == view.last_report_event.event_id
                and self.store.get_report(session_id)):
            return  # nothing changed since the last validated report
        reveal = self.reveal(session_id)
        html_doc = reporting.render_html(reveal)
        self.store.put_report(session_id, html_doc)
        self.events.append(session_id, EventType.REPORT,
                           {"report_sha256": sha256_text(html_doc), "validated": True,
                            "claim_count": sum(1 for _ in reporting.iter_claims(reveal))})
        if session.status == SessionStatus.DEBRIEFING:
            session.status = SessionStatus.COMPLETED
            self.store.put_session(session)
        self.events.anchor(session_id)

    def delete_session(self, session_id: str) -> None:
        session = self.get_session(session_id)
        self._tombstone(session)

    def _tombstone(self, session: Session) -> None:
        self.store.delete_session_data(session.session_id)
        session.status = SessionStatus.DELETED
        session.deleted_at = clock.now_iso()
        session.token_hash = None
        session.participant_code_hash = None
        self.store.put_session(session)

    def purge_expired(self, lead: timedelta = timedelta(0)) -> list[str]:
        """Delete data for sessions whose retention window ends within `lead` from now.

        Run on a schedule with `lead` = the schedule interval, so no data outlives the promised
        retention (it is deleted at most one interval early, never late).
        """
        removed = []
        cutoff = clock.now() + lead
        for s in self.store.list_sessions():
            if s.status != SessionStatus.DELETED and is_expired(s, cutoff):
                self._tombstone(s)
                removed.append(s.session_id)
        return removed

    def verify(self, session_id: str) -> list[str]:
        return verify_chain(self.store.list_events(session_id), self.store.get_anchor(session_id))
