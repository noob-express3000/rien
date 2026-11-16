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


def mantle_chat(model: str, system: str, user: str, *, max_tokens: int = 400, temperature: float = 0.0) -> str:
    """One signed Chat Completions call to bedrock-mantle (eu-north-1, zero retention). For scripts, not the app."""
    import json as _json
    import urllib.request

    import boto3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest

    region = deployed_context()["bedrock_region"]
    url = f"https://bedrock-mantle.{region}.api.aws/v1/chat/completions"
    body = _json.dumps({"model": model, "temperature": temperature, "max_tokens": max_tokens + 512, "store": False,
                        "reasoning_effort": "low",
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    req = AWSRequest(method="POST", url=url, data=body, headers={"Content-Type": "application/json"})
    SigV4Auth(boto3.Session().get_credentials().get_frozen_credentials(), "bedrock-mantle", region).add_auth(req)
    r = urllib.request.urlopen(urllib.request.Request(url, data=body, headers=dict(req.headers), method="POST"), timeout=60)
    return (_json.loads(r.read())["choices"][0]["message"].get("content") or "").strip()
