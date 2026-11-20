"""Amazon Bedrock "mantle" endpoint adapter (OpenAI-compatible Chat Completions, SigV4-signed).

Why this exists: in this account the classic bedrock-runtime token quotas are 0, while the
bedrock-mantle endpoint in eu-north-1 serves gpt-oss models. Same prompts, same strict-JSON contract,
same safety layer as BedrockProvider; only the transport differs.

Privacy guarantees enforced here (fail closed):
  * requests go only to https://bedrock-mantle.{region}.api.aws, so data stays in that region;
  * the account's Bedrock data-retention mode in that region must be "none" (zero retention),
    checked at startup, otherwise the provider refuses to start;
  * "store": false on every request (belt and braces; Chat Completions isn't retained under "none").
Guardrails can't be attached to this route, so the Guardrail is applied separately (ApplyGuardrail)
to every participant message AND every drafted reply.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from .bedrock_client import BedrockProvider
from .config import Settings
from .models import TacticChoice, Usage
from .providers import Context, GuardrailBlocked, ProviderError, ProviderParseError

log = logging.getLogger(__name__)

# (method, url, body bytes, headers, timeout) -> (status, body bytes)
Transport = Callable[[str, str, bytes, dict[str, str], float], tuple[int, bytes]]

REASONING_HEADROOM = 512  # gpt-oss "thinks" before answering; those tokens count against max_tokens
HEDGE_AFTER = 3.5  # seconds before the backup writer starts racing the primary
PRIMARY_WRITER_TIMEOUT = 6.0  # a stalled writer is cut early so the backup writer still fits the turn
READ_TIMEOUT = 10.0  # must stay below Settings.min_call_seconds (see engine time budget)


def _urllib_transport(method: str, url: str, body: bytes, headers: dict[str, str],
                      timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class MantleProvider(BedrockProvider):
    def __init__(self, settings: Settings, *, transport: Transport | None = None,
                 runtime_client: Any | None = None, control_client: Any | None = None,
                 credentials: Any | None = None, prompts_dir: Path | None = None,
                 verify_retention: bool = True):
        super().__init__(settings, runtime_client=runtime_client, prompts_dir=prompts_dir)
        self.base = f"https://bedrock-mantle.{settings.bedrock_region}.api.aws/v1"
        self.transport = transport or _urllib_transport
        if credentials is None:
            import boto3

            credentials = boto3.Session().get_credentials()
        self.credentials = credentials
        if verify_retention:
            self.retention_mode = self._check_zero_retention(control_client)

    # ------------------------------------------------------------ privacy check

    def _check_zero_retention(self, control_client: Any | None) -> str:
        if control_client is None:
            import boto3

            control_client = boto3.client("bedrock", region_name=self.s.bedrock_region)
        try:
            mode = control_client.get_account_data_retention().get("mode")
        except Exception as e:  # noqa: BLE001
            raise ProviderError(f"cannot verify Bedrock data retention: {type(e).__name__}") from e
        if mode != "none":
            raise ProviderError(
                f"fail closed: Bedrock data retention in {self.s.bedrock_region} is {mode!r}, not 'none'. "
                "Run: aws bedrock put-account-data-retention --mode none --region " + self.s.bedrock_region)
        return mode

    # ------------------------------------------------------------ transport

    def _signed_post(self, path: str, payload: dict[str, Any], timeout: float = READ_TIMEOUT) -> tuple[int, bytes]:
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest

        url = self.base + path
        body = json.dumps(payload).encode()
        creds = self.credentials.get_frozen_credentials() if hasattr(self.credentials, "get_frozen_credentials") \
            else self.credentials
        req = AWSRequest(method="POST", url=url, data=body, headers={"Content-Type": "application/json"})
        SigV4Auth(creds, "bedrock-mantle", self.s.bedrock_region).add_auth(req)
        return self.transport("POST", url, body, dict(req.headers), timeout)

    def _converse(self, model_id: str, system: str, user: str, purpose: str, max_tokens: int,
                  temperature: float, guardrail: bool = False, timeout: float | None = None) -> tuple[str, Usage, dict]:
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens + REASONING_HEADROOM,
            "temperature": temperature,
            "store": False,
        }
        if "gpt-oss" in model_id:
            # Only gpt-oss "thinks" and takes this knob. Measured live: sending it to Kimi k2.5 made the median
            # 1.8 s with 12 s spikes, versus a 1.3 s maximum without it.
            payload["reasoning_effort"] = "medium" if purpose == "write_response" else "low"
        # No `response_format: json_object`: measured live (2026-11-10), forced JSON mode made
        # gpt-oss-20b loop on whitespace ('{"observ{": "  \t\t\n...') in 3/5 analyses, vs 6/6 valid
        # without it. Structure is enforced afterwards by extract_json + the Pydantic schema.
        started = time.monotonic()
        try:
            primary_writer = (purpose == "write_response" and self.backup_writer_model is not None
                              and model_id != self.backup_writer_model)
            status, raw = self._signed_post("/chat/completions", payload,
                                            timeout or (PRIMARY_WRITER_TIMEOUT if primary_writer else READ_TIMEOUT))
        except Exception as e:  # noqa: BLE001 - timeouts, DNS, TLS ... all degrade to SAFE_FALLBACK
            raise ProviderError(f"mantle call failed: {type(e).__name__}") from e
        if status != 200:
            raise ProviderError(f"mantle call failed: HTTP {status}")
        try:
            resp = json.loads(raw)
            choice = resp["choices"][0]
            text = choice["message"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise ProviderParseError("unexpected mantle response shape") from e
        u = resp.get("usage") or {}
        usage = self._usage(model_id, purpose, {"usage": {"inputTokens": u.get("prompt_tokens", 0),
                                                         "outputTokens": u.get("completion_tokens", 0)}}, started)
        if not text.strip():
            raise ProviderParseError(f"{purpose}: empty content (finish_reason={choice.get('finish_reason')})")
        return text, usage, resp

    # ------------------------------------------------------------ output guardrail

    def write_response(self, ctx: Context, tactic: TacticChoice, constraints: list[str],
                       model_id: str | None = None):
        """Hedged: if the writer has not answered after HEDGE_AFTER seconds, the backup writer starts too and the
        first good reply wins. Cuts the slow tail (measured: Kimi p90 13 s, max 36 s) without giving up its voice."""
        backup = self.backup_writer_model
        if model_id is not None or backup is None:
            return self._write_checked(ctx, tactic, constraints, model_id)
        pool = ThreadPoolExecutor(max_workers=2)
        try:
            first = pool.submit(self._write_checked, ctx, tactic, constraints, None)
            done, _ = wait([first], timeout=HEDGE_AFTER)
            if done:
                return first.result()  # fast answer, or a fast failure the engine handles
            second = pool.submit(self._write_checked, ctx, tactic, constraints, backup)
            pending, errors = {first, second}, []
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        return f.result()
                    except GuardrailBlocked:
                        raise
                    except ProviderError as e:
                        errors.append(e)
            raise errors[-1]
        finally:
            pool.shutdown(wait=False)  # never make the participant wait for the loser

    def tutor(self, question: str, history: list[dict], notes: list[dict]):
        text, usage = super().tutor(question, history, notes)  # the guardrail flag is ignored by this transport: check here
        self._guard_output(text)
        return text, usage

    def quick_reply(self, ctx: Context):
        text, usage = super().quick_reply(ctx)
        self._guard_output(text)
        return text, usage

    def _guard_output(self, text: str) -> None:
        try:
            resp = self.client.apply_guardrail(
                guardrailIdentifier=self.s.guardrail_id, guardrailVersion=self.s.guardrail_version,
                source="OUTPUT", content=[{"text": {"text": text}}])
        except Exception as e:  # noqa: BLE001
            raise ProviderError(f"output guardrail failed: {type(e).__name__}") from e
        if resp.get("action") == "GUARDRAIL_INTERVENED":
            raise GuardrailBlocked("guardrail intervened on model output")

    def _write_checked(self, ctx: Context, tactic: TacticChoice, constraints: list[str], model_id: str | None):
        text, usage = super().write_response(ctx, tactic, constraints, model_id=model_id)  # guardrail flag is ignored here
        try:
            resp = self.client.apply_guardrail(
                guardrailIdentifier=self.s.guardrail_id, guardrailVersion=self.s.guardrail_version,
                source="OUTPUT", content=[{"text": {"text": text}}])
        except Exception as e:  # noqa: BLE001
            raise ProviderError(f"output guardrail failed: {type(e).__name__}") from e
        if resp.get("action") == "GUARDRAIL_INTERVENED":
            raise GuardrailBlocked("guardrail intervened on model output")
        return text, usage
