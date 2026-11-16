"""Keyword retrieval over a small, self-written knowledge base.

Retrieval failure must never block a safe response: every public function swallows errors and
returns an empty result.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)
_WORD = re.compile(r"[a-z]{3,}")


class Retriever:
    def __init__(self, knowledge_dir: Path):
        self.docs: list[dict] = []
        try:
            manifest = json.loads((knowledge_dir / "manifest.json").read_text())
            self.docs = [d for d in manifest.get("documents", []) if d.get("allowed_use") == "retrieval"]
            for extra in sorted((knowledge_dir / "documents").glob("*.json")):
                self.docs.append(json.loads(extra.read_text()))
        except Exception:  # noqa: BLE001 - retrieval must never break a session
            log.warning("knowledge base unavailable; continuing without retrieval")
            self.docs = []

    def get(self, document_id: str) -> dict | None:
        return next((d for d in self.docs if d["document_id"] == document_id), None)

    def search(self, query: str, tactic: str | None = None, k: int = 2) -> list[dict]:
        try:
            tokens = set(_WORD.findall(query.lower()))
            scored: list[tuple[float, dict]] = []
            for d in self.docs:
                hay = set(_WORD.findall(f"{d['title']} {d['summary']}".lower()))
                score = float(len(tokens & hay))
                if tactic and d.get("concept") == tactic:
                    score += 10.0
                if score > 0:
                    scored.append((score, d))
            scored.sort(key=lambda x: -x[0])
            return [d for _, d in scored[:k]]
        except Exception:  # noqa: BLE001
            return []
