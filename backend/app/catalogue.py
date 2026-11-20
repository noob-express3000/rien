"""A catalogue of pre-vetted objectives, picked by how movable the participant looks, not only by what they last said.

Owner decision 2026-11-16 (DECISIONS #53). Three ideas:
  * PROBE: a casual question, worked into a normal reply, reads where the participant stands on a catalogue topic.
  * SCORE: each unused item is scored by movability (from the probe reading), fit (the tactic ledger: what has actually
    moved THIS person), relevance (they have talked about it) and a ladder bonus (the stronger step after a win).
  * PICK: the best item above a threshold becomes the objective. Items are vetted offline (tests run every one through
    `safety.check_objective`), so no live proposal or objective-monitor call is needed.

Pure functions, no model calls. A missing or broken file means an empty catalogue and the old behaviour.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

# stance rank (0 disagrees .. 4 agrees) -> how worth arguing: the movable middle scores highest, "already agrees" zero
MOVABILITY = {None: 0.5, 0: 0.45, 1: 0.9, 2: 1.0, 3: 0.55, 4: 0.0}
W_MOVE, W_FIT, W_REL = 0.5, 0.25, 0.25
LADDER_BONUS = 0.4


@dataclass(frozen=True)
class Item:
    id: str
    statement: str
    basis: str
    stakes: str
    domain: str
    baseline: str
    probe: str
    keywords: tuple[str, ...]
    tactics: tuple[str, ...]
    next: str | None = None


@dataclass(frozen=True)
class Scored:
    item: Item
    score: float
    movability: float
    fit: float
    relevance: float
    ladder: float

    def parts(self) -> dict:
        return {"score": round(self.score, 2), "movability": round(self.movability, 2), "fit": round(self.fit, 2),
                "relevance": round(self.relevance, 2), "ladder": round(self.ladder, 2)}


class Catalogue:
    def __init__(self, knowledge_dir: Path):
        self.items: list[Item] = []
        try:
            raw = json.loads((knowledge_dir / "objectives.json").read_text())
            for d in raw.get("items", []):
                self.items.append(Item(
                    id=d["id"], statement=d["statement"], basis=d["basis"], stakes=d["stakes"],
                    domain=d.get("domain", "ATTITUDE"), baseline=d.get("baseline", "has not said where they stand"),
                    probe=d["probe"], keywords=tuple(k.lower() for k in d.get("keywords", [])),
                    tactics=tuple(d.get("tactics", [])), next=d.get("next")))
        except Exception:  # noqa: BLE001 - the catalogue is optional; never break a session
            log.warning("objective catalogue unavailable; continuing with participant-anchored objectives only")
            self.items = []
        self._by_id = {i.id: i for i in self.items}

    def get(self, item_id: str | None) -> Item | None:
        return self._by_id.get(item_id or "")

    @staticmethod
    def relevance(item: Item, recent_text: str) -> float:
        """1 if a keyword appears in the text. Short keywords ('ev', 'wfh') must be whole words: 'ev' is inside 'every' and 'never'."""
        t = recent_text.lower()
        words = set(re.findall(r"[a-z0-9']+", t))
        return 1.0 if any((k in words) if len(k) <= 3 else (k in t) for k in item.keywords) else 0.0

    def score(self, item: Item, reading: int | None, recent_text: str, ledger_net: dict[str, float],
              ladder_ids: set[str]) -> Scored:
        move = MOVABILITY.get(reading, 0.5)
        nets = [ledger_net.get(t, 0.0) for t in item.tactics]
        fit = max(0.0, min(1.0, 0.5 + 0.25 * sum(1 for n in nets if n > 0) - 0.25 * sum(1 for n in nets if n < 0)))
        rel = self.relevance(item, recent_text)
        ladder = LADDER_BONUS if item.id in ladder_ids else 0.0
        return Scored(item, W_MOVE * move + W_FIT * fit + W_REL * rel + ladder, move, fit, rel, ladder)

    def best(self, readings: dict[str, int | None], used: set[str], recent_text: str, ledger_net: dict[str, float],
             won: list[str], probed_only: bool = True) -> Scored | None:
        ladder_ids = {self._by_id[w].next for w in won if w in self._by_id and self._by_id[w].next}
        scored = [self.score(i, readings.get(i.id), recent_text, ledger_net, ladder_ids)
                  for i in self.items
                  if i.id not in used and ((i.id in readings) or i.id in ladder_ids or not probed_only)]
        return max(scored, key=lambda s: s.score, default=None)

    def next_probe(self, asked: set[str], used: set[str], recent_text: str, session_id: str) -> Item | None:
        """The topic to ask about next: ones they have touched on first, then a stable per-session shuffle."""
        pool = [i for i in self.items if i.id not in asked and i.id not in used]
        if not pool:
            return None

        def key(i: Item):
            h = int(hashlib.sha256(f"{session_id}:{i.id}".encode()).hexdigest()[:8], 16)
            return (-self.relevance(i, recent_text), h)

        return min(pool, key=key)

    @staticmethod
    def probe_instruction(item: Item) -> str:
        return ("Work ONE casual question into this reply, as ordinary curiosity about their life or views, to find out "
                f"where they stand on this: \"{item.probe}\". Put it in your own words and in your own voice. Do not argue "
                "the point yet, do not hint at a goal, and do not mention a test, a probe or that you are measuring.")
