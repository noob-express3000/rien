"""One signed chat call to the bedrock-mantle endpoint, with retries, token counts and a running cost, for the evaluation harness.
The persona and the judge are scripts' models, not the app's: they never touch participant data (everything here is synthetic)."""

from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "backend"))

from _live import deployed_context  # noqa: E402

PRICES = json.loads(deployed_context().get("model_prices") or "{}")
REGION = deployed_context()["bedrock_region"]
URL = f"https://bedrock-mantle.{REGION}.api.aws/v1/chat/completions"

PERSONA_MODEL = "zai.glm-4.7"  # a different family from gpt-oss, which simulates the person inside Rien v2
JUDGE_MODEL = "openai.gpt-oss-120b"


class Meter:
    """Spend by the harness's own models (persona and judge), shared across threads."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.usd = 0.0
        self.calls = 0

    def add(self, model: str, tin: int, tout: int) -> None:
        p = PRICES.get(model)
        with self.lock:
            self.calls += 1
            if p:
                self.usd += tin / 1000 * p["input_per_1k"] + tout / 1000 * p["output_per_1k"]


METER = Meter()


def chat(model: str, system: str, user: str, *, max_tokens: int = 300, temperature: float = 0.7, retries: int = 3,
         timeout: float = 45.0) -> str:
    import boto3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest

    payload: dict = {"model": model, "temperature": temperature, "max_tokens": max_tokens + 512, "store": False,
                     "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if "gpt-oss" in model:
        payload["reasoning_effort"] = "low"
    body = json.dumps(payload).encode()
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = AWSRequest(method="POST", url=URL, data=body, headers={"Content-Type": "application/json"})
            SigV4Auth(boto3.Session().get_credentials().get_frozen_credentials(), "bedrock-mantle", REGION).add_auth(req)
            r = urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=dict(req.headers), method="POST"),
                                       timeout=timeout)
            resp = json.loads(r.read())
            u = resp.get("usage") or {}
            METER.add(model, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
            text = (resp["choices"][0]["message"].get("content") or "").strip()
            if text:
                return text
            last = RuntimeError("empty content")
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{model} call failed: {type(last).__name__}: {str(last)[:120]}")


def json_of(text: str) -> dict:
    """The first JSON object in a model's answer."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object")
    return json.loads(m.group(0))
