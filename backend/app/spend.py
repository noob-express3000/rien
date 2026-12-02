"""A site-wide daily spending cap (owner, 2026-11-21: "For there to be a demo... I need to have an account").

Every priced model call adds its estimated cost (Usage.estimated_cost_usd, from Settings.model_prices) to one counter per UTC day.
- At the cap, nothing NEW starts: a new chat, a tutor answer, a quiz round, an analysis, an idle nudge. Chats already running
  may finish, because blocking a message could turn a "stop" or a distress message into an error instead of its reply.
- At twice the cap (the hard ceiling), messages stop too. Exit and the reveal never call a model, so they always work.
- The master invite code is never stopped (its spend still counts), so the owner can always demo.
The counter is in micro-dollars (integers), so DynamoDB never sees a float. Billing alerts arrive hours late; this does not.
"""

from __future__ import annotations

import logging

from . import clock

log = logging.getLogger("rien.spend")

HARD = 2.0  # the hard ceiling, as a multiple of the cap
RESTING = ("Rien has used up today's budget and is resting. It picks back up at midnight UTC. "
           "A chat you already started can still be ended, and its reveal still works.")


def today() -> str:
    return clock.now().date().isoformat()


def micros(usd: float) -> int:
    return max(0, round(usd * 1_000_000))
