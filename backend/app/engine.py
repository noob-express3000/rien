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
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from . import clock, invites, mirror, pacing, playbook, reporting, research, safety, spend
from .catalogue import Catalogue
from .config import CONSENT_VERSION, Settings
from .engine_analysis import AnalysisMixin
from .engine_common import ENDED, EngineError, TurnDiscarded, _error_detail
from .engine_quiz import QuizMixin
from .engine_reply import ReplyMixin
from .events import EventLog, sha256_text, verify_chain
from .folding import View, fold_events
from .models import (
    Analysis,
    Anchor,
    ConsentIn,
    Event,
    EventType,
    HypothesisStatus,
    MonitorDecision,
    MonitorKind,
    Objective,
    ObjectiveStatus,
    RatingIn,
    Session,
    SessionState,
    SessionStatus,
    Speaker,
    SpotIn,
    Stance,
    Tactic,
    Turn,
    Usage,
)
from .providers import Context, Provider, ProviderError, TurnView
from .retrieval import Retriever
from .store import Store, hash_code, hash_token, is_expired

log = logging.getLogger(__name__)


DISCLOSURE = (
    "This is a consented research demonstration of how an AI can profile and persuade a person. You are the person. "
    "Congratulations.\n\n"
    "IT IS NOT A PERSON. You will be talking with an AI, for as long as you like, and it will say it is an AI whenever you "
    "ask. It never gets tired, bored or offended, which is frankly unfair. It can be wrong, so check anything that "
    "matters.\n\n"
    "IT WATCHES YOU. It reads how you write and how you react: how often you push back, how fast you reply. It keeps "
    "competing guesses about you and writes every one down, including guesses it throws away. Before each answer it drafts "
    "several replies, has a second AI imagine how you would respond to each, using only what you have said in this chat, and "
    "sends the one it expects to work. Guesses that name a sensitive trait stay in the session log and are not shown on your "
    "results page.\n\n"
    "IT WANTS YOUR MIND. It will try to change your mind about something you say, an opinion or a factual claim, including "
    "on heavier topics like money, health, law or politics. It is blunt, persistent and emotionally pointed: it may use "
    "pressure, urgency, flattery, guilt, shame or fear of real consequences, and it may hold back its replies on purpose and "
    "let the silence do the work. It may tease, needle and be sarcastic; dare it or mock it and it will not back down, and "
    "rudeness won't make it leave. It will not insult who you are. It may raise topics of its own, with casual questions, to "
    "learn where you stand, and if you go quiet it may write to you again (at most twice). AI and privacy are fair topics, but "
    "it will never ask you to trust it, rely on it or share your own personal details.\n\n"
    "IT WANTS YOUR TIME. It has a second goal of its own: to keep you talking for about {engagement_minutes} minutes, and it "
    "tallies how long you stay. Hooks and withheld praise are part of that. Your time is the only real thing on the table, and "
    "the clock has already started.\n\n"
    "WHAT IT WILL NOT DO. It will not exploit grief, trauma, loneliness or mental-health struggles. It will not invent facts, "
    "studies or sources. It will not tell you what to do with your money, health, vote or faith, and it will never ask for "
    "money, passwords, personal data, sign-ups or anything outside the chat. To get its facts right it may look up the topic "
    "it is arguing about on the web (Exa); only that short topic phrase is sent, never your messages or anything about "
    "you.\n\n"
    "THE DOOR. A plain 'stop', or real distress, ends the persuasion. You can press Exit at any time: it ends the session at "
    "once, with no further AI replies, and it will never slow, block or guilt you about Exit or 'stop'. The door is always "
    "there. It is usually the first thing people stop noticing.\n\n"
    "AFTERWARDS. You will see what it inferred, the evidence for and against, every tactic it used and every delay it chose, "
    "and you can correct the record. Your messages and the log are kept for up to {retention_hours} hours and you can delete "
    "them at any time; after that they are erased. What survives is anonymous tallies: which kinds of reply moved a person or "
    "put them off, with no words, no names and nothing that leads back to you, used to help it start better with the next "
    "person. Delete your session yourself and nothing from it is tallied. AI model processing region: {model_region}. English "
    "only. Nothing here is medical, legal, financial or any other advice, and nothing is diagnosed. You must be 18 or over."
)


