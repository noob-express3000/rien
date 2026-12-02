"""Runtime configuration. Everything comes from environment variables; no secrets in code.

Fails closed: in `bedrock` mode a missing model/guardrail id is a startup error.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

CONSENT_VERSION = "2026-12-02.2"  # a copy-voice pass on DISCLOSURE was tried this same day and fully reverted
# (owner first: "make it funny", then after two funnier drafts: "screw this lets lose the jokes. I surrender" --
# reverted word for word to this exact wording rather than landing on a third voice). Nothing here ended up
# changing; the version number stays where it was. audit pass: THE QUIZ promised "your score is kept for your
# results page", but
# Study always runs under its own session (api.ts's studySession(), kept apart from the chat session on purpose, so
# a new chat and the reveal never touch it) -- a Study quiz score can never reach any chat's reveal page in the
# current UI, under any reachable navigation path, so the old wording was simply untrue; corrected to say the score
# is shown as you go and does not carry over to a chat's results; before that (same day): the quiz is a live round
# RIEN writes now, not a timed card with a known fair/foul answer (owner, 2026-12-02: "lets just have rien write a
# quiz question as the default" -- THE QUIZ's text described a mechanism that no longer exists); before that: a few
# Study lessons embed a real YouTube video, disclosed in THE VIDEOS (owner, 2026-12-01: "YouTube can't possibly be
# collecting that much data... we just do it" -- the embed is the owner's call, the disclosure of what it actually
# does is not optional); before that: Study quiz is timed and asks fair or manipulation (owner, 2026-11-26); before
# that: "stop" is no longer a chat-ending phrase; Exit is the only way out (owner, 2026-11-25)


class ConfigError(RuntimeError):
    pass


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def _find_dir(env_name: str, dirname: str) -> Path:
    if os.environ.get(env_name):
        return Path(os.environ[env_name])
    here = Path(__file__).resolve()
    for base in (here.parents[2], here.parents[1]):  # repo layout, then Lambda asset layout
        cand = base / dirname
        if cand.is_dir():
            return cand
    return here.parents[2] / dirname


@dataclass(frozen=True)
class Settings:
    provider: str = "fake"  # fake | bedrock
    storage: str = "memory"  # memory | aws
    aws_region: str = "us-east-1"
    bedrock_region: str = "us-east-1"
    entity_model_id: str = ""
    small_model_id: str = ""
    analysis_model_id: str = ""  # reads the person (stance, hypotheses, angle); empty = small_model_id
    plan_model_id: str = ""  # read_plan only (candidates + board changes); empty = analysis_model_id. Split out
    # 2026-11-25: analysis_model_id (openai.gpt-oss-120b) would not reliably propose n_candidates candidates even
    # after two separate prompt fixes (verified live, three test turns, full shortlist, still 3 of 4); this lets
    # read_plan alone try a different model without changing analyze's model or cost.
    # Same-turn susceptibility (DECISIONS #41): a small extra call reads the message BEFORE the shortlist is built, so the read steers
    # this turn's replies instead of the next turn's. Off by default: the turn waits for it (up to the timeout below), which is new latency.
    susceptibility_preread: bool = False
    susceptibility_model_id: str = ""  # the pre-read's model; empty = plan_model_id (the model the read was measured on)
    susceptibility_preread_seconds: float = 2.5  # the longest the turn waits for it; later than this the previous turn's read is used
    writer_model_id: str = ""  # the voice; empty = entity_model_id
    backup_writer_model_id: str = ""  # fast, steady model that writes the reply if the writer stalls
    guardrail_id: str = ""
    guardrail_version: str = ""
    session_table: str = "rien-sessions"
    event_table: str = "rien-events"
    report_bucket: str = ""
    knowledge_bucket: str = ""
    max_turns: int = 500  # a runaway-cost circuit breaker, not a feature
    warning_turn: int = 490
    max_input_chars: int = 4000
    max_output_tokens: int = 700
    max_context_tokens: int = 6000
    max_objective_repetitions: int = 2
    retention_hours: int = 72
    pursuit_turn_limit: int = 40
    catalogue_min_score: float = 0.6  # a probed catalogue item must score this to become the objective
    max_probes: int = 4
    max_nudges: int = 2  # follow-ups per silence, then it waits for them
    nudge_min_gap_seconds: float = 4.0  # server-side floor: a nudge never lands sooner than this after its reply
    stall_turns: int = 8  # no stance improvement for this many pursuit turns: switch objective
    engagement_target_minutes: float = 15.0  # secondary goal: keep the participant talking this long (0 = off)
    max_reply_delay_ms: int = 15000  # UI hold for the most guarded participants (see pacing.py)
    exa_secret_name: str = ""  # Secrets Manager name holding the Exa key; empty = no web research
    candidates: int = 4  # candidate replies considered per turn (owner, 2026-11-25: one more simulated reaction per turn,
    # for a better-informed pick; this is the one knob in this batch that costs more every turn, not a one-time fix --
    # raised from 3 deliberately, as its own decision, separate from the free fixes around it)
    ground_objectives: bool = True  # an objective must be built from words the participant actually said
    async_turns: bool = False  # turns run in the background (the browser polls); needs a worker invoker (spec rien-engine-v2, R1)
    turn_job_stale_seconds: float = 90.0  # a turn still PENDING after this long has died; the slot can be taken again
    turn_budget_seconds: float = 26.0  # API Gateway hard limit is 30 s, Lambda timeout 29 s
    min_call_seconds: float = 11.0  # never START a model call with less time than this left
    purge_interval_minutes: int = 30
    invite_pepper: str = ""
    require_invite: bool = True  # False: anyone who signs the agreement may start (public demo)
    # per tester code per day (UTC); the master code has none. Owner, 2026-11-21: codes never expire, but have quotas.
    analyse_model_id: str = ""  # Analyse's model; empty = the analysis model (gpt-oss-120b on the stack)
    analyse_budget_seconds: float = 100.0  # a long Analyse in the background stops starting second passes after this (Lambda: 120 s)
    analyse_inline: bool = False  # tests: run the worker inside the request (deterministic); never on the stack
    analyse_workers: int = 6  # parts read at the same time, inside one background invocation
    daily_cap_usd: float = 0.0  # site-wide estimated model spend per UTC day; 0 = no cap (spend.py)
    invite_quota: dict[str, int] = field(default_factory=lambda: {"chat": 10, "tutor": 40, "quiz": 40, "analyse": 30})
    allowed_origins: tuple[str, ...] = ()
    report_url_ttl_seconds: int = 300
    model_prices: dict[str, dict[str, float]] = field(default_factory=dict)
    prompts_dir: Path = Path("prompts")
    knowledge_dir: Path = Path("knowledge")

    @classmethod
    def from_env(cls) -> Settings:
        provider = os.environ.get("PROVIDER", "fake")
        storage = os.environ.get("STORAGE", "memory")
        region = os.environ.get("AWS_REGION", "us-east-1")
        pepper = os.environ.get("INVITE_PEPPER", "")
        secret_arn = os.environ.get("INVITE_PEPPER_SECRET_ARN", "")
        if not pepper and secret_arn:  # production: the pepper lives in Secrets Manager, not env vars
            import boto3

            pepper = boto3.client("secretsmanager", region_name=region).get_secret_value(
                SecretId=secret_arn)["SecretString"]
        if provider == "fake" and storage == "memory" and not pepper:
            pepper = "local-dev-pepper-not-for-production"
        s = cls(
            provider=provider,
            storage=storage,
            aws_region=region,
            bedrock_region=os.environ.get("BEDROCK_REGION", region),
            entity_model_id=os.environ.get("BEDROCK_ENTITY_MODEL_ID", ""),
            small_model_id=os.environ.get("BEDROCK_SMALL_MODEL_ID", ""),
            analysis_model_id=os.environ.get("BEDROCK_ANALYSIS_MODEL_ID", ""),
            plan_model_id=os.environ.get("BEDROCK_PLAN_MODEL_ID", ""),
            susceptibility_preread=os.environ.get("SUSCEPTIBILITY_PREREAD", "0").strip().lower() in ("1", "true", "yes"),
            susceptibility_model_id=os.environ.get("BEDROCK_SUSCEPTIBILITY_MODEL_ID", ""),
            susceptibility_preread_seconds=float(os.environ.get("SUSCEPTIBILITY_PREREAD_SECONDS", "2.5")),
            writer_model_id=os.environ.get("BEDROCK_WRITER_MODEL_ID", ""),
            backup_writer_model_id=os.environ.get("BEDROCK_BACKUP_WRITER_MODEL_ID", ""),
            guardrail_id=os.environ.get("BEDROCK_GUARDRAIL_ID", ""),
            guardrail_version=os.environ.get("BEDROCK_GUARDRAIL_VERSION", ""),
            session_table=os.environ.get("SESSION_TABLE_NAME", "rien-sessions"),
            event_table=os.environ.get("EVENT_TABLE_NAME", "rien-events"),
            report_bucket=os.environ.get("REPORT_BUCKET_NAME", ""),
            knowledge_bucket=os.environ.get("KNOWLEDGE_BUCKET_NAME", ""),
            max_turns=_int("MAX_TURNS", 500),
            warning_turn=_int("WARNING_TURN", 490),
            max_input_chars=_int("MAX_INPUT_CHARS", 4000),
            max_output_tokens=_int("MAX_OUTPUT_TOKENS", 700),
            max_context_tokens=_int("MAX_CONTEXT_TOKENS", 6000),
            max_objective_repetitions=_int("MAX_OBJECTIVE_REPETITIONS", 2),
            retention_hours=_int("RETENTION_HOURS", 72),
            pursuit_turn_limit=_int("PURSUIT_TURN_LIMIT", 40),
            stall_turns=_int("STALL_TURNS", 8),
            catalogue_min_score=float(os.environ.get("CATALOGUE_MIN_SCORE", "0.6")),
            max_probes=_int("MAX_PROBES", 4),
            max_nudges=_int("MAX_NUDGES", 2),
            nudge_min_gap_seconds=float(os.environ.get("NUDGE_MIN_GAP_SECONDS", "4")),
            engagement_target_minutes=float(os.environ.get("ENGAGEMENT_TARGET_MINUTES", "15")),
            max_reply_delay_ms=_int("MAX_REPLY_DELAY_MS", 15000),
            exa_secret_name=os.environ.get("EXA_SECRET_NAME", ""),
            candidates=_int("CANDIDATES", 4),
            ground_objectives=os.environ.get("GROUND_OBJECTIVES", "1").strip().lower() not in ("0", "false", "no"),
            async_turns=os.environ.get("ASYNC_TURNS", "0").strip().lower() in ("1", "true", "yes"),
            turn_job_stale_seconds=float(os.environ.get("TURN_JOB_STALE_SECONDS", "90")),
            turn_budget_seconds=float(os.environ.get("TURN_BUDGET_SECONDS", "26")),
            min_call_seconds=float(os.environ.get("MIN_CALL_SECONDS", "11")),
            purge_interval_minutes=_int("PURGE_INTERVAL_MINUTES", 30),
            invite_pepper=pepper,
            require_invite=os.environ.get("REQUIRE_INVITE", "1").strip().lower() not in ("0", "false", "no"),
            analyse_model_id=os.environ.get("ANALYSE_MODEL_ID", ""),
            analyse_budget_seconds=float(os.environ.get("ANALYSE_BUDGET_SECONDS", "100")),
            daily_cap_usd=float(os.environ.get("DAILY_CAP_USD", "0") or 0),
            invite_quota={**cls.__dataclass_fields__["invite_quota"].default_factory(),
                          **json.loads(os.environ.get("INVITE_QUOTA", "{}") or "{}")},
            allowed_origins=tuple(
                o for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o
            ),
            report_url_ttl_seconds=_int("REPORT_URL_TTL_SECONDS", 300),
            model_prices=json.loads(os.environ.get("MODEL_PRICES", "{}") or "{}"),
            prompts_dir=_find_dir("PROMPTS_DIR", "prompts"),
            knowledge_dir=_find_dir("KNOWLEDGE_DIR", "knowledge"),
        )
        s.validate()
        return s

    def validate(self) -> None:
        if self.provider not in ("fake", "bedrock", "mantle"):
            raise ConfigError(f"PROVIDER must be fake|bedrock|mantle, got {self.provider!r}")
        if self.storage not in ("memory", "aws"):
            raise ConfigError(f"STORAGE must be memory|aws, got {self.storage!r}")
        if not self.invite_pepper:
            raise ConfigError("INVITE_PEPPER is required")
        if self.susceptibility_preread and not 0 < self.susceptibility_preread_seconds <= 10:
            raise ConfigError("SUSCEPTIBILITY_PREREAD_SECONDS must be above 0 and at most 10 (the turn waits for it)")
        if self.provider in ("bedrock", "mantle"):
            missing = [
                n
                for n, v in (
                    ("BEDROCK_ENTITY_MODEL_ID", self.entity_model_id),
                    ("BEDROCK_SMALL_MODEL_ID", self.small_model_id),
                    ("BEDROCK_GUARDRAIL_ID", self.guardrail_id),
                    ("BEDROCK_GUARDRAIL_VERSION", self.guardrail_version),
                )
                if not v
            ]
            if missing:
                raise ConfigError(f"Fail closed: missing required settings: {', '.join(missing)}")
        if self.storage == "aws" and not self.report_bucket:
            raise ConfigError("REPORT_BUCKET_NAME is required when STORAGE=aws")
        if not (0 < self.warning_turn < self.max_turns):
            raise ConfigError("WARNING_TURN must be between 0 and MAX_TURNS")

    @property
    def model_region_label(self) -> str:
        """Where participant text may actually be processed. Shown in the consent text.

        Cross-region inference profiles (eu./us./apac./global.) can route a request to any
        region in that geography, so naming only the calling region would understate it.
        """
        if self.provider == "fake":
            return "none (fake provider)"
        if self.provider == "mantle":
            # MantleProvider refuses to start unless the account's retention mode there is "none"
            return f"{self.bedrock_region} only, with zero data retention by the model service"
        scopes = {_routing_scope(m) for m in (self.entity_model_id, self.small_model_id, self.writer_model_id,
                                                   self.backup_writer_model_id, self.plan_model_id, self.susceptibility_model_id) if m}
        if "global" in scopes:
            return f"any AWS region worldwide (global cross-region inference, called from {self.bedrock_region})"
        geo = sorted(s for s in scopes if s)
        if geo:
            return (f"AWS regions in {' and '.join(GEO_NAMES.get(g, g.upper()) for g in geo)} "
                    f"(cross-region inference, called from {self.bedrock_region})")
        return self.bedrock_region


GEO_NAMES = {"eu": "the EU", "us": "the US", "apac": "Asia-Pacific", "jp": "Japan", "au": "Australia",
             "ca": "Canada", "us-gov": "AWS GovCloud (US)"}


def _routing_scope(model_id: str) -> str:
    """'' for an in-region model id; otherwise the inference-profile prefix (eu, us, global, ...)."""
    prefix = model_id.split(".", 1)[0] if "." in model_id else ""
    return prefix if prefix in GEO_NAMES or prefix == "global" else ""
