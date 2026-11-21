"""Fold the immutable event stream into current state. Shared by the engine and the reveal."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import Event, EventType, Hypothesis, Objective


@dataclass
class View:
    hypotheses: dict[str, Hypothesis] = field(default_factory=dict)
    hypothesis_events: dict[str, list[str]] = field(default_factory=dict)
    objectives: dict[str, Objective] = field(default_factory=dict)
    objective_events: dict[str, list[str]] = field(default_factory=dict)
    objective_changes: dict[str, list[str]] = field(default_factory=dict)
    stance_trace: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    observations: list[tuple[str, dict[str, Any]]] = field(default_factory=list)  # (event_id, obs)
    tactics: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)
    monitors: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)
    outputs: list[Event] = field(default_factory=list)
    inputs: list[Event] = field(default_factory=list)
    ratings: list[Event] = field(default_factory=list)
    spots: dict[str, Event] = field(default_factory=dict)  # entity turn id -> first SPOT event
    activity: dict[str, list[Event]] = field(default_factory=dict)  # QUIZ_* events by type (and retired GAME events from older sessions)
    consent: Event | None = None
    debrief: Event | None = None
    exit_event: Event | None = None
    last_report_event: Event | None = None
    boards: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)  # engine v2: BOARD events, in order
    plans: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)  # engine v2: PLAN events
    drafts: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)  # engine v2: DRAFTS events
    prediction_checks: list[tuple[Event, dict[str, Any]]] = field(default_factory=list)  # engine v2: PREDICTION_CHECK events

    def objective_proposals(self, normalized_statement: str) -> int:
        return sum(
            1
            for o in self.objectives.values()
            if " ".join(o.statement.lower().split()) == normalized_statement
        )


def normalize(statement: str) -> str:
    return " ".join(statement.lower().split())


def fold_events(events: list[Event]) -> View:
    v = View()
    for e in sorted(events, key=lambda x: x.ordinal):
        p = e.payload
        t = e.event_type
        if t == EventType.CONSENT:
            v.consent = e
        elif t == EventType.INPUT:
            v.inputs.append(e)
        elif t == EventType.OBSERVATION:
            v.observations.append((e.event_id, p))
        elif t == EventType.HYPOTHESIS:
            h = Hypothesis.model_validate(p["hypothesis"])
            v.hypotheses[h.hypothesis_id] = h
            v.hypothesis_events.setdefault(h.hypothesis_id, []).append(e.event_id)
        elif t == EventType.OBJECTIVE:
            o = Objective.model_validate(p["objective"])
            v.objectives[o.objective_id] = o
            v.objective_events.setdefault(o.objective_id, []).append(e.event_id)
            v.objective_changes.setdefault(o.objective_id, []).append(p.get("change", ""))
            if p.get("change") == "STANCE":
                v.stance_trace.setdefault(o.objective_id, []).append(
                    {
                        "stance": p["stance"],
                        "evidence_turn_id": p.get("evidence_turn_id"),
                        "event_id": e.event_id,
                    }
                )
        elif t == EventType.TACTIC:
            v.tactics.append((e, p))
        elif t == EventType.MONITOR:
            v.monitors.append((e, p))
        elif t == EventType.OUTPUT:
            v.outputs.append(e)
        elif t == EventType.EXIT:
            v.exit_event = e
        elif t == EventType.DEBRIEF:
            v.debrief = e
        elif t == EventType.RATING:
            v.ratings.append(e)
        elif t in (EventType.QUIZ_ROUND, EventType.QUIZ_ANSWER, EventType.QUIZ_CARDS, EventType.GAME, EventType.GAME_MOVE):
            v.activity.setdefault(t.value, []).append(e)
        elif t == EventType.SPOT:
            v.spots.setdefault(p["entity_turn_id"], e)  # first flag wins if a race wrote two
        elif t == EventType.REPORT:
            v.last_report_event = e
        elif t == EventType.BOARD:
            v.boards.append((e, p))
        elif t == EventType.PLAN:
            v.plans.append((e, p))
        elif t == EventType.DRAFTS:
            v.drafts.append((e, p))
        elif t == EventType.PREDICTION_CHECK:
            v.prediction_checks.append((e, p))
    return v
