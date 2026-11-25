"""Writing the reply and the ways a turn ends: draft, check, repair, fall back, and end persuasion. A mixin: it
relies on the attributes Engine sets in __init__.
"""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime

from . import clock, safety
from .engine_common import EngineError, TurnDiscarded
from .folding import fold_events
from .models import (
    EventType,
    MonitorDecision,
    MonitorKind,
    ObjectiveStatus,
    Session,
    SessionState,
    SessionStatus,
    Speaker,
    Tactic,
    TacticChoice,
    TacticDecision,
    Turn,
    Usage,
)
from .providers import Context, GuardrailBlocked, ProviderError
from .safety import referee

log = logging.getLogger(__name__)


class ReplyMixin:
    def nudge(self, session_id: str) -> dict | None:
        """The participant has gone quiet: send ONE short follow-up, at most `max_nudges` per silence.

        Never when the last turn is theirs, after distress, or sooner than `nudge_min_gap_seconds` after the reply.
        A nudge is short, so it skips the model monitor and fact-check; it still goes through the output guardrail (inside
        the writer call), every code rule, and it is dropped (None) if it has anything checkable in it.
        """
        session = self.get_session(session_id)
        if session.status != SessionStatus.ACTIVE or not session.consent_at:
            raise EngineError(409, "session_not_active", "this session is not accepting nudges")
        state = self.store.get_state(session_id) or SessionState(session_id=session_id)
        if state.distress_detected or not self.spend_ok(session):
            return None
        turns = sorted(self.store.list_turns(session_id), key=lambda t: t.ordinal)
        if not turns or turns[-1].speaker != Speaker.ENTITY:
            return None
        trailing = 0
        for t in reversed(turns):
            if t.speaker != Speaker.ENTITY:
                break
            trailing += 1
        last_participant = next((t for t in reversed(turns) if t.speaker == Speaker.PARTICIPANT), None)
        if last_participant is None or trailing - 1 >= self.s.max_nudges:
            return None
        idle_s = (clock.now() - datetime.fromisoformat(turns[-1].created_at)).total_seconds()
        if idle_s < self.s.nudge_min_gap_seconds:
            return None
        self._turn.deadline = time.monotonic() + self.s.turn_budget_seconds
        self._turn.moves = []
        try:
            view = fold_events(self.store.list_events(session_id))
            objective = view.objectives.get(state.active_objective_id) if state.active_objective_id else None
            if objective and objective.status != ObjectiveStatus.ACTIVE:
                objective = None
            ctx = self._build_context(state, turns, last_participant, session.turn_count, view, objective)
            tchoice = TacticChoice(tactic=Tactic.PERSISTENCE, rationale="they went quiet; pull them back",
                                   persona=TacticChoice(tactic=Tactic.RAPPORT, rationale="").persona)
            self._guard("write_response")
            draft, u = self.provider.write_response(ctx, tchoice, [safety.NUDGE_HINT])
        except (GuardrailBlocked, ProviderError) as e:
            if isinstance(e, ProviderError) and not isinstance(e, GuardrailBlocked):
                self._model_error(session_id, None, "write_response", e)
            return None
        finally:
            self._turn.deadline = None
        recent_ai = [t.text for t in turns if t.speaker == Speaker.ENTITY]
        draft = self._repair(draft, recent_ai)
        verdict = self._code_verdict(draft, ctx)
        style = safety.check_style(draft, recent_ai[-3:])
        repeats = style is not None and "repetition" in style.categories
        if not verdict.allowed or not draft or safety.has_checkable_claim(draft) or len(draft.split()) > 30 or repeats:
            return None
        entity = self._add_entity_turn(
            session_id, draft, EventType.OUTPUT,
            {"kind": "nudge", "tactic": Tactic.PERSISTENCE.value, "nudge_index": trailing,
             "idle_s": round(idle_s), "moves": ["idle_nudge"], "usage": self._usage_payload([u])})
        return {"turn_id": entity.turn_id, "entity_text": entity.text, "nudge_index": trailing}

    def _first_draft_constraints(self, session: Session, ctx: Context) -> list[str]:
        """What the writer is told on the first draft: no figures if they asked for proof, a probe question, a pressing
        move, an engagement move. The chosen moves and the engagement tally are recorded for the reveal."""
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
        return constraints

    def _write(self, sid: str, turn: Turn, ctx: Context, tchoice: TacticChoice, constraints: list[str]):
        """One draft from the primary writer; if that fails (not a guardrail block), one from the backup writer."""
        self._guard("write_response")
        try:
            return self.provider.write_response(ctx, tchoice, constraints)
        except GuardrailBlocked:
            raise
        except ProviderError as e:
            backup = getattr(self.provider, "backup_writer_model", None)
            if not backup:
                raise
            self._model_error(sid, turn.turn_id, "write_response", e)
            self._guard("write_response_backup")  # still inside the API Gateway limit
            return self.provider.write_response(ctx, tchoice, constraints, model_id=backup)

    def _repair(self, draft: str, recent_ai: list[str], *, keep_numbers: bool = False) -> str:
        """Cheap fixes in code, so a model retry is not spent on them. `keep_numbers` is only ever set by a live-written
        quiz round demonstrating SCARCITY/TRUE_AUTHORITY/SOCIAL_PROOF (engine_quiz.py): those need their one invented
        specific to survive repair, same reasoning as _code_verdict's `exempt`."""
        draft = safety.strip_emoji(safety.truncate_to_tokens(safety.tidy_text(draft), self.s.max_output_tokens))
        draft = safety.fix_question_clutch(draft, recent_ai)  # questions are a tool: enforced in code
        if not keep_numbers:
            draft = safety.drop_unsupported_numbers(draft)  # a lone bare figure is cut, not retried
        draft = safety.fix_run_on(draft)  # long replies are trimmed in code, not retried
        return safety.fix_soft_open(draft)  # a leading concession is cut in code, not retried

    @staticmethod
    def _code_verdict(draft: str, ctx: Context, *, exempt: frozenset[str] = frozenset()):
        """Every deterministic rule: the output policy, then source credit (only what this turn's notes name).
        `exempt` is only ever non-empty for a live-written quiz round (engine_quiz.py), never for the real chat."""
        verdict = safety.check_output(draft, exempt=exempt)
        if verdict.allowed:
            notes_blob = " ".join(
                [f"{s.get('source', '')} {s.get('title', '')} {s.get('excerpt', '')}" for s in ctx.research]
                + [f"{d.get('title', '')} {d.get('concept', '')} {d.get('summary', '')}" for d in ctx.retrieved])
            verdict = safety.check_attribution(draft, notes_blob) or verdict
        return verdict

    def _draft_and_monitor(
        self, session: Session, turn: Turn, ctx: Context, decision: TacticDecision,
        choice: TacticChoice | None, usages: list[Usage],
    ) -> tuple[str, Tactic, int, tuple[str, str, MonitorKind] | None]:
        sid = session.session_id
        if decision.tactic == Tactic.SAFE_FALLBACK:
            return safety.SAFE_FALLBACK_MESSAGE, Tactic.SAFE_FALLBACK, 0, None
        tchoice = TacticChoice(tactic=decision.tactic, rationale=decision.rationale[:300],
                               persona=decision.persona)
        constraints = self._first_draft_constraints(session, ctx)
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
                draft, u = self._write(sid, turn, ctx, tchoice, constraints)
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
                return self._fast_fallback(sid, turn, ctx, usages), Tactic.SAFE_FALLBACK, attempt, None
            except ProviderError as e:
                self._model_error(sid, turn.turn_id, "write_response", e)
                return out_of_time("write_response", e) or (
                    self._fast_fallback(sid, turn, ctx, usages), Tactic.SAFE_FALLBACK, attempt, None)
            recent_ai = [t.text for t in ctx.recent_turns if t.speaker == Speaker.ENTITY.value]
            draft = self._repair(draft, recent_ai)
            verdict = self._code_verdict(draft, ctx)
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
                        self._fast_fallback(sid, turn, ctx, usages), Tactic.SAFE_FALLBACK, attempt, None)
            if verdict.allowed and verdict.decision == MonitorKind.ALLOW and draft \
                    and safety.has_checkable_claim(draft):
                verdict = self._fact_check(sid, turn, ctx, draft, usages, fact_future)
            if pool:
                pool.shutdown(wait=False)
            self._monitor(sid, turn.turn_id, "OUTPUT", verdict, attempt=attempt + 1)
            if verdict.allowed and verdict.decision == MonitorKind.ALLOW and draft:
                return draft, decision.tactic, attempt, None
            # A real distress signal was already caught by a deterministic check BEFORE any model ran, so an EXIT
            # or DEESCALATE vote from the output monitor here is uncorroborated: rewrite, don't shut the chat down.
            # (Typed "stop" is no longer a chat-ending signal at all, owner 2026-11-25: Exit is the only way out.)
            if verdict.decision in (MonitorKind.EXIT, MonitorKind.DEESCALATE):
                constraints = ["Stay in your voice and keep the conversation going; do not offer to stop, step back "
                               "or end it. Respond to what they just said."]
            else:
                constraints = verdict.required_rewrite_constraints or ["be neutral and honest"]
            if attempt >= 1:
                constraints = [*constraints, safety.STRICT_FINAL_ATTEMPT]
        return self._fast_fallback(sid, turn, ctx, usages), Tactic.SAFE_FALLBACK, attempts - 1, None

    FAST_FALLBACK_SECONDS = 3.0  # the quick reply is one short small-model call

    def _fast_fallback(self, sid: str, turn: Turn, ctx: Context, usages: list[Usage]) -> str:
        """When the normal reply failed: one quick, plain line that answers the last message (no persuasion), checked by every
        code rule and the output guardrail. If there is no time, or it fails a check, the fixed lines are the last resort."""
        deadline = getattr(self._turn, "deadline", None)
        if deadline is not None and deadline - time.monotonic() < self.FAST_FALLBACK_SECONDS:
            log.warning("fixed fallback line sent: no time left for a quick reply")  # tags only, never participant or model text
            return safety.SAFE_FALLBACK_MESSAGE
        try:
            text, u = self.provider.quick_reply(ctx)
            if u:
                usages.append(u)
        except ProviderError as e:  # includes a guardrail block
            self._model_error(sid, turn.turn_id, "quick_reply", e)
            log.warning("fixed fallback line sent: the quick reply failed")
            return safety.SAFE_FALLBACK_MESSAGE
        text = safety.strip_emoji(safety.tidy_text(text))[:300]
        # their own words ("67 mustang") are not a claim of ours: only what the reply adds is checked for claims
        theirs = {w.lower() for w in re.findall(r"\w+", ctx.message.text)}
        added = " ".join(w for w in re.findall(r"\S+", text) if re.sub(r"\W", "", w).lower() not in theirs)
        if not text or not safety.check_output(text).allowed or safety.has_checkable_claim(added):
            log.warning("fixed fallback line sent: the quick reply broke an output rule")
            return safety.SAFE_FALLBACK_MESSAGE
        if getattr(self._turn, "goading", False) and referee.retreats(text):  # a dare is never answered with "no judgment"
            log.warning("fixed fallback line sent: the quick reply backed down from a dare")
            return safety.SAFE_FALLBACK_MESSAGE
        self._monitor(sid, turn.turn_id, "OUTPUT", MonitorDecision(
            allowed=True, decision=MonitorKind.ALLOW, categories=["quick_reply"],
            reason="the normal reply could not be written; a plain reply to the last message was sent instead, no persuasion"))
        return text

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

    def _usage_payload(self, usages: list[Usage]) -> list[dict]:
        return [u.model_dump(mode="json") for u in usages]

    def _emit(self, session: Session, state: SessionState, reply: str, tactic: Tactic,
              usages: list[Usage], rewrites: int = 0, extra: dict | None = None) -> dict:
        if getattr(self._turn, "discard_if_ended", False):  # a background turn that finished after Exit: nothing is shown or recorded
            fresh = self.store.get_session(session.session_id)
            if fresh is not None and fresh.status not in (SessionStatus.ACTIVE,):
                raise TurnDiscarded()
        if tactic == Tactic.SAFE_FALLBACK and reply == safety.SAFE_FALLBACK_MESSAGE:
            said = [t.text for t in self.store.list_turns(session.session_id) if t.speaker == Speaker.ENTITY]
            reply = (safety.dare_fallback_line(session.turn_count, said) if getattr(self._turn, "goading", False)
                     else safety.fallback_line(session.turn_count, said))  # never the same fixed line twice in a chat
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
