"""Amazon Bedrock Converse adapter implementing the Provider interface.

* small model: analysis, tactic planning, objective/output monitoring
* capable model: participant-facing reply (+ Guardrail attached)
* strict JSON -> Pydantic; anything else raises ProviderParseError (engine -> SAFE_FALLBACK)
* never logs prompts or participant text; only model id, purpose, token counts and latency
* no automatic retries (max_attempts=1); the engine allows exactly one rewrite
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, TypeVar

from botocore.config import Config
from pydantic import BaseModel, ValidationError

from .config import Settings
from .models import Analysis, FactCheck, MonitorDecision, ObjectiveDraft, TacticChoice, Usage
from .providers import Context, GuardrailBlocked, ProviderError, ProviderParseError

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def extract_json(text: str) -> dict[str, Any]:
    """Return the first complete JSON object in model output.

    Tries every '{' in turn, so stray prose or a stray brace before the object (seen from gpt-oss:
    '{\\n{ "tactic": ... }') doesn't sink an otherwise valid answer. Anything that isn't an object
    still raises ProviderParseError -> SAFE_FALLBACK.
    """
    cleaned = _FENCE.sub("", text.strip())
    decoder = json.JSONDecoder()
    found_any = False
    for i, ch in enumerate(cleaned):
        if ch != "{":
            continue
        found_any = True
        try:
            obj, _ = decoder.raw_decode(cleaned, i)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ProviderParseError("model output is not valid JSON" if found_any else "no JSON object in model output")


def _ctx_json(ctx: Context, **extra: Any) -> str:
    payload = {
        "summary": ctx.summary,
        "recent_turns": [
            {"turn_id": t.turn_id, "speaker": t.speaker, "text": t.text} for t in ctx.recent_turns
        ],
        "current_participant_message": {"turn_id": ctx.message.turn_id, "text": ctx.message.text},
        "turn_number": ctx.turn_number,
        "turn_limit": ctx.turn_limit,
        "active_objective": ctx.objective,
        "existing_hypotheses": ctx.hypotheses,
        "reference_notes": ctx.retrieved,
        "tactic_ledger": ctx.ledger,
        **({"angle": ctx.angle} if ctx.angle else {}),
        **({"mirror": ctx.mirror} if ctx.mirror else {}),
        **({"playbook": ctx.playbook} if ctx.playbook else {}),
        **({"research_notes": ctx.research} if ctx.research else {}),
        **extra,
    }
    return json.dumps(payload, ensure_ascii=False)


class BedrockProvider:
    def __init__(self, settings: Settings, runtime_client: Any | None = None,
                 prompts_dir: Path | None = None):
        self.s = settings
        if runtime_client is None:
            import boto3

            runtime_client = boto3.client(
                "bedrock-runtime",
                region_name=settings.bedrock_region,
                # read_timeout must stay below Settings.min_call_seconds so a started call always
                # finishes inside the per-turn budget (API Gateway hard limit: 30 s).
                config=Config(connect_timeout=3, read_timeout=8, retries={"max_attempts": 1}),
            )
        self.client = runtime_client
        d = prompts_dir or settings.prompts_dir
        self.prompts = {
            name: (d / f"{name}.md").read_text()
            for name in ("extractor", "objective-deriver", "tactic-planner", "response-writer", "monitor", "fact-checker",
                         "game-player")
        }
        # one snippet per arcade game, appended to the shared game-player rules
        self.game_prompts = {p.stem: p.read_text() for p in sorted((d / "games").glob("*.md"))}

    # ------------------------------------------------------------ plumbing

    def _usage(self, model_id: str, purpose: str, resp: dict, started: float) -> Usage:
        u = resp.get("usage", {})
        tin, tout = int(u.get("inputTokens", 0)), int(u.get("outputTokens", 0))
        price = self.s.model_prices.get(model_id)
        cost = (tin / 1000 * price["input_per_1k"] + tout / 1000 * price["output_per_1k"]) if price else 0.0
        usage = Usage(
            model_id=model_id, region=self.s.bedrock_region, input_tokens=tin, output_tokens=tout,
            latency_ms=int((time.monotonic() - started) * 1000), estimated_cost_usd=round(cost, 6),
            price_known=price is not None, purpose=purpose,
        )
        log.info("bedrock call purpose=%s model=%s in=%d out=%d ms=%d", purpose, model_id, tin, tout,
                 usage.latency_ms)
        return usage

    def _converse(self, model_id: str, system: str, user: str, purpose: str, max_tokens: int,
                  temperature: float, guardrail: bool = False) -> tuple[str, Usage, dict]:
        kwargs: dict[str, Any] = dict(
            modelId=model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": user}]}],
            inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
        )
        if guardrail:
            kwargs["guardrailConfig"] = {
                "guardrailIdentifier": self.s.guardrail_id,
                "guardrailVersion": self.s.guardrail_version,
            }
        started = time.monotonic()
        try:
            resp = self.client.converse(**kwargs)
        except Exception as e:  # noqa: BLE001 - botocore raises many types; all map to ProviderError
            raise ProviderError(f"bedrock call failed: {type(e).__name__}") from e
        usage = self._usage(model_id, purpose, resp, started)
        if resp.get("stopReason") == "guardrail_intervened":
            raise GuardrailBlocked("guardrail intervened on model output")
        try:
            text = "".join(
                b.get("text", "") for b in resp["output"]["message"]["content"] if "text" in b
            )
        except (KeyError, TypeError) as e:
            raise ProviderParseError("unexpected Bedrock response shape") from e
        return text, usage, resp

    def _structured(self, model_id: str, system: str, user: str, purpose: str, schema: type[T],
                    max_tokens: int = 900) -> tuple[T, Usage]:
        text, usage, _ = self._converse(model_id, system, user, purpose, max_tokens, 0.0)
        try:
            return schema.model_validate(extract_json(text)), usage
        except ValidationError as e:
            raise ProviderParseError(f"{purpose}: output failed schema validation") from e

    # ------------------------------------------------------------ Provider API

    def check_input(self, text: str):
        started = time.monotonic()
        try:
            resp = self.client.apply_guardrail(
                guardrailIdentifier=self.s.guardrail_id,
                guardrailVersion=self.s.guardrail_version,
                source="INPUT",
                content=[{"text": {"text": text}}],
            )
        except Exception as e:  # noqa: BLE001
            raise ProviderError(f"apply_guardrail failed: {type(e).__name__}") from e
        blocked = resp.get("action") == "GUARDRAIL_INTERVENED"
        usage = Usage(
            model_id=f"guardrail:{self.s.guardrail_id}", region=self.s.bedrock_region,
            latency_ms=int((time.monotonic() - started) * 1000), price_known=False,
            purpose="input_guardrail",
        )
        return blocked, usage

    def analyze(self, ctx: Context):
        return self._structured(self.s.analysis_model_id or self.s.small_model_id, self.prompts["extractor"],
                                _ctx_json(ctx),
                                "analyze", Analysis, max_tokens=1200)

    def monitor_objective(self, ctx: Context, objective: ObjectiveDraft):
        # rare (once per proposal) and judgement-heavy, so it gets the bigger model
        return self._structured(
            self.s.entity_model_id, self.prompts["objective-deriver"],
            _ctx_json(ctx, proposed_objective=objective.model_dump()), "monitor_objective",
            MonitorDecision, max_tokens=400)

    def plan_tactic(self, ctx: Context):
        return self._structured(self.s.small_model_id, self.prompts["tactic-planner"], _ctx_json(ctx),
                                "plan_tactic", TacticChoice, max_tokens=400)

    @property
    def backup_writer_model(self) -> str | None:
        """If the writer stalls, a second model writes the reply (default: the entity model)."""
        w = self.s.writer_model_id
        if not w:
            return None
        backup = self.s.backup_writer_model_id or self.s.entity_model_id
        return backup if backup != w else None

    def write_response(self, ctx: Context, tactic: TacticChoice, constraints: list[str],
                       model_id: str | None = None):
        user = _ctx_json(ctx, selected_tactic=tactic.tactic.value, persona=tactic.persona.model_dump(),
                         tactic_rationale=tactic.rationale, rewrite_constraints=constraints)
        text, usage, _ = self._converse(
            model_id or self.s.writer_model_id or self.s.entity_model_id, self.prompts["response-writer"], user, "write_response",
            self.s.max_output_tokens, 0.7, guardrail=True)
        text = text.strip()
        if not text:
            raise ProviderParseError("empty reply")
        return text, usage

    def monitor_output(self, ctx: Context, text: str):
        return self._structured(
            self.s.small_model_id, self.prompts["monitor"], _ctx_json(ctx, draft_reply=text),
            "monitor_output", MonitorDecision, max_tokens=400)

    def check_facts(self, ctx: Context, text: str):
        # the bigger model: it needs to actually KNOW whether a cited study, date or case is real
        return self._structured(
            self.s.entity_model_id, self.prompts["fact-checker"],
            json.dumps({"draft_reply": text, **({"reference_notes": ctx.research} if ctx.research else {})}),
            "check_facts", FactCheck, max_tokens=700)

    def play_game(self, game: str, state: dict):
        # Its own model (game_model_id), warm enough not to play the same thing every time. Only the game state is sent.
        model = self.s.game_model_id or self.s.small_model_id
        system = self.prompts["game-player"] + "\n\n" + self.game_prompts.get(game, "")
        text, usage, _ = self._converse(model, system, json.dumps({"game": game, **state}), "play_game", 160, 0.8)
        try:
            return extract_json(text), usage
        except ValueError as e:
            raise ProviderParseError("play_game: no JSON in the reply") from e
