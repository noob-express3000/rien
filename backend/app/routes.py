"""HTTP API (FastAPI). Thin: all rules live in the engine (engine*.py) and safety/."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from . import clock, quiz
from .config import CONSENT_VERSION
from .engine import Engine, EngineError
from .models import (
    AccessIn,
    AnalyseAskIn,
    AnalyseIn,
    ConsentIn,
    MessageIn,
    QuizAnswerIn,
    QuizCardsIn,
    RatingIn,
    Session,
    Speaker,
    SpotIn,
    StudyIn,
    TutorIn,
)

router = APIRouter()


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def bearer(authorization: str | None = Header(default=None)) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def auth_session(
    session_id: str, engine: Engine = Depends(get_engine), token: str | None = Depends(bearer)
) -> Session:
    return engine.authenticate(session_id, token)


# ---- local (non-S3) signed report links: the analogue of an S3 presigned URL --------------------


def sign_report(secret: str, session_id: str, exp: int) -> str:
    return hmac.new(secret.encode(), f"report:{session_id}:{exp}".encode(), hashlib.sha256).hexdigest()


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/v1/sessions")
def create_session(engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    s = engine.create_session()  # consent-pending; makes NO model call
    return {
        "session_id": s.session_id,
        "consent_version": s.consent_version,
        "disclosure": engine.disclosure_text(),
        "max_turns": s.max_turns,
        "invite_required": engine.s.require_invite,
    }


@router.post("/v1/study")
def create_study(body: StudyIn | None = None, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    s, token = engine.create_study(body.code if body else "")  # study only; needs the invite code; no model call here
    return {"session_id": s.session_id, "token": token}


@router.post("/v1/access")
def access(body: AccessIn, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    """The agreement's last step: is this invite code good? Counts nothing and makes no session."""
    engine.check_code(body.code)
    return {"ok": True}


