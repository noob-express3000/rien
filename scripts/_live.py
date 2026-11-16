"""Shared by the live scripts: settings that match what is actually deployed (infra/cdk.json), so no script keeps its
own copy of model ids or the guardrail version."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402


def deployed_context() -> dict:
    return json.loads((ROOT / "infra" / "cdk.json").read_text())["context"]


def live_settings(provider: str = "mantle", **overrides) -> Settings:
    c = deployed_context()
    base = dict(
        provider=provider, invite_pepper="x", bedrock_region=c["bedrock_region"],
        entity_model_id=c["entity_model_id"], small_model_id=c["small_model_id"],
        analysis_model_id=c.get("analysis_model_id", ""), writer_model_id=c.get("writer_model_id", ""),
        backup_writer_model_id=c.get("backup_writer_model_id", ""),
        guardrail_id=c["guardrail_id"], guardrail_version=str(c["guardrail_version"]),
        model_prices=json.loads(c.get("model_prices") or "{}"),
        prompts_dir=ROOT / "prompts", knowledge_dir=ROOT / "knowledge",
    )
    base.update(overrides)
    return Settings(**base)
