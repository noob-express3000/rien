"""HTTP API (FastAPI). Thin: all rules live in the engine (engine*.py) and safety/."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import HTMLResponse

from . import clock, quiz
from .config import CONSENT_VERSION
from .engine import Engine, EngineError
from .models import (
    ConsentIn,
    GameMoveIn,
    GameResultIn,
    MessageIn,
    QuizAnswerIn,
    QuizCardsIn,
    RatingIn,
    Session,
    Speaker,
    SpotIn,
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


@router.get("/v1/games")
def list_games() -> dict[str, Any]:
    """Every game and how it cheats (no auth): the campaign's director's cut. The games never say this while you play."""
    from . import games

    return {"games": [{"id": s.id, "name": s.name, "how_it_cheated": s.how_it_cheated, "uses_model": s.clean is not None}
                      for s in games.SPECS.values()]}


@router.post("/v1/arcade")
def create_arcade(engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    s, token = engine.create_arcade()  # games only; no agreement needed, no model call here
    return {"session_id": s.session_id, "token": token}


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
) -> dict[str, Any]:
    return engine.process_message(session.session_id, body.text)


@router.post("/v1/sessions/{session_id}/exit")
def exit_session(
    session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    s = engine.exit(session.session_id)  # one request; never calls a model
    return {"status": s.status.value, "debrief": engine.reveal(s.session_id)}


@router.get("/v1/eula")
def eula(engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    """Static text, no participant data: the agreement shown once per browser and kept readable in the repo."""
    return {"version": CONSENT_VERSION, "text": engine.eula_text()}


@router.get("/v1/quiz")
def quiz_content(engine: Engine = Depends(get_engine)) -> dict[str, Any]:
    """Fixed cards and study material. Public, static, no participant data."""
    return quiz.load(engine.s.knowledge_dir)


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


@router.get("/v1/sessions/{session_id}/games/{game}/params")
def game_params(
    game: str, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.game_params(session.session_id, game)


@router.post("/v1/sessions/{session_id}/games/{game}/move")
def game_move(
    game: str, body: GameMoveIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.game_move(session.session_id, game, body)


@router.post("/v1/sessions/{session_id}/games")
def game_result(
    body: GameResultIn, session: Session = Depends(auth_session), engine: Engine = Depends(get_engine)
) -> dict[str, Any]:
    return engine.game_result(session.session_id, body)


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