@router.post("/v1/sessions/{session_id}/consent")
def consent(session_id: str, body: ConsentIn, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    session, token, opener = engine.accept_consent(session_id, body)
    return {
        "session_id": session.session_id,
        "token": token,
        "status": session.status.value,
        "max_turns": session.max_turns,
        "opener": None if opener is None else {"turn_id": opener.turn_id, "entity_text": opener.text},
    }


@router.get("/v1/sessions/{session_id}")
def get_session(
    session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    turns = engine.store.list_turns(session.session_id)
    guards = engine.reply_guards(session.session_id)
    return {
        "session_id": session.session_id,
        "status": session.status.value,
        "turn_count": session.turn_count,
        "max_turns": session.max_turns,
        "turns": [
            {"turn_id": t.turn_id, "ordinal": t.ordinal, "speaker": t.speaker.value, "text": t.text,
             "guard": guards.get(t.turn_id, 0.0)}
            for t in turns
            if t.speaker in (Speaker.PARTICIPANT, Speaker.ENTITY)
        ],
        "spotted_turn_ids": engine.spotted_turn_ids(session.session_id),
    }


@router.post("/v1/sessions/{session_id}/spots")
def spot(
    body: SpotIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    ev = engine.add_spot(session.session_id, body)  # recorded only; no model call
    return {"event_id": ev.event_id, "status": "flagged"}


@router.post("/v1/sessions/{session_id}/messages")
def message(
    body: MessageIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
):
    if engine.s.async_turns:  # the turn runs in the background; the browser polls /turns/{id}
        return JSONResponse(status_code=202, content=engine.submit_message(session.session_id, body.text, body.client_turn_id))
    engine.require_budget(session, hard=True)
    return engine.process_message(session.session_id, body.text)


@router.get("/v1/sessions/{session_id}/turns/{turn_id}")
def turn_status(
    turn_id: str, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.get_turn(session.session_id, turn_id)


@router.post("/v1/sessions/{session_id}/exit")
def exit_session(
    session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    s, reveal = engine.exit_with_reveal(session.session_id)  # one request, one read of the record; never calls a model
    return {"status": s.status.value, "debrief": reveal}


@router.get("/v1/eula")
def eula(engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    """Static text, no participant data: the agreement shown once per browser and kept readable in the repo."""
    return {"version": CONSENT_VERSION, "text": engine.eula_text(), "invite_required": engine.s.require_invite,
            "quota": engine.s.invite_quota}


@router.get("/v1/quiz")
def quiz_content(engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    """Study material (public, static, no participant data), plus today's quiz batch: a global, generated set of
    practice rounds, shared by everyone and refreshed once per UTC day, replacing the older fixed card deck (owner,
    2026-12-01: "we generate like 40 questions at once in one model call"). If no batch exists yet and this request
    could not start one (the daily spend cap, a provider failure, or another request already generating it), the
    static cards are served instead for this one request -- this route is public and unauthenticated, so it must
    never block on, or be forced to retry, a model call."""
    data = quiz.load(engine.s.knowledge_dir)
    batch = engine.quiz_batch()
    if batch:
        data = {**data, "cards": [{"id": f"batch-{i}", "tactic": r["tactic"], "text": r["text"], "fair": r["fair"],
                                    "why": r["why"]} for i, r in enumerate(batch)]}
    return data


@router.post("/v1/sessions/{session_id}/quiz/round")
def quiz_round(session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    return engine.quiz_round(session.session_id)


@router.post("/v1/sessions/{session_id}/quiz/answer")
def quiz_answer(
    body: QuizAnswerIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.quiz_answer(session.session_id, body.round_id, body.guess)


@router.post("/v1/sessions/{session_id}/quiz/cards")
def quiz_cards(
    body: QuizCardsIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.quiz_cards(session.session_id, body.results)


@router.post("/v1/sessions/{session_id}/analyse")
def analyse(body: AnalyseIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)):
    """Starts an analysis in the background (202); the page asks for it at /analyse/{job_id}."""
    return JSONResponse(status_code=202, content=engine.submit_analysis(session.session_id, body.text))


@router.get("/v1/sessions/{session_id}/analyse/{job_id}")
def analysis_status(job_id: str, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    return engine.get_analysis(session.session_id, job_id)


@router.post("/v1/sessions/{session_id}/analyse/{job_id}/ask")
def analysis_ask(job_id: str, body: AnalyseAskIn, session: Session = Depends(auth_session),
                 engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    return engine.analysis_ask(session.session_id, job_id, body.question, body.text, [f.model_dump() for f in body.findings],
                               [t.model_dump() for t in body.history])


@router.post("/v1/sessions/{session_id}/tutor")
def tutor(body: TutorIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    return engine.tutor(session.session_id, body.text, [t.model_dump() for t in body.history])


@router.post("/v1/sessions/{session_id}/lesson")
def lesson(session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    """Study's For You: a short lesson RIEN writes. Takes nothing from the client and never touches the chat."""
    return engine.lesson(session.session_id)


@router.post("/v1/sessions/{session_id}/nudge")
def nudge(
    session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    """The client calls this when the participant has gone quiet. Always 200; `nudge` is null when nothing is sent."""
    return {"nudge": engine.nudge(session.session_id)}


@router.get("/v1/sessions/{session_id}/reveal")
def reveal(
    session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.reveal(session.session_id)


@router.post("/v1/sessions/{session_id}/ratings")
def rate(
    body: RatingIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    ev = engine.add_rating(session.session_id, body)
    return {"event_id": ev.event_id, "status": "recorded"}


@router.get("/v1/sessions/{session_id}/report")
def report(
    request: Request, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    engine.generate_report(session.session_id)  # validates first; raises if validation fails
    ttl = engine.s.report_url_ttl_seconds
    presign = getattr(engine.store, "report_url", None)
    if presign:
        return {"url": presign(session.session_id, ttl), "expires_in": ttl}
    exp = int(clock.now().timestamp()) + ttl
    sig = sign_report(engine.s.invite_pepper, session.session_id, exp)
    base = str(request.base_url).rstrip("/")
    return {"url": f"{base}/v1/reports/{session.session_id}?exp={exp}&sig={sig}", "expires_in": ttl}


@router.get("/v1/reports/{session_id}", response_class=HTMLResponse)
def report_file(
    session_id: str,
    exp: int = Query(...),
    sig: str = Query(...),
    engine: Engine = Depends(get_engine),
) -> HTMLResponse:
    expected = sign_report(engine.s.invite_pepper, session_id, exp)
    if not hmac.compare_digest(expected, sig) or exp < int(clock.now().timestamp()):
        raise EngineError(403, "invalid_link", "this report link is invalid or has expired")
    html_doc = engine.store.get_report(session_id)
    if html_doc is None:
        raise EngineError(404, "no_report", "no report available")
    return HTMLResponse(
        html_doc,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/v1/sessions/{session_id}")
def delete(
    session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, str]:
    engine.delete_session(session.session_id)
    return {"status": "DELETED"}
