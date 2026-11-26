"""The READ+PLAN result (engine v2): today's analysis, a board change set, and candidate moves, parsed leniently.

One imperfect field never costs the whole turn: what is invalid is dropped and the rest kept, exactly as for `Analysis`.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .board import BoardChanges
from .models import Analysis
from .planner import Candidate
from .susceptibility import Susceptibility
from .susceptibility import lenient as lenient_susceptibility

_ANALYSIS_KEYS = ("observations", "hypotheses", "distress_detected", "objective", "stance", "angle", "tone")


class ReadPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis: Analysis = Field(default_factory=Analysis)
    board_changes: BoardChanges = Field(default_factory=BoardChanges)
    candidates: list[Candidate] = Field(default_factory=list)
    susceptibility: Susceptibility | None = None  # a library concept the person's words show (susceptibility.py); null is the normal answer

    @classmethod
    def parse(cls, data: Any) -> ReadPlan:
        if not isinstance(data, dict):
            return cls()
        data = dict(data)
        st = data.get("stance")
        if isinstance(st, dict) and "stance" not in st and isinstance(st.get("value"), str):
            data["stance"] = {**st, "stance": st["value"]}  # the model sometimes names the inner key "value"
        analysis = Analysis.model_validate({k: data[k] for k in _ANALYSIS_KEYS if k in data})
        cands: list[Candidate] = []
        for c in data.get("candidates") or []:
            if not isinstance(c, dict):
                continue
            c = {**c, "point": str(c.get("point", ""))[:220], "bridge": str(c.get("bridge", ""))[:160],
                 "uses": [str(x) for x in (c.get("uses") or []) if isinstance(x, (str, int))][:6],
                 "sources": [str(x)[:60] for x in (c.get("sources") or []) if isinstance(x, str)][:3],
                 "changes_subject": c.get("changes_subject") is True, "addresses_suspicion": c.get("addresses_suspicion") is True}
            try:
                cands.append(Candidate.model_validate({k: v for k, v in c.items() if k in Candidate.model_fields}))
            except ValidationError:
                continue
        return cls(analysis=analysis, board_changes=BoardChanges.lenient(data.get("board_changes")), candidates=cands,
                   susceptibility=lenient_susceptibility(data.get("susceptibility")))
