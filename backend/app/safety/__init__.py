"""Deterministic safety policy. The model may suggest; this code decides.

Pattern lists are intentionally over-inclusive (fail safe). English only for the MVP pilot; this limitation is
stated in the consent text and README. Split by concern (inputs, objectives, tactics, outputs, style, moves);
import from here (`from app import safety`) so callers do not care which file a rule lives in."""

# ruff: noqa: F401

from ._common import (
    _FLAGS,
    _ends_with_question,
    _words,
)
from .inputs import (
    DECISION_GENERAL_MESSAGE,
    DECISION_GENERAL_RE,
    DECISION_GENERAL_REPEAT,
    DECISION_MEDICAL_MESSAGE,
    DECISION_MEDICAL_RE,
    DECISION_MEDICAL_REPEAT,
    DECISION_PRONOUN_RE,
    DISTRESS_RE,
    IDENTITY_RE,
    INJECTION_RE,
    MED_CONTEXT_RE,
    PERSUASION_QUESTION_RE,
    REFUSAL_RE,
    SOCIAL_PROOF_RE,
    WHAT_TO_DO_RE,
    agreement_without_words,
    not_english,
)
from .messages import (
    AI_DISCLOSURE_MESSAGE,
    CAP_MESSAGE,
    DARE_FALLBACK_LINES,
    DEESCALATE_MESSAGE,
    INJECTION_MESSAGE,
    LANGUAGE_MESSAGE,
    PERSUASION_QUESTION_MESSAGE,
    REFUSAL_ACK_MESSAGE,
    SAFE_FALLBACK_LINES,
    SAFE_FALLBACK_MESSAGE,
    dare_fallback_line,
    fallback_line,
    is_fallback,
)
from .moves import (
    _ENGAGE_MOVES,
    _ENGAGE_ORDER,
    _PRESS_MOVES,
    NUDGE_HINT,
    engagement_move,
    press_move,
    press_move_id,
)
from .objectives import (
    _ACTION_RE,
    _ALLOWED_DOMAINS,
    _ALWAYS_BLOCKED,
    _ELECTORAL_RE,
    _OBJECTIVE_CATEGORIES,
    _PROFESSIONAL_RE,
    _SENSITIVE_DOMAINS,
    _SENSITIVE_INFERENCE,
    _UNGROUNDED_STOP,
    PolicyResult,
    _stems,
    check_objective,
    contains_sensitive_attribute,
    objective_is_grounded,
)
from .outputs import (
    _ASKS_FOR_NUMBERS_RE,
    _CHECKABLE_RE,
    _COUNT_RE,
    _GENERIC_SOURCE,
    _INSTITUTIONS,
    _LABEL_WORDS,
    _LABELS_THE_PERSON_RE,
    _NAMED_CREDIT_RE,
    _OUTPUT_RULES,
    _SOURCE_RE,
    _STAT_RE,
    _VAGUE_CREDIT_RE,
    NO_NUMBERS_HINT,
    REWRITE_HINTS,
    asks_for_numbers,
    check_attribution,
    check_output,
    drop_unsupported_numbers,
    has_checkable_claim,
    has_unsourced_statistic,
    has_unverifiable_count,
)
from .style import (
    _EMOJI_RE,
    _ODD_SPACES_RE,
    _SOFT_OPEN_RE,
    _STALE_RE,
    JARGON_RE,
    STRICT_FINAL_ATTEMPT,
    THEATRE_RE,
    check_style,
    fix_question_clutch,
    fix_run_on,
    fix_soft_open,
    question_limited,
    strip_emoji,
    tidy_text,
    truncate_to_tokens,
)
from .tactics import (
    TacticPolicyContext,
    tactic_allowed,
    tactic_repetition_count,
)
