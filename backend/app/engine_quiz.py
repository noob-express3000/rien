"""Study activity inside a session: live quiz rounds and card results, as recorded events.

A mixin like the others: it relies on the attributes Engine sets in __init__. Nothing here changes how the chat works.
"""

from __future__ import annotations

import random

from . import library, quiz, safety
from .engine_common import EngineError
from .folding import fold_events
from .models import EventType, SessionState, SessionStatus, Speaker, Tactic, TacticChoice
from .providers import GuardrailBlocked, ProviderError

QUIZ_LIMIT = 40  # live quiz rounds per session: each is a writer-model call, and study sessions need no agreement
TUTOR_LIMIT = 40  # tutor answers per session, for the same reason
TUTOR_WORDS = 220  # an answer longer than this is cut at a sentence
TUTOR_REFUSED = ("I won't go there. Ask me how a tactic works, why a bias catches people, or how to spot a scam, "
                 "and I'll explain.")


class QuizMixin:
    _rng = random.Random()

    def _play_session(self, session_id: str):
        """Study runs under a study-only session (or, as before, a consented live chat, whose reveal then counts the results)."""
        session = self.get_session(session_id)
        if session.status in (SessionStatus.STUDY, SessionStatus.ARCADE) or (session.status == SessionStatus.ACTIVE and session.consent_at):
            return session
        raise EngineError(409, "session_not_active", "this needs an active session")

    def quiz_round(self, session_id: str) -> dict:
        """A live round: RIEN writes a short message with a secret tactic; the participant names it. Under a study-only
        session there is no chat, so the writer gets a blank stand-in context: nothing about the person is sent."""
        session = self._play_session(session_id)
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.QUIZ_ROUND) >= QUIZ_LIMIT:
            raise EngineError(429, "quiz_limit", "that is enough rounds for one session")
        self.require_budget(session)
        self.charge(session.participant_code_hash, "quiz")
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

    def tutor(self, session_id: str, text: str, history: list[dict]) -> dict:
        """Study's tutor: Rien with the persuasion engine off, answering from the library. Nothing about any chat is sent, and the
        question and answer are not stored: only their sizes, the topics used and the cost (for the session cap)."""
        session = self._play_session(session_id)
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.TUTOR) >= TUTOR_LIMIT:
            raise EngineError(429, "tutor_limit", "that is enough questions for one session")
        text = safety.strip_emoji(" ".join(text.split()))[:600]
        if not text:
            raise EngineError(422, "empty", "ask something")
        self.require_budget(session)
        self.charge(session.participant_code_hash, "tutor")
        usages = []
        try:
            blocked, u = self.provider.check_input(text)
            if u:
                usages.append(u)
        except ProviderError as e:
            raise EngineError(503, "tutor_unavailable", "the tutor is not available just now; try again") from e
        notes, out = [], TUTOR_REFUSED
        if not blocked:
            recent = " ".join(t["text"] for t in history[-2:])
            notes = library.search(self.s.knowledge_dir, f"{text} {text} {recent}")  # the question counts double
            try:
                out, u = self.provider.tutor(text, history[-6:], notes)
                usages.append(u)
                out = _trim(safety.strip_emoji(out.strip()), TUTOR_WORDS) or TUTOR_REFUSED
            except GuardrailBlocked:
                out = TUTOR_REFUSED
            except ProviderError as e:
                raise EngineError(503, "tutor_unavailable", "the tutor is not available just now; try again") from e
        topics = [n["id"] for n in notes]
        self.events.append(session_id, EventType.TUTOR, {"chars_in": len(text), "chars_out": len(out), "blocked": blocked,
                                                         "topics": topics, "usage": self._usage_payload(usages)})
        return {"text": out, "topics": topics}

    def analyse(self, session_id: str, text: str) -> dict:
        """Analyse a pasted chat. Nothing is stored: the log keeps sizes, the labels found, what code dropped, and the cost."""
        from . import analyse as an

        session = self._play_session(session_id)
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.ANALYSIS) >= an.ANALYSE_LIMIT:
            raise EngineError(429, "analyse_limit", "that is enough analyses for one session")
        text = text.replace("\r\n", "\n").strip()
        if not text:
            raise EngineError(422, "empty", "paste a chat first")
        if len(text) > an.MAX_CHARS:
            raise EngineError(413, "too_long", f"that is {len(text):,} characters; trim it to {an.MAX_CHARS:,} and try again")
        self.require_budget(session)
        self.charge(session.participant_code_hash, "analyse")
        masked = an.mask(text)
        chat, aliases = an.pseudonymise(masked)  # names never reach the model; they are put back below, in memory only
        try:
            raw, u = self.provider.analyse_chat(chat, an.labels_for_prompt())
        except ProviderError as e:
            raise EngineError(503, "analyse_unavailable", "the analysis is not available just now; try again") from e
        result, dropped = an.clean(raw, chat)
        result = an.restore(result, aliases)
        self.events.append(session_id, EventType.ANALYSIS, {
            "chars_in": len(text), "masked": masked != text, "findings": len(result["findings"]),
            "labels": [f["label"] for f in result["findings"]], "dropped": dropped, "usage": self._usage_payload([u])})
        return {**result, "masked": masked != text}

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


def _trim(text: str, words: int) -> str:
    """At most `words` words, cut after the last full sentence that fits."""
    parts = text.split()
    if len(parts) <= words:
        return text
    cut = " ".join(parts[:words])
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: end + 1] if end > 0 else cut + "…"


def explain(tactic: str) -> str:
    from .reveal_text import TACTIC_EXPLANATIONS

    return TACTIC_EXPLANATIONS.get(tactic, tactic)
