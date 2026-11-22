"""What to say next: record what the analysis found, pick the objective (anchored, or from the catalogue via
probes), and choose the tactic. A mixin: it relies on the attributes Engine sets in __init__.
"""

from __future__ import annotations

import logging
import time

from . import research, safety, tactic_selector
from .catalogue import Scored
from .engine_common import STANCE_RANK
from .folding import View, normalize
from .models import (
    Analysis,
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
    SessionState,
    Stance,
    Tactic,
    TacticChoice,
    TacticDecision,
    Turn,
    Usage,
)
from .providers import Context, ProviderError, TurnView

log = logging.getLogger(__name__)


class AnalysisMixin:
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
        if draft is None:  # an explicit check: `assert` disappears when Python runs with -O
            return None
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
        policy = safety.check_objective(draft, participant_ids, evidence,
                                        [(turn_texts or {}).get(i, "") for i in participant_ids] if evidence is not None else None)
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

    def _advance_objective(self, sid: str, state: SessionState, turn: Turn, view: View, analysis: Analysis,
                           objective: Objective | None, participant_ids: set[str]) -> Objective | None:
        """Record where they stand on the active objective, and end it if it is won, stalled or out of turns."""
        if objective is None:
            return None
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
        return objective

    def _pick_objective(self, sid: str, state: SessionState, turn: Turn, turn_number: int, turns: list[Turn],
                        events: list[Event], view: View, analysis: Analysis, participant_ids: set[str],
                        objective: Objective | None, usages: list[Usage]) -> Objective | None:
        """Keep the active objective, or find one: a probed catalogue item that clearly fits, else something they said,
        else slip a probe question into this reply to find out where they stand."""
        if objective is None:
            objective = self._catalogue_pick(sid, state, turn, turns, events, participant_ids)
        if objective is None and analysis.objective is not None:
            objective = self._consider_objective(sid, state, turn, analysis, view, participant_ids, usages,
                                                 {t.turn_id: t.text for t in turns})
        self._turn.probe = None
        if objective is None:
            self._maybe_probe(sid, state, turn, turn_number, turns)
        return objective

    def _log_tactic(self, sid: str, turn: Turn, objective: Objective | None, decision: TacticDecision,
                    choice: TacticChoice | None, switch_reason: str | None, ledger: list[dict], angle: str,
                    mirror_hints: list[str], picked: list[dict], phase_name: str, retrieved: list[dict]) -> None:
        """The TACTIC event: what it chose, why, the playbook entries, the plan and the research behind it."""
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
            persona=choice.persona if choice else persona_default), choice, (None if keep or choice is None else why), ledger
        # (owner, 2026-11-20) with no planner call there is no "planner's first choice" to change: the reason is the
        # selector's own, and it is never shown as an override.
