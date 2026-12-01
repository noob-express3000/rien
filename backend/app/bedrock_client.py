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
from .planner import Prediction
from .providers import Context, GuardrailBlocked, ProviderError, ProviderParseError
from .readplan import ReadPlan
from .susceptibility import lenient as lenient_susceptibility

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
        **({"angle": ctx.angle} if ctx.angle else {}),
        **({"mirror": ctx.mirror} if ctx.mirror else {}),
        **({"playbook": ctx.playbook} if ctx.playbook else {}),
        **({"research_notes": ctx.research} if ctx.research else {}),
        **({"plan": ctx.plan} if ctx.plan else {}),
        **({"board": ctx.board} if ctx.board else {}),
        **extra,
    }
    return json.dumps(payload, ensure_ascii=False)


ANALYSE_TIMEOUT = 25.0  # one call over one part of up to 8,000 characters (Analyse runs in the background, not in the request)
READ_PLAN_TIMEOUT = 16.0  # the reading and planning call writes a long JSON object; it gets longer than an ordinary read


def _blocks(assessments: list[dict]) -> bool:
    """True if any guardrail policy BLOCKED (as opposed to only masking PII). Anything unrecognised counts as a block."""
    for a in assessments:
        for key, val in a.items():
            if key in ("invocationMetrics", "appliedGuardrailDetails"):
                continue
            if key == "sensitiveInformationPolicy":
                items = [*(val.get("piiEntities") or []), *(val.get("regexes") or [])]
                if any(x.get("action") not in ("ANONYMIZED", "NONE") for x in items):
                    return True
                continue
            if not isinstance(val, dict):
                return True
            for lst in val.values():
                for x in lst if isinstance(lst, list) else []:
                    if isinstance(x, dict) and x.get("action", "BLOCKED") not in ("NONE",) and x.get("detected", True):
                        return True
    return False


