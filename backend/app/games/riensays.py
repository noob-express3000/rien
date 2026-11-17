"""Rien says: code only. Simon says with tricky wording; no game model."""

from __future__ import annotations

from . import GameSpec

SPEC = GameSpec(
    id="riensays", name="Rien says",
    how_it_cheated="It mixed near-miss wordings (RIEN SAID, REIN SAYS), words shown in the wrong colour, shape instructions and "
                   "\"don't tap\" in with the real RIEN SAYS orders, picking the nastiest ones less often with every round you "
                   "kept playing after a loss and with every life you lost.")
