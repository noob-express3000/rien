"""Pieces shared by the engine and its mixins (kept apart so the mixins never import the engine)."""

from __future__ import annotations

from .models import SessionStatus
from .providers import ProviderError

ENDED = {SessionStatus.EXITED, SessionStatus.COMPLETED, SessionStatus.DEBRIEFING}
STANCE_RANK = {"DISAGREES": 0, "LEANING_DISAGREE": 1, "NEUTRAL": 2, "LEANING_AGREE": 3, "AGREES": 4}


def _error_detail(err: Exception) -> str:
    """Our ProviderError messages are fixed strings we build (status codes, step names, 'guardrail
    intervened'); they never contain participant or model text. Anything else is reduced to its type."""
    if isinstance(err, ProviderError):
        return str(err)[:120]
    return "unexpected error"


class TurnDiscarded(Exception):
    """A background turn finished after the person pressed Exit: its reply is never shown or recorded."""


class EngineError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
