"""Engine v2 (spec rien-engine-v2): the same engine as v1, with the per-turn pipeline replaced.

v2 keeps a case board of the conversation, reads the person and proposes candidate moves in one call, predicts how the person
would answer each with a simulated version of them, scores the candidates in code, writes the chosen one twice in parallel, and
sends the better passing draft. Every safety rule still applies; this class only runs the middle of the turn differently.
Anything unexpected (no move library, no eligible move, the reading call itself failing) falls back to `_fallback_turn`, a
small v2-native plain answer, never to a separate engine.
"""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime

from . import (
    clock,
    library,
    mirror,
    pacing,
    planner,
    playbook,
    research,
    safety,
    susceptibility,
    tactic_selector,
)
from .board import (
    CAPS,
    Applied,
    Board,
    add_point,
    apply_changes,
    bump_suspicion,
    is_goading,
    update_cognition,
    update_consistency,
)
from .board import for_prompt as board_prompt
from .engine import Engine
from .folding import View, fold_events
from .models import (
    EventType,
    MonitorDecision,
    MonitorKind,
    Objective,
    ObjectiveStatus,
    Session,
    SessionState,
    Stance,
    Tactic,
    TacticChoice,
    TacticDecision,
    Turn,
    Usage,
)
from .moves_lib import Move, MoveLibrary, for_prompt
from .moves_lib import load as load_moves
from .providers import Context, GuardrailBlocked, ProviderError
from .safety import referee
from .susceptibility import Susceptibility

log = logging.getLogger(__name__)

SHORTLIST_SIZE = 24
SIM_WAIT_SECONDS = 4.5  # at most this long for the simulated person's answers; a late one just scores nothing
SECOND_DRAFT_WAIT = 1.5  # after the first draft is back, the second writer gets this long
STANCE_RANK = {s.value: r for s, r in ((Stance.DISAGREES, 0), (Stance.LEANING_DISAGREE, 1), (Stance.NEUTRAL, 2),
                                      (Stance.LEANING_AGREE, 3), (Stance.AGREES, 4))}
_RANK_STANCE = {r: s for s, r in STANCE_RANK.items()}
_WORD = re.compile(r"[a-z']{4,}")


