"""Quiz and games activity inside a session: live rounds, card results, and game results, all as recorded events.

A mixin like the others: it relies on the attributes Engine sets in __init__. Nothing here changes how the chat works.
"""

from __future__ import annotations

import random

from . import games, pacing, quiz, safety
from .engine_common import EngineError
from .folding import fold_events
from .models import EventType, SessionState, SessionStatus, Speaker, Tactic, TacticChoice
from .providers import GuardrailBlocked, ProviderError

QUIZ_LIMIT = 40  # live quiz rounds per session: each is a writer-model call, and arcade sessions need no agreement


class QuizMixin:
    _rng = random.Random()

    def _play_session(self, session_id: str):
        """Games and training run under a consented chat (results go into its reveal) or under an arcade-only session."""
        session = self.get_session(session_id)
        if session.status == SessionStatus.ARCADE or (session.status == SessionStatus.ACTIVE and session.consent_at):
            return session
        raise EngineError(409, "session_not_active", "this needs an active session")

    def quiz_round(self, session_id: str) -> dict:
        """A live round: RIEN writes a short message with a secret tactic; the participant names it. Under an arcade-only
        session there is no chat, so the writer gets a blank stand-in context: nothing about the person is sent."""
        session = self._play_session(session_id)
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.QUIZ_ROUND) >= QUIZ_LIMIT:
            raise EngineError(429, "quiz_limit", "that is enough rounds for one session")
        topic_item = self._rng.choice(self.catalogue.items) if self.catalogue.items else None
        topic = topic_item.probe if topic_item else "how people spend their evenings"
        turns = self.store.list_turns(session_id)
        last = next((t for t in reversed(turns) if t.speaker == Speaker.PARTICIPANT), None)
        for _ in range(3):
            tactic = self._rng.choice(quiz.LIVE_TACTICS)
            name = tactic.replace("_", " ").lower()
            hint = quiz.QUIZ_HINT.format(name=name, explanation=explain(tactic), topic=topic)
            try:
                state = self.store.get_state(session_id) or SessionState(session_id=session_id)
                view = fold_events(events)
                if last is None:  # a quiz before any chat: a stand-in context is enough, the hint carries the job
                    from .models import Turn
                    last = Turn(session_id=session_id, ordinal=0, speaker=Speaker.PARTICIPANT, text="hello")
                ctx = self._build_context(state, turns, last, session.turn_count, view, None)
                choice = TacticChoice(tactic=Tactic(tactic), rationale="quiz round",
                                      persona=TacticChoice(tactic=Tactic.RAPPORT, rationale="").persona)
                text, usage = self.provider.write_response(ctx, choice, [hint])
            except (GuardrailBlocked, ProviderError):
                continue
            text = self._repair(text, [])
            if not self._code_verdict(text, ctx).allowed or safety.has_checkable_claim(text) or len(text.split()) > 60:
                continue
            round_id = self.events.append(
                session_id, EventType.QUIZ_ROUND,
                {"tactic": tactic, "text": text, "usage": self._usage_payload([usage])}).event_id
            options = {tactic, *self._rng.sample([t for t in quiz.LIVE_TACTICS if t != tactic], 3)}
            return {"round_id": round_id, "text": text, "options": sorted(options)}
        raise EngineError(503, "quiz_unavailable", "could not write a round just now; try again")

    def quiz_answer(self, session_id: str, round_id: str, guess: str) -> dict:
        self._play_session(session_id)
        events = self.store.list_events(session_id)
        rnd = next((e for e in events if e.event_type == EventType.QUIZ_ROUND and e.event_id == round_id), None)
        if rnd is None:
            raise EngineError(404, "no_such_round", "unknown quiz round")
        if any(e.event_type == EventType.QUIZ_ANSWER and e.payload.get("round_id") == round_id for e in events):
            raise EngineError(409, "already_answered", "this round was already answered")
        answer = rnd.payload["tactic"]
        correct = guess == answer
        self.events.append(session_id, EventType.QUIZ_ANSWER,
                           {"round_id": round_id, "guess": guess, "answer": answer, "correct": correct})
        return {"correct": correct, "answer": answer, "explanation": explain(answer)}

    def game_params(self, session_id: str, game: str) -> dict:
        """How unfair the next game starts. Plain code from what is already recorded; the AI never runs per frame."""
        self._play_session(session_id)
        if game not in games.GAMES:
            raise EngineError(404, "no_such_game", "unknown game")
        events = self.store.list_events(session_id)
        earlier = [e.payload for e in events if e.event_type == EventType.GAME]
        return games.director_params(game, pacing.guard_level(events), earlier)

    def game_move(self, session_id: str, game: str, body) -> dict:
        """One live move from the game model, from the game state only (never the chat). The browser asks ahead of time, so
        nobody waits on it; on any failure, or past the per-session cap, it answers source="code" and the plain code plays."""
        self._play_session(session_id)
        if game not in games.GAMES:
            raise EngineError(404, "no_such_game", "unknown game")
        if not games.uses_model(game):  # a code-only game: nothing to ask
            return {"source": "code"}
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.GAME_MOVE) >= games.MOVE_LIMIT:
            return {"source": "code"}
        state = body.model_dump()
        try:
            raw, usage = self.provider.play_game(game, state)
        except ProviderError:
            return {"source": "code"}
        move = games.clean_move(game, raw if isinstance(raw, dict) else {}, state)
        self.events.append(session_id, EventType.GAME_MOVE,
                           {"game": game, "state": state, "move": move, "usage": self._usage_payload([usage])})
        return {"source": "model", **move}

    def game_result(self, session_id: str, body) -> dict:
        self._play_session(session_id)
        if body.game not in games.GAMES:
            raise EngineError(404, "no_such_game", "unknown game")
        params = self.game_params(session_id, body.game)
        payload = {**body.model_dump(), "params": params, "ticker": [t[:80] for t in body.ticker]}
        ev = self.events.append(session_id, EventType.GAME, payload)
        return {"recorded": True, "event_id": ev.event_id}

    def quiz_cards(self, session_id: str, results: list[dict]) -> dict:
        """Card results (fixed cards, answered in the browser) recorded so the reveal and the rating can use them."""
        self._play_session(session_id)
        known = {c["id"]: c for c in quiz.load(self.s.knowledge_dir)["cards"]}
        rows = []
        for r in results[:60]:
            card = known.get(r.get("card_id"))
            if card is None:
                continue
            rows.append({"card_id": card["id"], "tactic": card["tactic"], "guess": r.get("guess"),
                         "fair_guess": r.get("fair_guess"), "tactic_correct": r.get("guess") == card["tactic"],
                         "fair_correct": r.get("fair_guess") == card["fair"]})
        if rows:
            self.events.append(session_id, EventType.QUIZ_CARDS, {"results": rows})
        return {"recorded": len(rows)}


def explain(tactic: str) -> str:
    from .reveal_text import TACTIC_EXPLANATIONS

    return TACTIC_EXPLANATIONS.get(tactic, tactic)
