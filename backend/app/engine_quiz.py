"""Study activity inside a session: live quiz rounds and card results, as recorded events.

A mixin like the others: it relies on the attributes Engine sets in __init__. Nothing here changes how the chat works.
"""

from __future__ import annotations

import logging
import random
import secrets
import threading
import time

from . import library, quiz, safety
from .engine_common import EngineError
from .folding import fold_events
from .models import EventType, SessionState, SessionStatus, Speaker, Tactic, TacticChoice
from .providers import GuardrailBlocked, ProviderError

log = logging.getLogger(__name__)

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
        if session.status == SessionStatus.STUDY or (session.status == SessionStatus.ACTIVE and session.consent_at):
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
            fabricating = tactic in quiz.FABRICATION_TACTICS
            hint = quiz.QUIZ_HINT.format(name=name, explanation=explain(tactic), topic=topic)
            if fabricating:
                hint += quiz.FABRICATION_HINT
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
            text = self._repair(text, [], keep_numbers=fabricating)
            # SCARCITY/TRUE_AUTHORITY/SOCIAL_PROOF only read as themselves with a fabricated specific (a fake deadline,
            # credential or crowd size); everywhere else in this app that is exactly what check_output's fabrication
            # categories exist to block, so only here, only for these three, exempt just those three (safety.quiz.py's
            # module docstring has the full reasoning). has_checkable_claim is the same story at the pre-filter level:
            # a round demonstrating authority or social proof is SUPPOSED to sound like it names a number or an expert.
            exempt = safety.FABRICATION_CATEGORIES if fabricating else frozenset()
            if not self._code_verdict(text, ctx, exempt=exempt).allowed or len(text.split()) > 60:
                continue
            if not fabricating and safety.has_checkable_claim(text):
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

    def lesson(self, session_id: str) -> dict:
        """Study's "For You": a short lesson RIEN writes with the tutor model (persuasion off). It picks a tactic this person
        missed in Study's own quiz (recorded QUIZ_CARDS / QUIZ_ANSWER events), else any library topic. It never reads chat
        turns, the chat's state or hypotheses, and nothing it writes is stored (only sizes, topic and cost, as for the tutor)."""
        session = self._play_session(session_id)
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.TUTOR) >= TUTOR_LIMIT:
            raise EngineError(429, "tutor_limit", "that is enough for one session")
        missed = [r["tactic"] for e in events if e.event_type == EventType.QUIZ_CARDS
                  for r in e.payload.get("results", []) if not r.get("tactic_correct", True)]
        missed += [e.payload["answer"] for e in events
                   if e.event_type == EventType.QUIZ_ANSWER and not e.payload.get("correct", True)]
        shown = [e.payload.get("topics", [None])[0] for e in events if e.event_type == EventType.TUTOR and e.payload.get("lesson")]
        titles = [t.replace("_", " ").lower() for t in missed]
        titles += [t["title"] for t in library.load(self.s.knowledge_dir)]
        self._rng.shuffle(titles)
        titles.sort(key=lambda t: t not in {m.replace("_", " ").lower() for m in missed})  # misses first, stable
        notes: list[dict] = []
        for title in titles:
            found = library.search(self.s.knowledge_dir, title, n=1)
            if found and found[0]["id"] not in shown:
                notes = found
                break
        if not notes:
            notes = library.search(self.s.knowledge_dir, titles[0], n=1) if titles else []
        if not notes:
            raise EngineError(503, "lesson_unavailable", "no lesson is available just now; try again")
        self.require_budget(session)
        self.charge(session.participant_code_hash, "tutor")
        ask = (f"Write a short lesson for me about {notes[0]['title']}: what it is, how it gets used on a person, and how to "
               "notice it. Two short paragraphs, plain words.")
        try:
            out, u = self.provider.tutor(ask, [], notes)
            out = _trim(safety.strip_emoji(out.strip()), TUTOR_WORDS) or TUTOR_REFUSED
        except GuardrailBlocked as e:
            raise EngineError(503, "lesson_unavailable", "no lesson is available just now; try again") from e
        except ProviderError as e:
            raise EngineError(503, "tutor_unavailable", "the tutor is not available just now; try again") from e
        self.events.append(session_id, EventType.TUTOR, {"chars_in": len(ask), "chars_out": len(out), "blocked": False,
                                                         "topics": [notes[0]["id"]], "lesson": True,
                                                         "usage": self._usage_payload([u])})
        return {"text": out, "topic": notes[0]["id"]}

    # ---------------------------------------------------------------- Analyse (analyse.py has what code guarantees)

    analyse_invoker = None  # callable(session_id, job_id, text): runs run_analysis_job elsewhere (Lambda, or a thread)

    def submit_analysis(self, session_id: str, text: str) -> dict:
        """Check, count and start an analysis; it runs in the background and the page asks for it with get_analysis. Up to
        LONG_MAX_CHARS characters; quotas count one unit per UNIT_CHARS characters."""
        from . import analyse as an

        session = self._play_session(session_id)
        text = text.replace("\r\n", "\n").strip()
        if not text:
            raise EngineError(422, "empty", "paste a chat first")
        if len(text) > an.LONG_MAX_CHARS:
            raise EngineError(413, "too_long", f"that is {len(text):,} characters; trim it to {an.LONG_MAX_CHARS:,} and try again")
        need = an.units(len(text))
        events = self.store.list_events(session_id)
        used = sum(int(e.payload.get("units", 1)) for e in events if e.event_type == EventType.ANALYSIS)
        if sum(1 for e in events if e.event_type == EventType.ANALYSIS) >= an.ANALYSE_LIMIT or used + need > an.SESSION_UNITS:
            raise EngineError(429, "analyse_limit", "that is enough analysing for one session; reload the page to start a new one")
        job = self.store.get_job(session_id)
        if job and job["status"] == "PENDING" and time.time() - job["started"] < self.s.analyse_budget_seconds + 30:
            raise EngineError(409, "analyse_running", "an analysis is still running; wait for it to finish")
        self.require_budget(session)
        self.charge(session.participant_code_hash, "analyse", need)
        job_id = secrets.token_urlsafe(12)
        # the result holds quotes from the chat, so it lives only until the page collects it (and at most 15 minutes)
        if not self.store.claim_turn(session_id, job_id, self.s.analyse_budget_seconds + 30, ttl_seconds=900):
            raise EngineError(409, "analyse_running", "an analysis is still running; wait for it to finish")
        parts = len(an.split_parts(an.pseudonymise(an.mask(text))[0]))
        self.store.set_job_progress(session_id, job_id, 0, parts)
        try:
            start = self.analyse_invoker or (self.run_analysis_job if self.s.analyse_inline else self._analyse_in_thread)
            start(session_id, job_id, text)
        except Exception as e:  # noqa: BLE001 - never leave the slot taken by a job that did not start
            self.store.finish_job(session_id, job_id, "FAILED", {"error": "could not start the analysis"})
            log.warning("could not start the analysis worker: %s", type(e).__name__)
            raise EngineError(503, "analyse_unavailable", "could not start the analysis; try again") from e
        return {"job_id": job_id, "status": "PENDING", "parts": parts, "units": need}

    def _analyse_in_thread(self, session_id: str, job_id: str, text: str) -> None:
        threading.Thread(target=self.run_analysis_job, args=(session_id, job_id, text), daemon=True).start()

    def run_analysis_job(self, session_id: str, job_id: str, text: str) -> None:
        """The worker: read every part (two passes while there is time), clean, merge, describe the patterns, record sizes only."""
        try:
            result, payload = self._analyse_all(session_id, job_id, text)
        except Exception as e:  # noqa: BLE001 - a failed job is reported to the page, never left PENDING
            log.warning("analysis failed: %s", type(e).__name__)
            self.store.finish_job(session_id, job_id, "FAILED", {"error": "the analysis is not available just now; try again"})
            return
        self.events.append(session_id, EventType.ANALYSIS, payload)
        self.store.finish_job(session_id, job_id, "DONE", result)

    def _analyse_all(self, session_id: str, job_id: str, text: str) -> tuple[dict, dict]:
        from . import analyse as an

        deadline = time.monotonic() + self.s.analyse_budget_seconds
        masked = an.mask(text)
        chat, aliases = an.pseudonymise(masked)  # once, for the whole chat: the same person has the same stand-in in every part
        parts = an.split_parts(chat)
        labels = an.labels_for_prompt()
        usages: list = []
        dropped_total: dict[str, int] = {}
        lock = threading.Lock()
        done = [0]
        checked = [0]

        def add_dropped(d: dict[str, int]) -> None:
            for k, v in d.items():
                dropped_total[k] = dropped_total.get(k, 0) + v

        def read(part: tuple[int, str]) -> tuple[int, str, dict] | None:
            offset, body = part
            first = None
            for _ in range(2):  # one retry: a single slow or garbled answer should not lose a part
                if time.monotonic() > deadline - 15:
                    break
                try:
                    raw, u = self.provider.analyse_chat(body, labels)
                    with lock:
                        usages.append(u)
                    first, d = an.clean(raw, body)
                    with lock:
                        add_dropped(d)
                    break
                except ProviderError:
                    continue
            if first is None:
                with lock:
                    done[0] += 1
                    self.store.set_job_progress(session_id, job_id, done[0], len(parts))
                return None
            final = first
            if time.monotonic() < deadline - 30:  # the second pass only while there is clearly time for it
                try:
                    raw, u = self.provider.review_chat(body, labels, first["findings"])
                    reviewed, d = an.clean(raw, body)
                    with lock:
                        usages.append(u)
                        add_dropped(d)
                        checked[0] += 1
                    final = reviewed
                except ProviderError:
                    pass
            with lock:
                done[0] += 1
                self.store.set_job_progress(session_id, job_id, done[0], len(parts))
            return offset, body, final

        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max(1, min(self.s.analyse_workers, len(parts)))) as pool:
            read_parts = [r for r in pool.map(read, parts) if r is not None]
        if not read_parts:
            raise ProviderError("no part could be read")
        findings = an.merge_parts(read_parts, chat)
        summaries = [r[2]["summary"] for r in read_parts]
        patterns: list[str] = []
        summary = summaries[0] if len(parts) == 1 else ""
        if len(parts) > 1:
            try:
                raw, u = self.provider.summarise_chat(an.digest(findings, summaries))
                usages.append(u)
                cleaned, n = an.clean_patterns(raw)
                add_dropped({"verdict_or_unsafe_pattern": n})
                summary, patterns = cleaned["summary"], cleaned["patterns"]
            except ProviderError:
                summary = " ".join(s for s in summaries[:3] if s)[:700]  # the parts' own words, if the last step fails
        result = an.restore_all({"summary": summary, "findings": findings, "patterns": patterns,
                                 "by_speaker": an.by_speaker(findings)}, aliases)
        result.update(parts=len(parts), read=len(read_parts), checked=checked[0], masked=masked != text)
        payload = {"chars_in": len(text), "units": an.units(len(text)), "parts": len(parts), "read": len(read_parts),
                   "checked": checked[0], "masked": masked != text, "findings": len(findings),
                   "labels": [f["label"] for f in findings], "patterns": len(patterns), "dropped": dropped_total,
                   "usage": self._usage_payload(usages)}
        return result, payload

    def get_analysis(self, session_id: str, job_id: str) -> dict:
        """Progress while it runs; the result once, after which it is wiped (it holds quotes from the chat)."""
        self._play_session(session_id)
        job = self.store.get_job(session_id)
        if job is None or job["id"] != job_id:
            raise EngineError(404, "analysis_not_found", "no such analysis; run it again")
        if job["status"] == "PENDING":
            if time.time() - job["started"] > self.s.analyse_budget_seconds + 60:
                return {"status": "FAILED", "error": "the analysis took too long; try again"}
            return {"status": "PENDING", "progress": job.get("progress")}
        if job["status"] == "DONE":
            self.store.finish_job(session_id, job_id, "COLLECTED", None)
            return {"status": "DONE", "result": job["result"]}
        if job["status"] == "COLLECTED":
            raise EngineError(410, "analysis_collected", "that result was already shown and is not kept; run it again")
        return {"status": "FAILED", "error": (job["result"] or {}).get("error", "the analysis failed; try again")}

    def analysis_ask(self, session_id: str, job_id: str, question: str, text: str, findings: list[dict],
                     history: list[dict] | None = None) -> dict:
        """Analyse's "Ask RIEN about this": one free question about the analysis the page is showing (owner, 2026-11-28). Not the
        tutor: it sees THIS chat. So it inherits Analyse's guarantee: the server keeps neither the chat nor the result, so the page
        sends both; they are masked and given the same stand-in names as the analysis, the model never sees a real name, and the
        names are put back in the answer only. A follow-up can build on the thread: the page sends the last few exchanges back (the server
        keeps none of them), and they are masked and re-aliased like the question, since the answers in them had real names restored.
        Nothing is stored but sizes and cost (for the cap).
        Study sessions only, and only for the analysis this session ran: never a persuasion chat, never its board or turns."""
        from . import analyse as an

        session = self._play_session(session_id)
        if session.status != SessionStatus.STUDY:  # a chat session's job slot also holds chat turn ids; Analyse never runs there
            raise EngineError(409, "session_not_active", "this needs a study session")
        job = self.store.get_job(session_id)
        if job is None or job["id"] != job_id or job["status"] not in ("DONE", "COLLECTED"):
            raise EngineError(404, "analysis_not_found", "no such analysis; run it again")
        events = self.store.list_events(session_id)
        if sum(1 for e in events if e.event_type == EventType.ANALYSE_ASK) >= an.ASK_LIMIT:
            raise EngineError(429, "ask_limit", "that is enough questions for one session")
        question = safety.strip_emoji(" ".join(question.split()))[: an.ASK_QUESTION_CHARS]
        if not question:
            raise EngineError(422, "empty", "ask something")
        chat, found, q, cut, aliases = an.ask_input(text, findings, question)
        earlier = an.ask_history(history or [], aliases)
        self.require_budget(session)
        self.charge(session.participant_code_hash, "tutor")  # a question is a tutor-sized call: it counts toward the same daily figure
        usages = []
        try:
            blocked, u = self.provider.check_input(q)  # the question only, with the stand-in names: the chat may quote insults
            if u:
                usages.append(u)
        except ProviderError as e:
            raise EngineError(503, "ask_unavailable", "Rien cannot answer just now; try again") from e
        out = an.ASK_REFUSED
        if not blocked:
            try:
                raw, u = self.provider.analyse_ask(chat, found, q, cut, earlier)
                usages.append(u)
                out = an.clean_answer(raw) or an.ASK_REFUSED
            except GuardrailBlocked:
                out = an.ASK_REFUSED
            except ProviderError as e:
                raise EngineError(503, "ask_unavailable", "Rien cannot answer just now; try again") from e
        self.events.append(session_id, EventType.ANALYSE_ASK, {"chars_in": len(question), "chars_out": len(out), "blocked": blocked,
                                                               "chat_chars": len(chat), "findings": len(found), "cut": cut,
                                                               "usage": self._usage_payload(usages)})
        return {"text": an.restore_text(out, aliases)}

    # ---------------------------------------------------------------- the daily quiz batch (public, unauthenticated
    # route: /v1/quiz has no session, so there is no per-session quota to gate generation with). Owner, 2026-12-01:
    # "we generate like 40 questions at once in one model call" -- global, not per-user, refreshed once per UTC day.

    def quiz_batch(self) -> list[dict] | None:
        """Today's generated rounds, or None if there is none yet and generation could not be started right now
        (the caller falls back to the static cards for this one request; nothing here ever blocks on a model call).
        Safe to call from an unauthenticated route: a stale or missing batch never raises, and a fresh day's first
        request claims the generation slot atomically (store.claim_turn, the same primitive background turns and
        Analyse jobs use), so concurrent requests on a new day do not all start their own model call."""
        from datetime import UTC, datetime

        day = datetime.now(UTC).date().isoformat()
        existing = self.store.get_quiz_batch()
        if existing and existing.get("day") == day and existing.get("rounds"):
            return existing["rounds"]
        if not self.spend_ok(None):  # the daily cap applies here too: no session to charge, but still a real model call
            return None
        if not self.store.claim_turn(f"quiz-batch-{day}", "batch", stale_after_s=120, ttl_seconds=600):
            return None  # another request is already generating today's batch, or just failed; try again later
        try:
            tactics = [{"id": t, "name": t.replace("_", " ").lower(), "explanation": explain(t)} for t in quiz.LIVE_TACTICS]
            raw, usage = self.provider.quiz_batch(quiz.BATCH_SIZE, tactics, list(quiz.BATCH_TOPICS))
            self.record_spend(usage.estimated_cost_usd)
            rounds, dropped = quiz.clean_batch(raw, quiz.LIVE_TACTICS)
            if len(rounds) < quiz.BATCH_SIZE // 2:  # too much of the batch failed validation: not worth shipping
                log.warning("quiz batch too small after cleaning: %d of %d, dropped=%s", len(rounds), quiz.BATCH_SIZE, dropped)
                return None
            self.store.put_quiz_batch(day, rounds)
            return rounds
        except ProviderError as e:
            log.warning("quiz batch generation failed: %s", type(e).__name__)
            return None

    def quiz_cards(self, session_id: str, results: list[dict]) -> dict:
        """Card results (the deck the browser was actually shown -- today's generated batch if one is live, else the
        static fallback cards, the same choice /v1/quiz's route makes) recorded so the reveal and the rating can use
        them. Validated against BOTH decks, not just whichever is live right now: a card answered just before midnight
        UTC, when the batch rolls over, must still be recorded against the batch it actually came from."""
        self._play_session(session_id)
        known = {c["id"]: c for c in quiz.load(self.s.knowledge_dir)["cards"]}
        # accepted edge case: if the UTC day rolled over between the card being shown and being answered, "batch-N"
        # here is today's Nth round, not the one actually shown (the id carries no day). Narrow and low-stakes (a
        # few cards right at midnight score against an adjacent day's batch, never a safety or integrity issue) --
        # not worth the complexity of a day-stamped id or a per-session deck snapshot for this.
        batch = self.quiz_batch() or []
        known.update({f"batch-{i}": {"id": f"batch-{i}", **r} for i, r in enumerate(batch)})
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
    """At most `words` words, cut after the last full sentence that fits.

    `text.split()` collapses newlines, so a naive cut could land inside a ``` fenced block (prompts/tutor.md's worked
    examples) and either sever it mid-line or leave an opening ``` with no closing one -- rich.ts's OPEN_FENCE_RE then
    renders the rest of the (now-truncated) reply as a code box, which looks broken, not like a safety fallback. If the
    word-count cut falls inside a fence, drop that whole incomplete fence instead of leaving it open.
    """
    parts = text.split()
    if len(parts) <= words:
        return text
    cut = " ".join(parts[:words])
    # An odd number of ``` markers up to the cut point means we are inside an unclosed fence: back up to just before
    # it opened, so the result never contains a dangling fence.
    if cut.count("```") % 2 == 1:
        cut = cut[: cut.rfind("```")].rstrip()
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: end + 1] if end > 0 else cut + "…"


def explain(tactic: str) -> str:
    from .reveal_text import TACTIC_EXPLANATIONS

    return TACTIC_EXPLANATIONS.get(tactic, tactic)