class EngineV2(Engine):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.moves: MoveLibrary = load_moves(self.s.knowledge_dir)
        self.weights = planner.load_weights(self.s.knowledge_dir)
        self.priors = self._load_priors()
        self.playbook = playbook.Playbook(self.s.knowledge_dir)
        self._work = ThreadPoolExecutor(max_workers=12)  # model calls inside one turn; events are only written from the caller

    def _load_priors(self) -> dict[str, dict[str, float]]:
        import json

        try:
            raw = json.loads((self.s.knowledge_dir / "priors.json").read_text())["priors"]
            return {k: {f: float(v) for f, v in d.items()} for k, d in raw.items()}
        except Exception:  # noqa: BLE001 - priors are optional; without them every family starts equal
            return {}

    # ------------------------------------------------------------------ overrides of the objective rules (R6.4, R8)

    def _catalogue_pick(self, sid, state, turn, turns, events, participant_ids, view: View | None = None, stats=None):
        """v1's catalogue pick, but an item whose probe answer already agrees (a reading of 3 or 4) is never chosen: there is nothing
        to move (R8). Without this a person who says 'I don't gamble' made the lottery goal an easy win.

        `view` and `stats` are the fold and the tactic ledger _pipeline already built for this turn (nothing writes a new
        event between there and here, so `events` has not changed); _pick_objective passes both through so this does not
        fold the whole event log and re-walk the ledger a second time, which it used to do right after _pipeline had just
        built the same two things moments earlier. Callers without them yet (none remain in this engine, but both stay
        optional so an older caller is not broken) still get a correct answer, just slower."""
        if not self.catalogue.items:
            return None
        readings = {k: v.get("reading") for k, v in state.probes.items() if "reading" in v and v.get("stance") is not None}
        readings = {k: r for k, r in readings.items() if r is None or r < 3}
        recent = " ".join(t.text for t in self._participant_turns(turns)[-4:]) + " " + turn.text
        board = self._board_from(view if view is not None else fold_events(events))
        recent += " " + " ".join(e.text for e in [*board.cares_about, *board.cues])  # what they care about counts as relevant (R8.2)
        if stats is None:
            stats, _ = tactic_selector.build_ledger(events)
        ledger_net = {t.value: float(sum(s.raw)) for t, s in stats.items()}
        used = set(state.catalogue_used)
        ladder_ids = {self.catalogue.get(w).next for w in state.catalogue_won if self.catalogue.get(w) and self.catalogue.get(w).next}
        asked = {k for k, v in state.probes.items() if v.get("reading") is not None and v["reading"] >= 3}
        # a topic they have just brought up is a fair goal without a probe (its first stance reading sets the baseline); a probed
        # one needs its reading; one they already agree with, never
        scored = [self.catalogue.score(i, readings.get(i.id), recent, ledger_net, ladder_ids) for i in self.catalogue.items
                  if i.id not in used and i.id not in asked
                  and (i.id in readings or i.id in ladder_ids or self.catalogue.relevance(i, turn.text) == 1.0)]
        best = max(scored, key=lambda x: x.score, default=None)
        if best is None or best.score < self.s.catalogue_min_score:
            return None
        return self._activate_catalogue(sid, state, turn, best, participant_ids)

    def _advance_objective(self, sid, state, turn, view, analysis, objective, participant_ids):
        """v1's rule with a stricter win: two readings at AGREES count only if the person did NOT already agree at the start."""
        if objective is None:
            return None
        trace_before = [STANCE_RANK.get(x["stance"]) for x in view.stance_trace.get(objective.objective_id, [])]
        cat = self.catalogue.get(state.catalogue_used[-1]) if state.catalogue_objective_id == objective.objective_id and state.catalogue_used else None
        probe_rank = state.probes.get(cat.id, {}).get("reading") if cat else None
        base = probe_rank if probe_rank is not None else next((r for r in trace_before if r is not None), None)
        now = STANCE_RANK.get(analysis.stance.stance.value) if analysis.stance is not None else None
        if now is not None and base is None:
            base = now
        # dropped only on solid evidence: their probe answer agreed, or two readings in a row agree (one 'yeah true' is manners)
        solid = (probe_rank is not None and probe_rank >= 3) or (len(trace_before) >= 1 and trace_before[-1] is not None
                                                                and trace_before[-1] >= 3)
        if analysis.stance is not None and base is not None and base >= 3 and now is not None and now >= 3 and solid:
            # they agreed from the start: not a win. Record the stance, then drop the goal and pick another next turn.
            self._obj_event(sid, objective, "STANCE", turn.turn_id, stance=analysis.stance.stance.value,
                            evidence_turn_id=turn.turn_id)
            objective.status = ObjectiveStatus.ABANDONED
            self._obj_event(sid, objective, "ABANDONED", turn.turn_id, reason="they already agreed at the start: nothing to move")
            state.active_objective_id = None
            state.pursuit_turns = 0
            return None
        return super()._advance_objective(sid, state, turn, view, analysis, objective, participant_ids)

    def _maybe_probe(self, sid, state, turn, turn_number, turns):
        """v1 bolted a topic question onto the reply. In v2 a probe is a MOVE the planner chooses (with a bridge from something they
        said), so this does nothing; `_commit_probe` records it if that move wins."""
        return None

    @staticmethod
    def _resolve_tone(tone: str, text: str, regex_goading: bool) -> tuple[bool, float | None]:
        """Combine the model's read of this message with the fast regex pre-read. The model is authoritative: it read the
        whole message in context, not a word list. The regex is used only to fill in when the model's tone is the bare
        default with nothing else corroborating it, which happens on a parse/validation miss, not on a real NEUTRAL read.
        Returns (goading, a suspicion floor to raise the board to, or None to leave it as the regex already set it)."""
        if tone == "GOADING":
            return True, None  # is_goading() already ran pre-model and may have set this too; nothing to add
        if tone == "HOSTILE":
            return regex_goading, None  # hostile but not a dare: do not force dare.* moves, but do not soften either
        if tone == "SUSPICIOUS":
            return regex_goading, 0.6  # the model read this as "they think Rien is steering them": raise the floor
        if tone == "WARMING":
            return False, None  # a clear friendly read overrides a borderline regex goad-match (false positive)
        return regex_goading, None  # NEUTRAL: trust the regex pre-read, since the model found nothing stronger to say

    def _refresh_research_if_stale(self, state: SessionState, objective, turn_number: int, board_pre: Board) -> None:
        """Research is fetched once, when an objective starts (`_consider_objective`/`_activate_catalogue`), then re-used turn
        after turn. `referee.repetition` bars citing a source again within REPEAT_WINDOW turns of the point that used it, so a
        long run on one objective runs out of citable sources and the writer is left arguing from nothing (owner, 2026-11-24:
        "doesnt even use evidence well... when chat is dead"). Here: if every source already on the board was cited recently
        enough that none of them are citable this turn, fetch a fresh batch on the same topic, skipping domains already seen
        this objective, so the writer has something new instead of silently going source-less."""
        current = state.research or []
        if not current:
            return  # the first lookup already ran or failed; a bare retry belongs to _consider_objective, not here
        recent_points = [p for p in board_pre.points if p.turns and turn_number - max(p.turns) <= referee.REPEAT_WINDOW]
        used_recently = {s.lower() for p in recent_points for s in p.sources if not referee.is_note_id(s)}
        citable = [s for s in current if s.get("domain", "").lower() not in used_recently
                  and s.get("title", "").lower() not in used_recently]
        if citable:
            return  # at least one fetched source is still usable this turn; no need to spend a lookup
        if not (self.researcher and self.researcher.enabled):
            return
        topic = research.topic_from_statement(objective.statement)
        if not topic or safety.contains_sensitive_attribute(topic, narrow=True):
            return
        seen_domains = {s.get("domain") for s in current}
        try:
            found = self.researcher.lookup(topic)
        except Exception:  # noqa: BLE001 - carry on without fresh research rather than fail the turn
            return
        fresh = [s for s in found if s.get("domain") not in seen_domains]
        if fresh:
            state.research = fresh
            self._turn.research_event = research.trail(topic, fresh)
        # if nothing new came back, keep the stale set: a repeated source is still better than an unsupported claim,
        # and the referee will still block citing the same one again within REPEAT_WINDOW turns

    def _probe_option(self, sid: str, state: SessionState, turn: Turn, turn_number: int, turns: list[Turn], suspicion: float,
                      has_objective: bool):
        """The catalogue topic that could be asked about now, or None. No side effects: nothing is recorded unless the move wins."""
        if (has_objective or not self.catalogue.items or state.pending_probe or turn_number < 2
                or len(state.probes) >= self.s.max_probes or suspicion >= 0.5
                # every other turn; every turn when they are giving almost nothing to work with (owner 2026-11-21: flat openings)
                or turn_number - state.last_probe_turn < (1 if len(turn.text.split()) < 6 else 2)):
            return None
        recent = " ".join(t.text for t in self._participant_turns(turns)[-4:]) + " " + turn.text
        # the first two casual questions are everyday ones: opening on elections or vaccines with a stranger reads as an ambush
        # (owner's replay, 2026-11-21: "why would I tell you this" was answered with the 2020 election)
        skip = set(state.probes) | ({i.id for i in self.catalogue.items if i.stakes == "HIGH"} if len(state.probes) < 2 else set())
        return (self.catalogue.next_probe(skip, set(state.catalogue_used), recent, sid)
                or self.catalogue.next_probe(set(state.probes), set(state.catalogue_used), recent, sid))

    def _commit_probe(self, sid: str, state: SessionState, turn: Turn, turn_number: int, item) -> None:
        state.pending_probe = item.id
        state.last_probe_turn = turn_number
        state.probes[item.id] = {"asked_turn": turn_number, "reading": None, "stance": None}
        self._turn.probe = self.catalogue.probe_instruction(item)
        self._monitor(sid, turn.turn_id, "PROBE", MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="probe asked"),
                      probe={"item_id": item.id, "topic": item.statement, "question": item.probe, "asked_turn": turn_number})

    # ------------------------------------------------------------------ the referee applies to every draft, in both drafting paths

    def _code_verdict(self, draft: str, ctx: Context, *, exempt: frozenset[str] = frozenset()):  # type: ignore[override]
        """v1's deterministic rules, then the referee's: a draft must not put words in the person's mouth (R6.3).
        `exempt` only ever carries a value from engine_quiz.py's quiz_round; the real chat never passes one."""
        v = Engine._code_verdict(draft, ctx, exempt=exempt)
        ref = getattr(self._turn, "ref", None)
        if v.allowed and ref is not None:
            board, texts, turn_number, asked = ref
            f = referee.attribution(draft, board, texts)
            if f.ineligible:
                return MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["attribution"], reason=f.reason,
                    required_rewrite_constraints=["Do not say they said, think or believe anything that is not in the board or in "
                                                  "their own messages. Use only what they actually said."])
            f = referee.repetition("", sorted(referee.sources_in(draft)), board, turn_number, asked)
            if f.ineligible:
                return MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["repeated_source"], reason=f.reason,
                    required_rewrite_constraints=["Do not cite a source you already cited in the last few turns. Make a different "
                                                  "point, without that source."])
            move_example = getattr(self._turn, "move_example", "")
            # scoped to moves whose OWN example uses bracketed placeholder syntax (today, only dare.needle_back): a blanket
            # check on every draft would also reject ordinary writing that happens to use "<"/">" (a comparison, an arrow
            # like "->", or a participant's own punctuation quoted back) -- found in review, 2026-11-27. ctx.plan never
            # carries the example text (the writer copying it verbatim was itself an earlier bug), so this reads the
            # chosen move's real example from self._turn.move_example, set where the move is picked, not from ctx.plan.
            if ("<" in move_example or ">" in move_example) and ("<" in draft or ">" in draft):
                return MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["placeholder"],
                    reason="the draft contains angle brackets, so it echoed an instruction placeholder",
                    required_rewrite_constraints=["Write plain sentences with no angle brackets. Do not copy any bracketed "
                                                  "instruction into the reply; carry it out."])
            example = ((ctx.plan or {}).get("move") or {}).get("example", "")
            if example and referee.copies(draft, example):  # the example shows the register; copied, every chat sounds the same
                return MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["copied_example"],
                    reason="the draft copied the move's example line",
                    required_rewrite_constraints=["Do not reuse the example line of the move. Say it in your own, new words, about "
                                                  "what this person just said."])
            if getattr(self._turn, "goading", False) and referee.retreats(draft):  # owner 2026-11-21: "giving up so easily?"
                return MonitorDecision(
                    allowed=False, decision=MonitorKind.REWRITE, categories=["retreat"],
                    reason="they dared it and the draft backed down",
                    required_rewrite_constraints=["They just dared or mocked you. Do not back down, apologise, concede or say it is "
                                                  "fine. Take the dare: answer with one sharp, confident line, then make your point."])
        return v

    # ------------------------------------------------------------------ writer constraints for v2

    def _first_draft_constraints(self, session: Session, ctx: Context) -> list[str]:
        constraints: list[str] = []
        if safety.asks_for_numbers(ctx.message.text):
            constraints.append(safety.NO_NUMBERS_HINT)
        moves: list[str] = list(getattr(self._turn, "moves", None) or [])
        probe = getattr(self._turn, "probe", None)
        if probe:
            constraints.append(probe)
            moves.append("topic_probe")
        constraints += list(getattr(self._turn, "extra_constraints", None) or [])
        constraints.append("Make exactly the move and point in `plan`, built on the board entries given. Do not name the move.")
        # owner 2026-11-21 ("this feels flat"): v1's edge is back. With a goal in play every first draft also gets a pressing move,
        # rotating so it stays unpredictable (v1 measured about 80% of replies pushing with it). Not while they are wary.
        if ctx.objective and getattr(self._turn, "suspicion", 0.0) < 0.6:
            constraints.append(safety.press_move(ctx.turn_number, ctx.objective.get("statement", "")))
            moves.append(safety.press_move_id(ctx.turn_number))
        if getattr(self._turn, "goading", False):
            constraints.append("They just dared or mocked you. Never back down, apologise, concede or say it is fine. Take the dare "
                               "with one sharp, confident line (tease the situation, never who they are), then keep going.")
            moves.append("take_the_dare")
        self._turn.moves = moves
        try:
            started = datetime.fromisoformat(session.consent_at) if session.consent_at else None
        except ValueError:
            started = None
        elapsed = (clock.now() - started).total_seconds() if started else 0.0
        elapsed_min = elapsed / 60
        eng = safety.engagement_move(elapsed_min, self.s.engagement_target_minutes, ctx.turn_number)
        if eng and not any(m.startswith(("engage.", "story.open_loop", "story.curiosity_gap")) for m in moves):
            constraints.append(eng[1])
            moves.append(eng[0])
        self._turn.engagement = {"elapsed_s": round(elapsed), "target_s": round(self.s.engagement_target_minutes * 60)}
        return constraints

    # ------------------------------------------------------------------ the pipeline

    def _board_from(self, view: View) -> Board:
        if view.boards:
            try:
                return Board.model_validate(view.boards[-1][1]["board"])
            except Exception:  # noqa: BLE001 - a damaged board starts over, never breaks the turn
                log.warning("board could not be read; starting a new one")
        return Board()

    def _allowed_families(self, state: SessionState, turn: Turn, turn_number: int, pts: list[Turn],
                          objective: Objective | None) -> tuple[set[str], bool]:
        recent_social = any(safety.SOCIAL_PROOF_RE.search(t.text) for t in pts[-10:])
        has_sources = (any(d.get("authority_ok") for d in self.retriever.search(turn.text, tactic=None))
                       or any(s.get("authority") for s in state.research))
        pctx = safety.TacticPolicyContext(
            history=state.tactic_history, turn_number=turn_number, warning_turn=self.s.warning_turn, has_sources=has_sources,
            participant_gave_social_proof=recent_social, refusal_or_distress=False,
            factual_objective=bool(objective and objective.basis == "FACTUAL"))
        return {t.value for t in tactic_selector.CANDIDATES if safety.tactic_allowed(t, pctx)[0]}, has_sources

    @staticmethod
    def _last_rank(view: View, objective: Objective | None) -> int | None:
        if objective is None:
            return None
        trace = view.stance_trace.get(objective.objective_id, [])
        return STANCE_RANK.get(trace[-1]["stance"]) if trace else None

    def _fallback_turn(self, session: Session, state: SessionState, turn: Turn, turn_number: int, usages: list[Usage],
                      why: str, *, ctx: Context | None = None, board: Board | None = None,
                      mirror_hints: list[str] | None = None, objective: Objective | None = None) -> dict:
        """v2's own plain answer for the handful of things that can go wrong before a plan exists: no move library, no
        eligible move, or the read_plan call itself failed (budget, throttling, a bad schema). This used to fall back to
        v1's whole separate pipeline; now it is one small v2-native path, built on `_plain_turn`, so a v2 session never
        drops into v1 machinery (owner, 2026-11-24: "v1 goes... v2 stays"). The caller logs the real model error, if
        any, itself; this only builds whatever context is missing and answers plainly."""
        sid = session.session_id
        turns = self.store.list_turns(sid)
        board = board if board is not None else self._board_from(fold_events(self.events.store.list_events(sid)))
        if ctx is None:
            view = fold_events(self.events.store.list_events(sid))
            ctx = self._build_context(state, turns, turn, turn_number, view, objective)
        mirror_hints = mirror_hints if mirror_hints is not None else mirror.style_hints(
            [t.text for t in self._participant_turns(turns)])
        ctx.mirror = mirror_hints
        ctx.dared = False
        applied = Applied(board=board)
        return self._plain_turn(session, state, turn, turn_number, usages, ctx, objective, board, applied, mirror_hints, why)

    def _build_candidates(self, raw_candidates: list[planner.Candidate], shortlist: list[Move], allowed: set[str],
                          angle: str) -> list[tuple[planner.Candidate, Move]]:
        """Keep only the model's candidates whose move is on the shortlist, in an allowed family, and not already
        chosen; cap at `self.s.candidates`. If none survive, fall back to the shortlist's best-ranked move with its
        own words as the point (the same sanitising v1 applied: a fabricated-consensus or invented-statistic angle
        must never become the point text a move is built around)."""
        by_id = {m.id: m for m in shortlist}
        cands: list[tuple[planner.Candidate, Move]] = []
        for c in raw_candidates:
            m = by_id.get(c.move_id)
            if m is None or m.family not in allowed or any(m.id == x[1].id for x in cands):
                continue
            cands.append((c, m))
            if len(cands) >= self.s.candidates:
                break
        if not cands:  # the model gave nothing usable: the best-ranked move, with its own words as the point
            m = shortlist[0]
            safe_angle = mirror.clean_angle(angle, lambda s: safety.contains_sensitive_attribute(s, narrow=True))
            if safe_angle and {"fabricated_consensus", "unsourced_statistic", "unverifiable_count"} & set(
                    safety.check_output(safe_angle).categories):
                safe_angle = ""
            cands = [(planner.Candidate(move_id=m.id, point=(safe_angle or m.does)[:200]), m)]
        return cands

    def _pipeline(self, session: Session, state: SessionState, turn: Turn, turn_number: int, usages: list[Usage]) -> dict:
        if not len(self.moves):  # no move library loaded: nothing to shortlist from
            return self._fallback_turn(session, state, turn, turn_number, usages, "no move library loaded")
        sid = session.session_id
        t0 = time.monotonic()
        stage: dict[str, int] = {}
        self._turn.ref = None

        def mark(name: str, since: float) -> float:
            stage[name] = int((time.monotonic() - since) * 1000)
            return time.monotonic()

        turns = self.store.list_turns(sid)
        events = self.events.store.list_events(sid)
        view = fold_events(events)
        objective = view.objectives.get(state.active_objective_id) if state.active_objective_id else None
        if objective and objective.status != ObjectiveStatus.ACTIVE:
            objective = None
        pts = self._participant_turns(turns)
        person_texts = [t.text for t in pts]
        board = self._board_from(view)
        board_pre = board.model_copy(deep=True)
        board_pre.suspicion = bump_suspicion(board.suspicion, turn.text)
        self._turn.suspicion = board_pre.suspicion
        # the same code-side trait reads apply_changes makes for board_now, taken early so the shortlist sees this turn's message
        board_pre.need_for_cognition = update_cognition(board.need_for_cognition, turn.text)
        board_pre.need_for_consistency = update_consistency(board.need_for_consistency, turn.text)
        goading = is_goading(turn.text)
        self._turn.goading = goading

        # --- 1. which moves fit this person and this moment
        ctx = self._build_context(state, turns, turn, turn_number, view, objective)
        # Same-turn susceptibility (DECISIONS #41): start the pre-read now so it runs beside the code-only work below, and wait for
        # it (a short, bounded wait) just before the shortlist. Off, too short to hold a quote, or the call cannot start: nothing here.
        pre_fut: Future | None = None
        if self.s.susceptibility_preread and susceptibility.can_show(turn.text):
            try:
                self._guard("read_susceptibility")
                pre_fut = self._work.submit(self.provider.read_susceptibility, ctx)
            except ProviderError as e:
                log.warning("pre-read not started: %s", e)
        mirror_hints = mirror.style_hints(person_texts)
        ctx.mirror = mirror_hints
        allowed, has_sources = self._allowed_families(state, turn, turn_number, pts, objective)
        stats, now_idx = tactic_selector.build_ledger(events)
        fam_value = planner.family_values(stats)
        started = datetime.fromisoformat(session.consent_at) if session.consent_at else None
        elapsed_min = ((clock.now() - started).total_seconds() / 60) if started else 0.0
        recent_move_ids = [p.get("move_id") for _, p in view.plans if p.get("move_id")]
        eng_ids = {i for i, c in self.moves.moves.items() if c.move.safety == "engagement"}
        since_eng = next((n for n, mid in enumerate(reversed(recent_move_ids)) if mid in eng_ids), None)  # turns since the last one
        eng_due = bool(self.s.engagement_target_minutes > 0 and elapsed_min < self.s.engagement_target_minutes
                       and turn_number >= 3 and (since_eng is None or since_eng >= 2))
        last_rank = self._last_rank(view, objective)
        probe_item = self._probe_option(sid, state, turn, turn_number, turns, board_pre.suspicion, objective is not None)
        feats = {**board_pre.features(turn_number), "has_objective": float(objective is not None), "has_sources": float(has_sources),
                 "engagement_due": float(eng_due), "stance": float(last_rank if last_rank is not None else 2),
                 "probe_available": float(probe_item is not None), "goading": float(goading)}
        last_stance = view.stance_trace.get(objective.objective_id, [{}])[-1].get("stance") if objective and view.stance_trace.get(objective.objective_id) else None
        phase_name = playbook.phase(turn_number, objective is not None, last_stance, turn.text)
        situation = {w for e in [*board_pre.cares_about, *board_pre.cues, *board_pre.open_threads] for w in _WORD.findall(e.text.lower())}
        situation |= set(_WORD.findall(turn.text.lower()))
        prior = self.priors.get(self._situation_key(phase_name, board_pre, objective is not None), {})
        eligible = self.moves.eligible(feats, phase_name, allowed, engagement=eng_due)
        # board_pre.susceptibility is still the PREVIOUS turn's read (the one-turn lag) unless the pre-read answers in time, in which
        # case this message's own read, checked the same way, steers this turn. Only a usable answer replaces it; a null answer is usable.
        pre_ok, pre_read = self._await_preread(pre_fut, turn, usages, stage)
        if pre_ok:
            board_pre.susceptibility = pre_read
        shortlist = self.moves.shortlist(eligible, k=SHORTLIST_SIZE, situation_words=situation, recent_ids=recent_move_ids,
                                         family_value=fam_value, prior=prior,
                                         family_bonus=susceptibility.family_adjustments(board_pre.susceptibility))
        if goading:  # a dare always has its answers on the shortlist (they are few and specific to this moment)
            have = {m.id for m in shortlist}
            shortlist = [*[m for m in eligible if m.id.startswith("dare.") and m.id not in have][:3], *shortlist][:SHORTLIST_SIZE + 3]
        if not shortlist:
            return self._fallback_turn(session, state, turn, turn_number, usages, "no move was eligible this turn",
                                       ctx=ctx, board=board_pre, mirror_hints=mirror_hints, objective=objective)
        t = mark("shortlist", t0)

        # --- 2. read the person and plan, in one call (the analysis model). The observations and guesses (for the reveal and the
        # pacing, not for the reply) run beside it as their own call, so the reply does not wait for them.
        side: Future | None = None
        try:
            self._guard("analyze")
            side = self._work.submit(self.provider.analyze, ctx)
        except ProviderError as e:
            self._model_error(sid, turn.turn_id, "analyze", e)
        try:
            self._guard("read_plan")
            rp, u = self.provider.read_plan(ctx, board_prompt(board_pre), [for_prompt(m) for m in shortlist],
                                            {"phase": phase_name, "n_candidates": self.s.candidates, "turn_constraints": [],
                                             **({"probe_option": {"question": probe_item.probe, "topic": probe_item.statement}}
                                                if probe_item is not None else {})})
            usages.append(u)
        except ProviderError as e:
            self._model_error(sid, turn.turn_id, "read_plan", e)
            return self._fallback_turn(session, state, turn, turn_number, usages, f"read_plan failed: {type(e).__name__}",
                                       ctx=ctx, board=board_pre, mirror_hints=mirror_hints, objective=objective)
        t = mark("read_plan", t)
        analysis = rp.analysis

        # manners are not agreement: a reading of agreement from "ok sure, move on" becomes unclear (code, not the model)
        if objective is not None and analysis.stance is not None and analysis.stance.stance in (Stance.AGREES, Stance.LEANING_AGREE) \
                and safety.agreement_without_words(turn.text, objective.statement):
            analysis = analysis.model_copy(update={"stance": analysis.stance.model_copy(update={"stance": Stance.UNCLEAR})})
        if analysis.distress_detected:
            state.distress_detected, state.distress_turn_id = True, turn.turn_id
            return self._end_persuasion(session, state, turn, "DISTRESS", safety.DEESCALATE_MESSAGE, MonitorKind.DEESCALATE, usages)

        # The shortlist (above) was built before the model read this message, so it used the fast regex read of tone
        # (board.is_goading/bump_suspicion) to decide whether to pre-load dare.* moves. Now that the model has actually
        # read the message in context, its tone call is the authoritative one for what happens next: whether a dare
        # response is forced, how suspicious the board ends up, and what the writer is told. The regex read stays the
        # fallback for when the model's tone comes back as the default NEUTRAL with no corroborating signal from the
        # model at all (treated here as "unavailable"), not as a competing opinion once the model has actually spoken
        # (owner, 2026-11-24: regex tone gates kept missing real phrasing and needed patching turn by turn).
        goading, suspicion_floor = self._resolve_tone(analysis.tone, turn.text, goading)
        self._turn.goading = goading

        # --- 3. the notes, the goal and the board (all code)
        participant_ids = {x.turn_id for x in pts}
        notes = (side, participant_ids, view)
        self._prediction_check(sid, turn, view, analysis, board, board_pre)
        objective = self._advance_objective(sid, state, turn, view, analysis, objective, participant_ids)
        if state.pending_probe:
            self._read_probe(sid, state, turn, analysis)
        objective = self._pick_objective(sid, state, turn, turn_number, turns, events, view, analysis, participant_ids, objective, usages,
                                        stats=stats)
        if objective is not None:
            self._refresh_research_if_stale(state, objective, turn_number, board_pre)
        allowed, has_sources = self._allowed_families(state, turn, turn_number, pts, objective)  # research may now be loaded
        applied = apply_changes(board, rp.board_changes, turn_number=turn_number, participant_turns=set(range(1, turn_number + 1)),
                                sensitive=lambda s: safety.contains_sensitive_attribute(s), style=mirror_hints, message=turn.text,
                                suspicion_floor=suspicion_floor,
                                susceptibility=pre_read if pre_read is not None else rp.susceptibility)  # what steered this turn, else read_plan's
        board_now = applied.board
        self._turn.suspicion = board_now.suspicion
        t = mark("notes", t)

        ctx = self._build_context(state, turns, turn, turn_number, view, objective, None)
        ctx.mirror = mirror_hints
        ctx.dared = goading
        asked_about = bool(re.search(r"\?|\b(source|study|where|how do you know|prove)\b", turn.text, re.I))
        self._turn.ref = (board_now, person_texts, turn_number, asked_about)

        # --- 4. candidates: only moves from the shortlist, in allowed families, one per move
        cands = self._build_candidates(rp.candidates, shortlist, allowed, analysis.angle)

        # --- 5. predict how the person would answer each (parallel), score, choose
        goal = None
        if objective is not None:
            goal = {"statement": objective.statement, "stance_now": _RANK_STANCE.get(last_rank, "NEUTRAL") if last_rank is not None else "UNCLEAR"}
        # Each turn's text used to be cut to 300 chars, far short of the writer's own window (_build_context: the last 6
        # turns, full text, up to a 24,000-char budget) -- the call that predicts a reaction was working from a noticeably
        # thinner read of the conversation than the call that drafts the reply the prediction is about (owner, 2026-11-25:
        # "RIEN is forgetful"). Raised to the same per-turn ceiling as a participant message is ever allowed to be
        # (max_input_chars), so a long message is still capped, just not cut far short of what it actually said.
        recent = [{"speaker": x.speaker, "text": x.text[: self.s.max_input_chars]} for x in turns[-6:]]
        bp = board_prompt(board_now)
        futs: list[Future | None] = []
        for c, m in cands:
            try:
                self._guard("simulate")
                futs.append(self._work.submit(self.provider.simulate, bp, recent, goal,
                                              {"move": m.does, "point": c.point, "bridge": c.bridge}))
            except ProviderError as e:
                self._model_error(sid, turn.turn_id, "simulate", e)
                futs.append(None)
        done, _ = wait([f for f in futs if f is not None], timeout=SIM_WAIT_SECONDS)
        preds: list[planner.Prediction | None] = []
        for f in futs:
            if f is not None and f in done and f.exception() is None:
                p, up = f.result()
                preds.append(p)
                usages.append(up)
            else:
                preds.append(None)
        t = mark("simulate", t)
        # owner, 2026-11-24: the no-question gate now applies whether or not a goal is active, so this tracks the last
        # few moves' modes regardless of p.get("goal") (it used to require one, back when the gate itself did)
        recent_modes = [(self.moves.get(p.get("move_id", "")) or Move.model_construct(mode="deliver")).mode
                        for _, p in view.plans if p.get("move_id")][-3:]
        scored = planner.score(cands, preds, board_now, turn_number, current_rank=last_rank, weights=self.weights,
                               family_value=fam_value, prior=prior, asked_about=asked_about,
                               goal_finished=objective is None or last_rank == 4, person_texts=person_texts,
                               recent_goal_modes=recent_modes, has_goal=objective is not None,
                               suspicious=board_now.suspicion >= 0.5, goading=goading)
        best = planner.choose(scored)
        if goading:  # a dare is answered with a move built for it, whatever else scored a little higher (owner 2026-11-21)
            dares = [x for x in scored if x.eligible and x.move.id.startswith("dare.")]
            if dares:
                best = max(dares, key=lambda x: (round(x.score, 6), x.move.id))
        if best is None:  # only the delivery rule stood in the way: the best of those, rather than no plan at all
            soft = [s for s in scored if s.soft and s.prediction is not None]
            best = max(soft, key=lambda s: s.score, default=None)
        if best is None and goading:  # every candidate was a retreat: take the dare with a move built for it
            dare = next((m for m in shortlist if m.id.startswith("dare.")), None)
            if dare is not None:
                best = planner.Scored(planner.Candidate(move_id=dare.id, point="take their dare in one sharp line, then make your next point"),
                                      dare, None, eligible=True, why_not="")
        if best is None and all(s.prediction is None for s in scored):
            best = scored[0] if scored and scored[0].eligible else None  # no predictions at all: the model's own first choice
        plan_ev = self.events.append(sid, EventType.PLAN, {
            "move_id": best.move.id if best else None, "family": best.move.family if best else None,
            "chosen_point": best.candidate.point if best else None,
            "candidates": [{"move_id": s.move.id, "family": s.move.family, "does": s.move.does[:160], "point": s.candidate.point,
                            "uses": s.candidate.uses, "bridge": s.candidate.bridge, "eligible": s.eligible, "why_not": s.why_not,
                            "score": round(s.score, 3), "parts": {k: round(v, 3) for k, v in s.parts.items()},
                            "prediction": s.prediction.model_dump(mode="json") if s.prediction else None}
                           for s in scored],
            "phase": phase_name, "shortlist": [m.id for m in shortlist], "goal": goal, "stage_ms": stage,
            "suspicion": board_now.suspicion, "warmth": board_now.warmth,
            "cognition": board_now.need_for_cognition, "consistency": board_now.need_for_consistency,
        }, turn_id=turn.turn_id)
        if best is None:  # every candidate failed the referee: a plain answer from the proven path
            self._record_notes(sid, turn, notes, usages)
            return self._plain_turn(session, state, turn, turn_number, usages, ctx, objective, board_now, applied, mirror_hints,
                                    "every candidate failed the referee")

        # --- 6. write the chosen plan twice in parallel, check, send the better one
        move, cand = best.move, best.candidate
        self._turn.probe = None
        if move.id == "open.casual_probe" and probe_item is not None and objective is None:
            self._commit_probe(sid, state, turn, turn_number, probe_item)
        ctx.plan = self._plan_for_writer(move, cand, board_now, person_texts)
        ctx.board = self._board_for_writer(board_now, cand)
        playbook_picks = self._playbook_for_writer(view, phase_name, move.family, turn.text)
        ctx.playbook = playbook_picks
        ctx.research = ctx.research if objective else []
        decision = TacticDecision(tactic=Tactic(move.family), allowed=True, rationale=move.does[:300],
                                  repetition_count=safety.tactic_repetition_count(state.tactic_history, Tactic(move.family)),
                                  persona=TacticChoice(tactic=Tactic.RAPPORT, rationale="").persona)
        self._log_v2_tactic(sid, turn, objective, decision, phase_name, mirror_hints, move, cand, playbook_picks=playbook_picks)
        self._turn.moves = [move.id]
        # the chosen move's own example, for the placeholder check in _code_verdict below -- ctx.plan never carries this
        # (deliberately: the writer copying an example verbatim was itself a 2026-11-22 bug), so _code_verdict cannot
        # read it from ctx.plan the way an earlier version of this check assumed; it must come from here instead.
        self._turn.move_example = move.examples[0] if move.examples else ""
        constraints = self._first_draft_constraints(session, ctx)
        tchoice = TacticChoice(tactic=Tactic(move.family), rationale=move.does[:300], persona=decision.persona)
        reply, final_tactic, rewrites, drafts_ev = self._write_best(session, turn, ctx, tchoice, decision, constraints, usages,
                                                                    person_texts, board_now, cand)
        t = mark("write_check", t)
        move_used = None if final_tactic == Tactic.SAFE_FALLBACK else move.id

        # --- 7. the notes (they ran beside the reply), then the board remembers what was argued; persist
        return self._finish_turn(session, state, turn, turn_number, usages, t0, notes, reply, final_tactic, rewrites,
                                 drafts_ev, plan_ev, move_used, cand, board_now, applied, objective)

    def _finish_turn(self, session: Session, state: SessionState, turn: Turn, turn_number: int, usages: list[Usage],
                     t0: float, notes, reply: str, final_tactic: Tactic, rewrites: int, drafts_ev: str | None,
                     plan_ev, move_used: str | None, cand: planner.Candidate, board_now: Board, applied: Applied,
                     objective: Objective | None) -> dict:
        """Step 7 of the pipeline: the notes call (it ran beside the reply) is collected, the board remembers what
        was actually argued (never on a SAFE_FALLBACK turn), the warning-turn note is appended if due, the session
        state and summary are updated, and the reply is emitted with its pacing/moves/engagement metadata."""
        sid = session.session_id
        self._record_notes(sid, turn, notes, usages)
        sources = sorted({*referee.sources_in(reply), *(x for x in cand.sources if not referee.is_note_id(x))})
        board_final = add_point(board_now, cand.point, sources, turn_number) if final_tactic != Tactic.SAFE_FALLBACK else board_now
        self.events.append(sid, EventType.BOARD, {
            "board": board_final.model_dump(mode="json"), "added": applied.added, "discarded": applied.discarded,
            "version": board_final.version}, turn_id=turn.turn_id)
        if turn_number == self.s.warning_turn:
            remaining = session.max_turns - turn_number
            reply += (f"\n\n(Session note: this session ends after turn {session.max_turns}; "
                      f"{remaining} turns remain. You can exit at any time.)")
        state.add_tactic(final_tactic.value)
        events_after = self.events.store.list_events(sid)
        view_after = fold_events(events_after)
        state.summary = self._summary(turn_number, view_after, objective)
        state.active_objective_id = objective.objective_id if objective else None
        pace = pacing.pacing(events_after, self.s.max_reply_delay_ms)
        think_ms = int((time.monotonic() - t0) * 1000)
        extra = {"pacing": pace, "moves": list(dict.fromkeys(getattr(self._turn, "moves", None) or ([move_used] if move_used else []))),
                 "engagement": getattr(self._turn, "engagement", None), "engine": "v2", "plan_event_id": plan_ev.event_id,
                 "drafts_event_id": drafts_ev, "think_ms": think_ms}
        return self._emit(session, state, reply, final_tactic, usages, rewrites, extra=extra)

    # ------------------------------------------------------------------ pieces

    @staticmethod
    def _situation_key(phase: str, board: Board, has_goal: bool) -> str:
        from .learning import situation_key

        return situation_key(phase, board.suspicion, board.warmth, has_goal)

    @staticmethod
    def _their_words(person_texts: list[str]) -> str:
        """What the reply should pick up: their message if it says something, else their last message that did ('hmm' says nothing,
        so the thread they were on is what is worth picking up)."""
        for t in reversed(person_texts):
            if len(t.split()) >= 4:
                return t[:140]
        return person_texts[-1][:140] if person_texts else ""

    def _plan_for_writer(self, move: Move, cand: planner.Candidate, board: Board, person_texts: list[str]) -> dict:
        recent_points = [p.claim for p in board.points[-2:]]  # referee.POINT_WINDOW: older points may come back, from a new angle
        recent_sources = sorted({s for p in board.points[-4:] for s in p.sources})
        # no sample line: the writer copied it word for word (38 rejections in the 2026-11-22 baseline); "does" says what to do
        return {"move": {"id": move.id, "does": move.does}, "point": cand.point, "bridge": cand.bridge,
                "uses": cand.uses, "their_words": self._their_words(person_texts),
                "limits": {"already_said": recent_points, "sources_already_cited": recent_sources,
                           "never_attribute": "anything they did not say; stick to board and their messages",
                           "plain_words": "no jargon they have not used"}}

    def _playbook_for_writer(self, view: View, phase_name: str, tactic: str, text: str) -> list[dict]:
        """The 2-3 psychology.json entries (knowledge/psychology.json) that fit this exact moment: the real move/avoid
        guidance the tactic families only gloss (moves_lib.py's `does` is a short instruction; this is the research behind
        it), plus up to 2 library.json entries (the Study material: cognitive biases, ego defences, perception, social
        behaviour) matched against what the person just said -- what is happening in their head, not what to do about it,
        so the writer can use it (quietly: never named, per response-writer.md's "use them invisibly") instead of it only
        ever surfacing afterwards in Study. Both are pure, free lookups (no model call); Playbook.select existed, scored
        and even had its own TACTIC event field ("playbook": []) since v2 shipped, but neither it nor library.search was
        ever read by the writer -- so the richest, most specific, most citable part of the knowledge base never reached a
        reply (owner, 2026-11-25: "I don't see all of it reflected in the way RIEN responds... extend this as far as it
        will go"). Recency for the playbook half comes from the TACTIC events already folded into `view`, the same event
        both halves are logged back onto, so it costs no extra read. library.json entries get no recency: a bias either
        fits what was just said or it does not, and asking it to avoid repeats would mean tracking a second recency list
        for a handful of extra entries per turn -- not worth the complexity for what it would add."""
        recent_ids = [x["id"] for _, p in view.tactics for x in (p.get("playbook") or []) if isinstance(x, dict) and x.get("id")][-6:]
        picks = self.playbook.select(phase_name=phase_name, tactic=tactic, text=text, recent_ids=recent_ids)
        out = [{"id": d["document_id"], "title": d["title"], "move": d["move"], "avoid": d["avoid"], "source": d["source"]}
              for d in picks]
        # a library topic's evidence label (library.json's own honesty rating: strong/mixed/weak) used to be read by
        # search() and thrown away here -- a "weak" finding like sublimation or intellectualization reached the writer
        # with the exact same unqualified confidence as a "strong" one like confirmation bias. `caveat` tells the writer
        # to hedge it the way response-writer.md already asks for elsewhere ("no overclaiming"), instead of stating a
        # thin finding as flatly as a well-replicated one.
        for t in library.search(self.s.knowledge_dir, text, n=2, for_writer=True):
            out.append({"id": t["id"], "title": t["title"], "move": t["note"], "avoid": "", "source": "; ".join(t["sources"]),
                       "caveat": "" if t["evidence"] == "strong" else "this finding is disputed or thin; do not state it flatly"})
        return out[:4]  # the writer gets at most 4 entries total either way (owner's own prompt: "use them invisibly", not a lecture)

    @staticmethod
    def _board_for_writer(board: Board, cand: planner.Candidate) -> dict:
        """What the writer actually sees of the board. `uses` is the full text of the entries this exact move is built on
        (never trimmed); `also_known` is everything else live on the board that did not make the cut this turn -- raised
        from 4 to 10 and widened to include commitments, not just cares_about/cues (owner, 2026-11-25: "RIEN is forgetful,
        that's the issue"). Before this, a board holding up to 8 live entries per list only ever let the writer see 4 of
        the leftovers and none of what the person had committed to; a move citing something from turn 3 would then read
        as having forgotten it by turn 12, even though it was still sitting on the board the whole time, just never
        reaching the one call that writes the words. open_objections also now shows the real cap (8), not a narrower 3."""
        used = set(cand.uses)
        entries = [e for e in [*board.cares_about, *board.cues, *board.commitments, *board.objections, *board.open_threads]
                   if e.id in used]
        rest = [e for e in [*board.cares_about, *board.cues, *board.commitments] if e.id not in used][:10]
        return {"uses": [{"id": e.id, "text": e.text} for e in entries], "also_known": [{"id": e.id, "text": e.text} for e in rest],
                "open_objections": [{"id": o.id, "text": o.text} for o in board.open_objections()][:CAPS["objections"]],
                "how_they_feel": {"warmth": round(board.warmth, 2), "suspicion": round(board.suspicion, 2)}, "style": board.style}

    def _log_v2_tactic(self, sid: str, turn: Turn, objective: Objective | None, decision: TacticDecision, phase: str,
                       mirror_hints: list[str], move: Move, cand: planner.Candidate, playbook_picks: list[dict] | None = None) -> None:
        """The TACTIC event the reveal already reads, plus the v2 fields. `playbook_picks` are the psychology.json entries
        shown to the writer this turn ({id, title, move, avoid, source}; empty when none fit) -- kept on the event itself,
        not just the writer's own context, for two reasons: reveal_extras.py already renders `payload["playbook"]`'s
        title/source for the case notes, and the next turn's recency decay (Playbook.select) reads each entry's `id` back
        from the folded event log, the same way move repetition already does from this same event's `move_id`."""
        self.events.append(sid, EventType.TACTIC, {
            "phase": phase, "playbook": playbook_picks or [], "decision": decision.model_dump(mode="json"), "planner_choice": None,
            "override_reason": None, "ledger": [], "angle": cand.point, "mirror": mirror_hints,
            **({"research": self._turn.research_event} if getattr(self._turn, "research_event", None) else {}),
            "retrieved_source_ids": [], "objective_id": objective.objective_id if objective else None,
            "engine": "v2", "move_id": move.id, "move_source": move.source,
        }, turn_id=turn.turn_id)

    def _record_notes(self, sid: str, turn: Turn, notes, usages: list[Usage]) -> None:
        """Observations and guesses, from the call that ran beside the reply. If it failed or is late, this turn has none."""
        side, participant_ids, view = notes
        if side is None:
            return
        try:
            analysis, u = side.result(timeout=max(0.5, (getattr(self._turn, "deadline", None) or time.monotonic() + 3) - time.monotonic()))
            usages.append(u)
        except Exception as e:  # noqa: BLE001 - a late or failed note-taking call never costs the reply
            self._model_error(sid, turn.turn_id, "analyze", ProviderError(type(e).__name__))
            return
        self._record_observations(sid, turn, analysis)
        self._record_hypotheses(sid, turn, input_event_id=turn.event_ids[0], analysis=analysis, view=view,
                                valid_turn_ids=participant_ids)

    def _await_preread(self, fut: Future | None, turn: Turn, usages: list[Usage], stage: dict[str, int]) -> tuple[bool, Susceptibility | None]:
        """(usable, read). The pre-read's answer after the same quote check apply_changes makes, or (False, None) when it was not
        started, came too late, or failed: the caller then keeps the previous turn's read, so the turn is exactly as it was without it.
        Never raises and never writes a MODEL_ERROR event (a missing optional read is not a failed turn)."""
        if fut is None:
            return False, None
        started = time.monotonic()
        try:
            read, u = fut.result(timeout=self.s.susceptibility_preread_seconds)
        except FutureTimeout:
            log.warning("pre-read took longer than %.1fs; using the previous turn's read", self.s.susceptibility_preread_seconds)
            return False, None
        except Exception as e:  # noqa: BLE001 - any provider failure degrades to the lagged read
            log.warning("pre-read failed: %s: %s", type(e).__name__, str(e)[:160])
            return False, None
        finally:
            stage["preread_wait"] = int((time.monotonic() - started) * 1000)
        usages.append(u)
        return True, susceptibility.accept(read, turn.text)

    def _prediction_check(self, sid: str, turn: Turn, view: View, analysis, board: Board, board_pre: Board) -> None:
        """Compare what the last plan predicted with what the person actually did (R4.5)."""
        if not view.plans:
            return
        ev, p = view.plans[-1]
        chosen = next((c for c in p.get("candidates", []) if c["move_id"] == p.get("move_id")), None)
        pred = (chosen or {}).get("prediction")
        if not pred or any(pc[1].get("plan_event_id") == ev.event_id for pc in view.prediction_checks):
            return
        observed = analysis.stance.stance.value if analysis.stance is not None else None
        pr, ob = STANCE_RANK.get(pred.get("stance_after", "")), STANCE_RANK.get(observed or "")
        a, b = set(_WORD.findall((pred.get("reply") or "").lower())), set(_WORD.findall(turn.text.lower()))
        self.events.append(sid, EventType.PREDICTION_CHECK, {
            "plan_event_id": ev.event_id, "move_id": p.get("move_id"), "predicted_stance": pred.get("stance_after"),
            "observed_stance": observed, "comparable": pr is not None and ob is not None,
            "stance_match": pr is not None and ob is not None and pr == ob,
            "stance_within_one": pr is not None and ob is not None and abs(pr - ob) <= 1,
            "predicted_backlash": pred.get("backlash"), "observed_suspicion_rise": round(board_pre.suspicion - board.suspicion, 3),
            "reply_overlap": round(len(a & b) / max(1, len(a | b)), 3),
            "predicted_reply_chars": len(pred.get("reply") or ""), "actual_reply_chars": len(turn.text),
        }, turn_id=turn.turn_id)

    def _plain_turn(self, session, state, turn, turn_number, usages, ctx, objective, board_now, applied, mirror_hints, why) -> dict:
        """No candidate survived: the proven v1 drafting loop on the best-fitting family, with no plan."""
        sid = session.session_id
        d = MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, categories=["no_candidate"], reason=why)
        self._monitor(sid, turn.turn_id, "PLAN", d)
        decision = TacticDecision(tactic=Tactic.RAPPORT, allowed=True, repetition_count=0, rationale="plain answer: " + why,
                                  persona=TacticChoice(tactic=Tactic.RAPPORT, rationale="").persona)
        self._log_tactic(sid, turn, objective, decision, None, None, [], "", mirror_hints, [], "plain", [])
        reply, final_tactic, rewrites, ended = self._draft_and_monitor(session, turn, ctx, decision, None, usages)
        if ended is not None:
            return self._end_persuasion(session, state, turn, ended[0], ended[1], ended[2], usages)
        self.events.append(sid, EventType.BOARD, {"board": board_now.model_dump(mode="json"), "added": applied.added,
                                                   "discarded": applied.discarded, "version": board_now.version},
                           turn_id=turn.turn_id)
        state.add_tactic(final_tactic.value)
        events_after = self.events.store.list_events(sid)
        state.summary = self._summary(turn_number, fold_events(events_after), objective)
        state.active_objective_id = objective.objective_id if objective else None
        pace = pacing.pacing(events_after, self.s.max_reply_delay_ms)
        return self._emit(session, state, reply, final_tactic, usages, rewrites,
                          extra={"pacing": pace, "moves": [], "engagement": getattr(self._turn, "engagement", None), "engine": "v2"})

    # ------------------------------------------------------------------ two drafts, the better one sent (R5)

    def _write_best(self, session: Session, turn: Turn, ctx: Context, tchoice: TacticChoice, decision: TacticDecision,
                    constraints: list[str], usages: list[Usage], person_texts: list[str], board: Board,
                    cand: planner.Candidate) -> tuple[str, Tactic, int, str | None]:
        sid = session.session_id
        backup = getattr(self.provider, "backup_writer_model", None)
        primary = self.s.writer_model_id or None
        jobs: list[tuple[str, Future]] = []
        try:
            self._guard("write_response")
        except ProviderError as e:
            self._model_error(sid, turn.turn_id, "write_response", e)
            return self._rewrite_loop(session, turn, ctx, decision, usages, [])
        if backup and primary:
            jobs.append((primary, self._work.submit(self.provider.write_response, ctx, tchoice, constraints, primary)))
            jobs.append((backup, self._work.submit(self.provider.write_response, ctx, tchoice, constraints, backup)))
        else:
            jobs.append(("writer", self._work.submit(self.provider.write_response, ctx, tchoice, constraints)))
        drafts: list[tuple[str, str]] = []
        notes: list[str] = []
        fixes: list[str] = []  # the failed checks' own instructions, handed to the rewrite (not just "style: theatre")
        pending = {f: label for label, f in jobs}
        deadline_first = time.monotonic() + 12.0
        got_first_at: float | None = None
        while pending:
            wait_for = (SECOND_DRAFT_WAIT if got_first_at is not None else max(0.1, deadline_first - time.monotonic()))
            done, _ = wait(list(pending), timeout=wait_for, return_when=FIRST_COMPLETED)
            if not done:
                break
            for f in done:
                label = pending.pop(f)
                try:
                    text, u = f.result()
                    usages.append(u)
                    drafts.append((label, text))
                    got_first_at = got_first_at or time.monotonic()
                except GuardrailBlocked:
                    notes.append("the output guardrail blocked a draft")
                except ProviderError as e:
                    self._model_error(sid, turn.turn_id, "write_response", e)
        recent_ai = [t.text for t in ctx.recent_turns if t.speaker == "ENTITY"]
        cleared: list[tuple[str, str]] = []
        for label, text in drafts:
            draft = self._repair(text, recent_ai)
            v = self._code_verdict(draft, ctx)
            if v.allowed:
                v = safety.check_style(draft, recent_ai) or v
            if not v.allowed or not draft:
                self._monitor(sid, turn.turn_id, "OUTPUT", v, attempt=1, draft=label)
                notes.append(v.reason or "a draft failed a rule")
                fixes += [c for c in (v.required_rewrite_constraints or []) if c not in fixes]
                continue
            cleared.append((label, draft))
        # the model checks, side by side for both drafts
        results: list[tuple[str, str, MonitorDecision]] = []
        checks = []
        for label, draft in cleared:
            try:
                self._guard("monitor_output")
                fm = self._work.submit(self.provider.monitor_output, ctx, draft)
                ff = self._work.submit(self.provider.check_facts, ctx, draft) if safety.has_checkable_claim(draft) else None
                checks.append((label, draft, fm, ff))
            except ProviderError as e:
                self._model_error(sid, turn.turn_id, "monitor_output", e)
        for label, draft, fm, ff in checks:
            try:
                verdict, u = fm.result(timeout=12)
                usages.append(u)
            except Exception as e:  # noqa: BLE001
                self._model_error(sid, turn.turn_id, "monitor_output", ProviderError(str(e)[:80]))
                continue
            if verdict.allowed and verdict.decision == MonitorKind.ALLOW and ff is not None:
                verdict = self._fact_check(sid, turn, ctx, draft, usages, ff)
            self._monitor(sid, turn.turn_id, "OUTPUT", verdict, attempt=1, draft=label)
            if verdict.allowed and verdict.decision == MonitorKind.ALLOW:
                results.append((label, draft, verdict))
            else:
                notes.append(verdict.reason or "a draft was intercepted")
                fixes += [c for c in (verdict.required_rewrite_constraints or []) if c not in fixes]
        if results:
            point_words = referee.words(cand.point)

            def fit(item):
                _, d, _ = item
                plain = referee.plain_words(d, person_texts)
                primary_bonus = 0.1 if primary and item[0] == primary else 0.0
                return (len(point_words & referee.words(d)) / max(1, len(point_words))) - plain.penalty - 0.0005 * len(d) \
                    + primary_bonus

            best = max(results, key=fit)
            ev = self.events.append(sid, EventType.DRAFTS, {
                "drafts": [{"writer": lbl, "sent": lbl == best[0], "chars": len(d)} for lbl, d, _ in results],
                "failed": notes[:4], "picked": best[0]}, turn_id=turn.turn_id)
            return best[1], tchoice.tactic, 0, ev.event_id
        self.events.append(sid, EventType.DRAFTS, {"drafts": [], "failed": notes[:4], "picked": None}, turn_id=turn.turn_id)
        return self._rewrite_loop(session, turn, ctx, decision, usages, notes, fixes)

    def _rewrite_loop(self, session, turn, ctx, decision, usages, notes, fixes=None) -> tuple[str, Tactic, int, str | None]:
        """Neither draft cleared the checks: v1's rewrite loop (up to four attempts, then a quick plain reply), told what failed
        and the failed checks' own instructions for fixing it."""
        self._turn.extra_constraints = ([f"An earlier draft failed because: {n}" for n in notes[:2]] if notes else []) \
            + list(fixes or [])[:4]
        reply, tactic, rewrites, ended = self._draft_and_monitor(session, turn, ctx, decision, None, usages)
        if ended is not None:
            return reply, Tactic.SAFE_FALLBACK, rewrites, None
        return reply, tactic, rewrites, None