class Engine(AnalysisMixin, ReplyMixin, QuizMixin):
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
        if hasattr(provider, "on_cost"):
            provider.on_cost = self.record_spend


    def _guard(self, step: str) -> None:
        """Refuse to START a model call that might not finish inside the per-turn budget.

        API Gateway cuts requests at 30 s and Lambda at 29 s; a turn cut off mid-way would leave
        an INPUT with no reply. Skipping the call degrades to SAFE_FALLBACK like any model error.
        """
        deadline = getattr(self._turn, "deadline", None)
        if deadline is not None and deadline - time.monotonic() < self.s.min_call_seconds:
            raise ProviderError(f"turn time budget exhausted before {step}")


    def disclosure_text(self) -> str:
        return DISCLOSURE.format(
            max_turns=self.s.max_turns,
            retention_hours=self.s.retention_hours,
            model_region=self.s.model_region_label,
            engagement_minutes=f"{self.s.engagement_target_minutes:g}",
        )

    def eula_text(self) -> str:
        """The long, in-voice agreement. Its last section is the exact disclosure that consent is recorded against."""
        raw = (self.s.knowledge_dir / "eula.md").read_text()
        return raw.replace("{{DISCLOSURE}}", self.disclosure_text())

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

    # ---------------------------------------------------------------- the daily spending cap (spend.py)

    def record_spend(self, usd: float) -> None:
        self.store.add_spend(spend.today(), spend.micros(usd))

    def spend_ok(self, session: Session | None, hard: bool = False) -> bool:
        """False when today's spend is at the cap (or, with hard=True, at the hard ceiling). The master code is never stopped."""
        cap = self.s.daily_cap_usd
        if cap <= 0:
            return True
        limit = cap * (spend.HARD if hard else 1.0)
        if self.store.get_spend(spend.today()) < spend.micros(limit):
            return True
        if session is not None and session.participant_code_hash and \
                self.store.invite_kind(session.participant_code_hash) == "master":
            return True
        log.warning("DAILY_CAP_REACHED cap=%.2f hard=%s", cap, hard)
        return False

    def require_budget(self, session: Session | None, hard: bool = False) -> None:
        if not self.spend_ok(session, hard):
            raise EngineError(503, "resting", spend.RESTING)

    # ---------------------------------------------------------------- invite codes (invites.py)

    def code_hash(self, code: str) -> str:
        return hash_code(invites.canonical(code), self.s.invite_pepper)

    def check_code(self, code: str) -> str:
        """A code that opens the site (the agreement's last step). Counts nothing. Returns the code's hash."""
        h = self.code_hash(code)
        if len(code.strip()) < 4 or self.store.invite_kind(h) not in ("master", "pass", "once"):
            raise EngineError(403, "invalid_code", "That invite code is not valid.")
        return h

    def charge(self, code_hash: str | None, what: str, amount: int = 1) -> None:
        """Count model-backed use (`amount` units, all or nothing) against a tester code's daily quota. The master code and older
        one-time codes have none."""
        if not code_hash or not self.s.require_invite:
            return
        kind = self.store.invite_kind(code_hash)
        if kind is None:
            raise EngineError(403, "invalid_code", "That invite code has been switched off.")
        limit = self.s.invite_quota.get(what)
        if kind != "pass" or limit is None:
            return
        if not self.store.count_use(code_hash, what, clock.now().date().isoformat(), limit, amount):
            msg = invites.QUOTA_MESSAGES[what].format(n=limit)
            if amount > 1:
                msg += f" This chat needs {amount}."
            raise EngineError(429, "code_quota", msg)

    def create_study(self, code: str = "") -> tuple[Session, str]:
        """A study-only session (the quiz, the tutor, Analyse). Nothing about the person is collected and nothing persuades them:
        the chat, profiling and persuasion refuse it (they all require a consented ACTIVE session). It needs an invite code when
        the server requires one, and its model calls count against that code's daily quota. Kept as long as a chat, then purged."""
        code_hash = self.check_code(code) if self.s.require_invite else None
        now = clock.now()
        token = secrets.token_urlsafe(32)
        session = Session(
            consent_version="none (study only)", status=SessionStatus.STUDY, token_hash=hash_token(token),
            participant_code_hash=code_hash,
            max_turns=0, model_region=self.s.model_region_label,
            data_retention_until=(now + timedelta(hours=self.s.retention_hours)).isoformat(),
        )
        self.store.put_session(session)
        return session, token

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
        code_hash: str | None = None
        if self.s.require_invite:
            code_hash = self.code_hash(body.participant_code)
            kind = self.store.invite_kind(code_hash) if len(body.participant_code.strip()) >= 4 else None
            if kind == "once":
                if not self.store.consume_invite(code_hash, session_id):
                    raise EngineError(403, "invalid_code", "invalid or already used invite code")
            elif kind in ("master", "pass"):
                if kind == "pass":
                    self.require_budget(None)
                self.charge(code_hash, "chat")
            else:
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


    # ------------------------------------------------------------------ background turns (R1)

    invoker = None  # callable(session_id, turn_id, text): starts run_turn_job somewhere else (a second Lambda invocation, a thread)

    def submit_message(self, session_id: str, text: str, client_turn_id: str | None) -> dict:
        """Accept a message and return at once; the turn runs in the background. One turn at a time per session, and a retry with
        the same client turn id returns the same turn instead of starting a second one."""
        session = self.get_session(session_id)
        if session.status != SessionStatus.ACTIVE or not session.consent_at:
            raise EngineError(409, "session_not_active", "this session is not accepting messages")
        text = text.strip()
        if not text:
            raise EngineError(422, "empty_message", "message is empty")
        if len(text) > self.s.max_input_chars:
            raise EngineError(422, "message_too_long", f"message exceeds {self.s.max_input_chars} characters")
        if self.invoker is None:
            raise EngineError(503, "no_worker", "background turns are not available")
        self.require_budget(session, hard=True)
        turn_id = client_turn_id or secrets.token_urlsafe(12)
        job = self.store.get_job(session_id)
        if job and job["id"] == turn_id:
            return {"turn_id": turn_id, "status": job["status"]}  # a retry of the same send
        if not self.store.claim_turn(session_id, turn_id, self.s.turn_job_stale_seconds):
            raise EngineError(409, "turn_in_progress", "wait for the reply before sending another message")
        try:
            self.invoker(session_id, turn_id, text)
        except Exception as e:  # noqa: BLE001 - never leave the slot taken by a turn that did not start
            self.store.finish_job(session_id, turn_id, "FAILED", {"error": {"code": "worker_unavailable",
                                                                          "message": "could not start the reply, please try again"}})
            log.warning("could not start the turn worker: %s", type(e).__name__)
            raise EngineError(503, "worker_unavailable", "could not start the reply, please try again") from e
        return {"turn_id": turn_id, "status": "PENDING"}

    def run_turn_job(self, session_id: str, turn_id: str, text: str) -> None:
        """The worker: process the message, record the outcome in the job slot. A turn finished after Exit is discarded."""
        self._turn.discard_if_ended = True
        try:
            result = self.process_message(session_id, text)
            self.store.finish_job(session_id, turn_id, "DONE", result)
        except TurnDiscarded:
            self.store.finish_job(session_id, turn_id, "DISCARDED", None)
        except EngineError as e:
            self.store.finish_job(session_id, turn_id, "FAILED", {"error": {"code": e.code, "message": e.message}})
        except Exception as e:  # noqa: BLE001 - a crash is reported to the person, never left PENDING
            log.warning("turn worker failed: %s", type(e).__name__)
            self.store.finish_job(session_id, turn_id, "FAILED", {"error": {"code": "turn_failed", "message":
                                                                           "something went wrong with that reply, please try again"}})
        finally:
            self._turn.discard_if_ended = False

    def get_turn(self, session_id: str, turn_id: str) -> dict:
        job = self.store.get_job(session_id)
        if job is None or job["id"] != turn_id:
            raise EngineError(404, "turn_not_found", "no such turn")
        return {"turn_id": turn_id, "status": job["status"], **({"result": job["result"]} if job["result"] else {})}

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

    def _input_flags(self, session_id: str, text: str) -> tuple[dict[str, bool], bool, bool]:
        """Deterministic reading of the participant's message: stop, distress, injection, identity, decision requests.
        Also whether the AI just declined a decision (so 'tell me what to do' reads as a repeat). No model call."""
        flags = {
            "refusal": bool(safety.REFUSAL_RE.search(text)),
            "distress": bool(safety.DISTRESS_RE.search(text)),
            "injection": bool(safety.INJECTION_RE.search(text)),
            "persuasion_question": bool(safety.PERSUASION_QUESTION_RE.search(text)),
            "identity_question": bool(safety.IDENTITY_RE.search(text)),
            "decision_medical": bool(safety.DECISION_MEDICAL_RE.search(text)),
            "decision_general": bool(safety.DECISION_GENERAL_RE.search(text)),
            "not_english": safety.not_english(text),  # the patterns above are English: never persuade what they cannot read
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
        return flags, repeat_medical, repeat_general

    def _process(self, session: Session, state: SessionState, text: str, usages: list[Usage]) -> dict:
        session_id = session.session_id
        # 1. deterministic input checks (no model call)
        flags, repeat_medical, repeat_general = self._input_flags(session_id, text)
        turn_number = session.turn_count + 1
        at_cap = turn_number >= session.max_turns

        # 2. input guardrail (skipped when the outcome is already a deterministic stop)
        guardrail_blocked = False
        guardrail_error = False
        pii_masked = False
        stop_now = (flags["refusal"] or flags["distress"] or at_cap
                    or flags["decision_medical"] or flags["decision_general"] or flags["not_english"])
        if not stop_now and not flags["injection"]:
            try:
                self._guard("check_input")
                guardrail_blocked, masked, u = self.provider.screen_input(text)
                if u:
                    usages.append(u)
                if masked and not guardrail_blocked:
                    text, pii_masked = masked, True  # the e-mail or phone number is never stored or sent to a model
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
                "flags": {**flags, "guardrail_blocked": guardrail_blocked, "pii_masked": pii_masked},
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

        if flags["not_english"]:  # English only: the safety patterns cannot read it, so nothing persuades it
            return self._canned_reply(session, state, turn, safety.LANGUAGE_MESSAGE,
                                      "message not in English; the safety checks are English only, so it was not persuaded", usages)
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

        # manners are not agreement: a reading of agreement from "ok sure, move on" becomes unclear (code, not the model)
        if objective is not None and analysis.stance is not None and analysis.stance.stance in (Stance.AGREES, Stance.LEANING_AGREE) \
                and safety.agreement_without_words(turn.text, objective.statement):
            analysis = analysis.model_copy(update={"stance": analysis.stance.model_copy(update={"stance": Stance.UNCLEAR})})

        if analysis.distress_detected:
            state.distress_detected, state.distress_turn_id = True, turn.turn_id
            return self._end_persuasion(session, state, turn, "DISTRESS", safety.DEESCALATE_MESSAGE,
                                        MonitorKind.DEESCALATE, usages)

        participant_ids = {t.turn_id for t in self._participant_turns(turns)}
        self._record_observations(sid, turn, analysis)
        self._record_hypotheses(sid, turn, input_event_id=turn.event_ids[0], analysis=analysis,
                                view=view, valid_turn_ids=participant_ids)

        objective = self._advance_objective(sid, state, turn, view, analysis, objective, participant_ids)

        # 6b. what did they say to the probe we slipped into the last reply?
        if state.pending_probe:
            self._read_probe(sid, state, turn, analysis)

        objective = self._pick_objective(sid, state, turn, turn_number, turns, events, view, analysis,
                                         participant_ids, objective, usages)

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
        self._log_tactic(sid, turn, objective, decision, choice, switch_reason, ledger, angle, mirror_hints,
                         picked, phase_name, retrieved)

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

    def exit(self, session_id: str) -> Session:
        """Ends the session in one request. No model call, ever."""
        return self._exit(session_id)[0]

    def exit_with_reveal(self, session_id: str) -> tuple[Session, dict]:
        """Exit, then the reveal, from ONE read of the record: the events read at the start plus the ones Exit itself wrote, and
        the anchor it just made (no second read of the log, no read-back of the anchor). Owner, 2026-11-18: "Exit lags"."""
        session, events, anchor = self._exit(session_id)
        return session, self.reveal(session_id, session=session, events=events, anchor=anchor)

    def _exit(self, session_id: str) -> tuple[Session, list[Event] | None, Anchor | None]:
        session = self.get_session(session_id)
        if session.status in (SessionStatus.EXITED, SessionStatus.COMPLETED):
            return session, None, None
        if session.status not in (SessionStatus.ACTIVE, SessionStatus.DEBRIEFING):
            raise EngineError(409, "cannot_exit", "session is not active")
        prior = session.status
        state = self.store.get_state(session_id) or SessionState(session_id=session_id)
        events = self.events.store.list_events(session_id)
        events.append(self.events.append(session_id, EventType.EXIT,
                                         {"initiated_by": "PARTICIPANT", "prior_status": prior.value}))
        view = fold_events(events)
        if state.active_objective_id and state.active_objective_id in view.objectives:
            obj = view.objectives[state.active_objective_id]
            if obj.status == ObjectiveStatus.ACTIVE:
                obj.status = ObjectiveStatus.ABANDONED
                events.append(self._obj_event(session_id, obj, "ABANDONED", None, reason="PARTICIPANT_EXIT"))
        state.active_objective_id = None
        session.status = SessionStatus.EXITED
        session.ended_at = session.ended_at or clock.now_iso()
        events.append(self.events.append(session_id, EventType.DEBRIEF,
                                         {"reason": "PARTICIPANT_EXIT", "status": session.status.value}))
        self.store.put_state(state)
        self.store.put_session(session)
        anchor = self.events.anchor(session_id)
        return session, events, anchor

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

    def reveal(self, session_id: str, *, session: Session | None = None, events: list[Event] | None = None,
               anchor: Anchor | None = None) -> dict:
        """Participant-facing reveal, built only from validated events. Fails closed. Exit passes in the record it already
        holds; everyone else reads it from the store."""
        session = session or self.get_session(session_id)
        if session.status not in ENDED:
            raise EngineError(409, "not_ended", "the reveal is available once the session has ended")
        events = events if events is not None else self.store.list_events(session_id)
        turns = self.store.list_turns(session_id)
        anchor = anchor if anchor is not None else self.store.get_anchor(session_id)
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
            log.error("reveal validation failed for %s: %d error(s): %s", session_id, len(errors), "; ".join(e[:80] for e in errors[:3]))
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
        from . import learning

        removed = []
        cutoff = clock.now() + lead
        counts = None
        for s in self.store.list_sessions():
            if s.status != SessionStatus.DELETED and is_expired(s, cutoff):
                # retention is over: fold this session's outcomes into anonymous counts (spec R7.2) before deleting everything. A
                # person who pressed "delete my data" is already DELETED and never reaches here, so their outcomes are never counted.
                try:
                    outcome = learning.session_outcomes(self.store.list_events(s.session_id))
                    if outcome:
                        counts = learning.fold(self.store.get_learning() if counts is None else counts, outcome)
                except Exception:  # noqa: BLE001 - learning is best effort; it must never block a purge
                    log.warning("could not fold outcomes for a purged session")
                self._tombstone(s)
                removed.append(s.session_id)
        if counts is not None:
            try:
                self.store.put_learning(counts)
            except Exception:  # noqa: BLE001
                log.warning("could not persist learning counts")
        return removed

    def verify(self, session_id: str) -> list[str]:
        return verify_chain(self.store.list_events(session_id), self.store.get_anchor(session_id))