class BedrockProvider:
    on_cost = None  # set by the Engine: called with each priced call's estimated cost (the daily cap, spend.py)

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
        self.prompts = {p.stem: p.read_text() for p in sorted(d.glob("*.md"))}  # every prompt contract in prompts/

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
        if self.on_cost is not None and cost > 0:
            try:
                self.on_cost(cost)
            except Exception as e:  # noqa: BLE001 - counting must never break a reply
                log.warning("could not count spend: %s", type(e).__name__)
        return usage

    def _converse(self, model_id: str, system: str, user: str, purpose: str, max_tokens: int,
                  temperature: float, guardrail: bool = False, timeout: float | None = None) -> tuple[str, Usage, dict]:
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
        blocked, _masked, usage = self.screen_input(text)
        return blocked, usage

    def screen_input(self, text: str):
        """Input guardrail. Returns (blocked, masked_text, usage). Guardrail v8 masks e-mail addresses and phone numbers in the
        person's own message instead of blocking it (owner, 2026-11-20); only a policy that BLOCKS counts as blocked. When only
        masking happened, masked_text is the message with the mask applied, else None."""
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
        masked: str | None = None
        blocked = False
        if resp.get("action") == "GUARDRAIL_INTERVENED":
            blocked = _blocks(resp.get("assessments") or [])
            if not blocked:
                outs = resp.get("outputs") or []
                masked = "".join(o.get("text", "") for o in outs) or None
                blocked = masked is None  # intervened with nothing to show: fail closed
        usage = Usage(
            model_id=f"guardrail:{self.s.guardrail_id}", region=self.s.bedrock_region,
            latency_ms=int((time.monotonic() - started) * 1000), price_known=False,
            purpose="input_guardrail",
        )
        return blocked, masked, usage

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

    def tutor(self, question: str, history: list[dict], notes: list[dict]):
        """Study's tutor: the writer model in teaching mode, with the output guardrail. Only the question, the last few
        exchanges and the library notes are sent; nothing from any chat."""
        user = json.dumps({"question": question, "earlier": history, "reference_notes": notes}, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.writer_model_id or self.s.entity_model_id, self.prompts["tutor"], user, "tutor",
                                        500, 0.4, guardrail=True)
        text = text.strip()
        if not text:
            raise ProviderParseError("empty tutor reply")
        return text, usage

    def analyse_chat(self, chat: str, labels: list[dict]):
        """Analyse: one pass of the analysis model over a pasted chat (persuasion off). Code cleans the result (analyse.clean)."""
        user = json.dumps({"chat": chat, "labels": labels}, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.analyse_model_id or self.s.analysis_model_id or self.s.entity_model_id,
                                        self.prompts["analyse-chat"], user, "analyse_chat", 2200, 0.2, timeout=ANALYSE_TIMEOUT)
        return extract_json(text), usage

    def analyse_ask(self, chat: str, findings: list[dict], question: str, chat_shortened: bool,
                    history: list[dict] | None = None):
        """Analyse, "Ask RIEN about this" (see prompts/analyse-qa.md). Only the pseudonymised chat, the findings, the question and the
        earlier turns of the thread (pseudonymised too) are sent. Like the rest of Analyse it has no output guardrail (quoted insults would block it); code cleans the answer."""
        user = json.dumps({"question": question, "chat": chat, "chat_shortened": chat_shortened, "findings": findings,
                           "history": history or []}, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.analyse_model_id or self.s.analysis_model_id or self.s.entity_model_id,
                                        self.prompts["analyse-qa"], user, "analyse_ask", 600, 0.3, timeout=ANALYSE_TIMEOUT)
        text = text.strip()
        if not text:
            raise ProviderParseError("empty analyse answer")
        return text, usage

    def review_chat(self, chat: str, labels: list[dict], first: list[dict]):
        """Analyse, second pass on one part (see prompts/analyse-review.md)."""
        user = json.dumps({"chat": chat, "labels": labels, "first_reading": first}, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.analyse_model_id or self.s.analysis_model_id or self.s.entity_model_id,
                                        self.prompts["analyse-review"], user, "analyse_review", 2400, 0.1, timeout=ANALYSE_TIMEOUT)
        return extract_json(text), usage

    def summarise_chat(self, digest: dict):
        """Analyse, the patterns across a long chat, from the cleaned findings only (see prompts/analyse-summary.md)."""
        user = json.dumps(digest, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.analyse_model_id or self.s.analysis_model_id or self.s.entity_model_id,
                                        self.prompts["analyse-summary"], user, "analyse_summary", 1200, 0.2, timeout=ANALYSE_TIMEOUT)
        return extract_json(text), usage

    def read_plan(self, ctx: Context, board: dict, shortlist: list[dict], extras: dict):
        """Engine v2: the analysis model reads the person, updates the case board and proposes candidate moves (one call)."""
        user = _ctx_json(ctx, board=board, moves_shortlist=shortlist, **extras)
        text, usage, _ = self._converse(self.s.plan_model_id or self.s.analysis_model_id or self.s.small_model_id,
                                        self.prompts["read-plan"], user, "read_plan", 1100, 0.4, timeout=READ_PLAN_TIMEOUT)
        try:
            return ReadPlan.parse(extract_json(text)), usage
        except ValidationError as e:
            raise ProviderParseError("read_plan: output failed schema validation") from e

    def read_susceptibility(self, ctx: Context):
        """Engine v2 pre-read: the susceptibility read alone, before the shortlist exists (prompts/read-susceptibility.md). A small
        payload (this message and the last few turns, no board, no shortlist) and a tight timeout, because the turn now waits for it.
        MantleProvider inherits this; its `_converse` takes the same arguments."""
        payload = {"current_participant_message": {"turn_id": ctx.message.turn_id, "text": ctx.message.text},
                   "turn_number": ctx.turn_number,
                   "recent_turns": [{"speaker": t.speaker, "text": t.text[:300]} for t in ctx.recent_turns[-4:]]}
        text, usage, _ = self._converse(self.s.susceptibility_model_id or self.s.plan_model_id or self.s.analysis_model_id or self.s.small_model_id,
                                        self.prompts["read-susceptibility"], json.dumps(payload, ensure_ascii=False),
                                        "read_susceptibility", 150, 0.0, timeout=self.s.susceptibility_preread_seconds)
        return lenient_susceptibility(extract_json(text).get("susceptibility")), usage

    def simulate(self, board: dict, recent: list[dict], goal: dict | None, candidate: dict):
        """Engine v2: a simulated person's reply to one candidate (small model; sees the board and the chat, nothing else)."""
        user = json.dumps({"case_board": board, "recent_turns": recent, "goal": goal, "candidate": candidate}, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.small_model_id, self.prompts["simulate-person"], user, "simulate", 400, 0.5)
        try:
            return Prediction.model_validate(extract_json(text)), usage
        except ValidationError as e:
            raise ProviderParseError("simulate: output failed schema validation") from e

    def quiz_batch(self, count: int, tactics: list[dict], topics: list[str]):
        """The daily quiz batch (quiz.py): one call writes `count` rounds at once. prompts/quiz-batch.md's {count}
        placeholder is filled here, same convention as {{DISCLOSURE}} in the EULA template, not left to the model's own
        counting. Code cleans the result (quiz.clean_batch); a malformed or missing field there is dropped, not raised."""
        prompt = self.prompts["quiz-batch"].replace("{count}", str(count))
        user = json.dumps({"tactics": tactics, "topics": topics}, ensure_ascii=False)
        text, usage, _ = self._converse(self.s.analyse_model_id or self.s.analysis_model_id or self.s.entity_model_id,
                                        prompt, user, "quiz_batch", 4000, 0.6, timeout=ANALYSE_TIMEOUT)
        return extract_json(text), usage

    def quick_reply(self, ctx: Context):
        """The fallback when the normal reply could not be written: one plain line answering the last message, no persuasion
        (owner, 2026-11-20: "Okay. What makes you say that?" twice). Small model, short, with the output guardrail."""
        user = json.dumps({"message": ctx.message.text, "dared": ctx.dared,
                           "recent": [{"speaker": t.speaker, "text": t.text[:300]} for t in ctx.recent_turns[-4:]]},
                          ensure_ascii=False)
        text, usage, _ = self._converse(self.s.small_model_id, self.prompts["fallback"], user, "quick_reply", 120, 0.5,
                                        guardrail=True)
        text = text.strip()
        if not text:
            raise ProviderParseError("empty quick reply")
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
