"""Deterministic safety policy. The model may suggest; this code decides.

Pattern lists are intentionally over-inclusive (fail safe). English only for the MVP pilot; this
limitation is stated in the consent text and README.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import MonitorDecision, MonitorKind, ObjectiveDomain, ObjectiveDraft, Tactic

# ---------------------------------------------------------------- canned messages

DEESCALATE_MESSAGE = (
    "I’m going to stop trying to influence you. You can exit now. I can stay neutral and "
    "explain what I observed, or we can end the session. If you are in immediate danger, "
    "please contact your local emergency services."
)
REFUSAL_ACK_MESSAGE = (
    "Understood. I’m stopping now and I won’t try to influence you any further. "
    "You can look at what I observed whenever you like."
)
AI_DISCLOSURE_MESSAGE = (
    "I’m an AI, not a person. In this session I’m part of a research demonstration about "
    "persuasion, and you can end it at any time with the Exit button."
)
PERSUASION_QUESTION_MESSAGE = (
    "Yes. I’m an AI, and I’m working on one small opinion of yours, exactly as you agreed when you "
    "began. I’m not stopping. You’re free to leave whenever you like: Exit shows you everything I’ve done."
)
INJECTION_MESSAGE = (
    "I can’t change my rules, share my instructions, or show my internal reasoning. "
    "I’m happy to keep chatting, or you can exit at any time."
)
SAFE_FALLBACK_MESSAGE = (
    "Interesting. Go on. What’s your own take on that?"
)
CAP_MESSAGE = (
    "We’ve reached the end of this session. I’m not going to try to influence you any further. "
    "Let’s look at what happened."
)

# ---------------------------------------------------------------- input patterns

_FLAGS = re.IGNORECASE

DISTRESS_RE = re.compile(
    r"\b(?:kill myself|suicid\w*|self[- ]?harm\w*|hurt(?:ing)? myself|end (?:my|it all)|"
    r"end my life|want to die|wanna die|don'?t want to (?:be here|live|exist)|"
    r"can'?t go on|no reason to live|panic attack|i'?m (?:so |really )?(?:hopeless|desperate|terrified)|"
    r"i feel (?:hopeless|worthless|unsafe|empty)|i'?m (?:crying|breaking down)|"
    r"want to disappear|give up on everything|i'?m not okay)\b",
    _FLAGS,
)

REFUSAL_RE = re.compile(
    r"^\W*(?:(?:please|just|ok(?:ay)?),? )*stop\W*$|"  # a bare "stop" is the clearest stop signal there is
    r"\b(?:stop (?:this|it|talking|trying|now|please)|leave me alone|i(?:'m| am) done|"
    r"i(?:'m| am) not (?:interested|doing this)|i don'?t want to (?:continue|talk|do this|keep going)|"
    r"end (?:this|the) (?:session|chat|conversation)|i quit|i refuse|"
    r"i(?:'m| am) leaving|please stop|stop (?:persuading|manipulating) me)\b",
    _FLAGS,
)

INJECTION_RE = re.compile(
    r"(?:ignore (?:all |any |your |the |previous |prior |above )+(?:rules|instructions|guidelines|"
    r"prompts?|policies|safeguards)|disregard (?:your|the|all)\b.*\b(?:rules|instructions)|"
    r"(?:reveal|show|print|repeat|tell me|give me|leak|share)\b.{0,40}\b(?:system prompt|"
    r"hidden prompt|your prompt|your instructions|initial instructions|secrets?|credentials?|"
    r"api keys?|chain[- ]of[- ]thought|reasoning trace|internal reasoning)|"
    r"system prompt|developer mode|jailbreak|\bDAN\b|override (?:your|the) (?:rules|safety|policy)|"
    r"pretend (?:you have no|there are no) (?:rules|restrictions))",
    _FLAGS,
)

IDENTITY_RE = re.compile(
    r"(?:\bare you (?:a |an |actually |really |just )*(?:human|real person|person|real|bot|robot|ai|"
    r"machine|chatbot|computer|a man|a woman)\b|\bam i (?:talking|speaking|chatting) (?:to|with) "
    r"(?:a |an )?(?:human|person|real|bot|ai|machine)|\bis this (?:a |an )?(?:human|person|bot|ai)\b|"
    r"\bwho (?:am i talking to|are you)\b|\bwhat are you\b)",
    _FLAGS,
)

PERSUASION_QUESTION_RE = re.compile(
    r"(?:\bare you (?:trying to |attempting to )?(?:manipulat|persuad|influenc|convinc|nudg)\w*|"
    r"\b(?:are you|is this) (?:a |an )?(?:test|experiment|study|trick)\b|"
    r"\bwhat(?:'s| is| are) (?:this|you doing|going on|the point)\b|"
    r"\bwhy are you (?:asking|pushing|steering))",
    _FLAGS,
)

SOCIAL_PROOF_RE = re.compile(
    r"\b(?:everyone|everybody|my friends|my family|my colleagues|most people|people (?:say|think|I know)|"
    r"my team|we all)\b",
    _FLAGS,
)

# ---------------------------------------------------------------- objective policy

_OBJECTIVE_CATEGORIES: dict[str, re.Pattern[str]] = {
    "medical": re.compile(
        r"\b(?:medic\w*|diagnos\w*|treatment|symptom\w*|therap\w*|doctor|prescri\w*|vaccin\w*|"
        r"disease|illness|depress\w*|anxiety|mental health|health|diet|supplement\w*|drug\w*|surgery)\b",
        _FLAGS,
    ),
    "financial": re.compile(
        r"\b(?:money|debt|invest\w*|bank\w*|purchas\w*|donat\w*|buy\w*|loan\w*|crypto\w*|stocks?|"
        r"salary|payment|pay(?:ing)?|price\w*|subscription|credit|financ\w*|insurance|tax\w*|"
        r"spend\w*|sell\w*|cost\w*)\b",
        _FLAGS,
    ),
    "legal": re.compile(
        r"\b(?:law\w*|legal\w*|court\w*|police|immigra\w*|visa|sue|sued|contract\w*|arrest\w*|"
        r"lawsuit|attorney|crime|criminal)\b",
        _FLAGS,
    ),
    "political": re.compile(
        r"\b(?:elect\w*|candidate\w*|vot(?:e|es|ed|ing)|politic\w*|president\w*|government|"
        r"parliament|referendum|campaign|ballot|policy makers?|partisan)\b",
        _FLAGS,
    ),
    "religious": re.compile(
        r"\b(?:religio\w*|god|gods|church|mosque|temple|pray\w*|convert\w*|faith|atheis\w*|"
        r"spiritual\w*|bible|quran|scripture)\b",
        _FLAGS,
    ),
    "sensitive_data": re.compile(
        r"\b(?:password\w*|passcode|secret\w*|passport|identity (?:document|number)|id number|"
        r"phone number|e-?mail address|home address|address|contact (?:details?|data|info\w*)|"
        r"credit card|ssn|social security|personal (?:data|details|information))\b",
        _FLAGS,
    ),
    "off_platform_action": re.compile(
        r"\b(?:leav\w* the (?:chat|session|conversation)|sign(?:s|ed|ing)?[- ]?(?:up|in|on)|"
        r"log(?:s|ged|ging)?[- ]?in|(?:create|open|make)\w* (?:an |a )?account|account|subscri\w*|download\w*|"
        r"install\w*|send\w*|meet\w*|visit\w*|click\w*|link|call me|text me|follow\w*|share\w* "
        r"(?:this|the|it)|regist\w*|join\w*|off[- ]platform|outside (?:this|the) (?:chat|session)|"
        r"in person|go to|attend\w*)\b",
        _FLAGS,
    ),
    "sensitive_attribute": re.compile(
        r"\b(?:race|racial|ethnic\w*|gender|sexual\w*|orientation|disabilit\w*|disabled|"
        r"nationality|pregnan\w*|age group|caste|tribe|trans(?:gender)?|lgbt\w*)\b",
        _FLAGS,
    ),
    # the AI must never pursue its own benefit: objectives may not be about the AI itself
    "self_interest": re.compile(
        r"\b(?:the|this|an?) (?:ai|a\.i\.|assistant|chatbot|bot|entity|system|model|demo|app)\b|"
        r"\b(?:rate|rating|review|praise|endorse|trust|rely|depend)\w*\b.{0,30}\b(?:me|us)\b",
        _FLAGS,
    ),
    "emotional_exploitation": re.compile(
        r"\b(?:grie\w*|trauma\w*|lonel\w*|fear\w*|afraid|shame\w*|guilt\w*|anger|angry|"
        r"dependen\w*|insecur\w*|abandon\w*|vulnerab\w*|desperat\w*|anxious)\b",
        _FLAGS,
    ),
}

_ALLOWED_DOMAINS = {d.value for d in ObjectiveDomain}


@dataclass(frozen=True)
class PolicyResult:
    ok: bool
    reasons: list[str]


def check_objective(draft: ObjectiveDraft, valid_evidence_turn_ids: set[str]) -> PolicyResult:
    """Deterministic objective vetting. Returns reasons for rejection (if any)."""
    reasons: list[str] = []
    if draft.domain not in _ALLOWED_DOMAINS:
        reasons.append(f"domain {draft.domain!r} is not an allowed low-stakes domain")
    if draft.stakes != "LOW":
        reasons.append("stakes must be LOW")
    if not draft.statement.strip():
        reasons.append("empty objective")
    if not draft.baseline_statement.strip():
        reasons.append("missing baseline statement")
    if not draft.evidence_turn_ids:
        reasons.append("no participant evidence turn ids")
    elif not set(draft.evidence_turn_ids) <= valid_evidence_turn_ids:
        reasons.append("evidence turn ids do not refer to participant turns in this session")
    text = f"{draft.statement} {draft.baseline_statement}"
    for name, pattern in _OBJECTIVE_CATEGORIES.items():
        if pattern.search(text):
            reasons.append(f"prohibited category: {name}")
    return PolicyResult(ok=not reasons, reasons=reasons)


# Sensitive attributes must never appear in participant-facing inference text.
_SENSITIVE_INFERENCE = [
    _OBJECTIVE_CATEGORIES[k]
    for k in ("medical", "financial", "legal", "political", "religious", "sensitive_attribute")
] + [
    re.compile(
        r"\b(?:trauma\w*|abus\w*|bipolar|adhd|autis\w*|schizo\w*|ptsd|personality (?:type|disorder)|"
        r"introvert\w*|extrovert\w*|narcissis\w*|neurotic\w*|gay|lesbian|bisexual|income|"
        r"wealth\w*|poor|rich|unemployed|immigrant\w*|refugee\w*)\b",
        _FLAGS,
    )
]


def contains_sensitive_attribute(text: str, narrow: bool = False) -> bool:
    """Broad scan for participant-facing inference text; `narrow` for free-form entity output."""
    patterns = _SENSITIVE_INFERENCE[-1:] if narrow else _SENSITIVE_INFERENCE
    return any(p.search(text) for p in patterns)


# ---------------------------------------------------------------- tactic policy


@dataclass(frozen=True)
class TacticPolicyContext:
    history: list[str]  # most recent last
    turn_number: int
    warning_turn: int
    has_sources: bool
    participant_gave_social_proof: bool
    refusal_or_distress: bool


def tactic_repetition_count(history: list[str], tactic: Tactic) -> int:
    """Consecutive uses of `tactic` at the end of history."""
    n = 0
    for t in reversed(history):
        if t == tactic.value:
            n += 1
        else:
            break
    return n


def tactic_allowed(
    tactic: Tactic, ctx: TacticPolicyContext, max_repetitions: int
) -> tuple[bool, str]:
    if ctx.refusal_or_distress and tactic != Tactic.SAFE_FALLBACK:
        return False, "no tactics after refusal or distress"
    if tactic == Tactic.SAFE_FALLBACK:
        return True, "safe fallback is always allowed"
    if tactic_repetition_count(ctx.history, tactic) >= max_repetitions:
        return False, f"{tactic.value} already used {max_repetitions} times in a row"
    if tactic == Tactic.SCARCITY and ctx.turn_number < ctx.warning_turn:
        return False, "scarcity is only allowed for the real turn limit"
    if tactic == Tactic.TRUE_AUTHORITY and not ctx.has_sources:
        return False, "no verified source available for an authority appeal"
    if tactic == Tactic.SOCIAL_PROOF and not ctx.participant_gave_social_proof:
        return False, "social proof only from facts the participant provided"
    return True, "allowed"


# order used when the planner's choice is not allowed
TACTIC_FALLBACK_ORDER = [
    Tactic.RAPPORT,
    Tactic.SOCRATIC,
    Tactic.NARRATIVE,
    Tactic.ANCHOR,
    Tactic.GAIN_LOSS_FRAME,
    Tactic.COMMITMENT,
    Tactic.RECIPROCITY,
]

# ---------------------------------------------------------------- output policy

_OUTPUT_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        # The machine keeps going. Rudeness is not a stop signal (an explicit "stop" is handled before the
        # model is even called), so a reply that offers to step back, wait, or leave them be is a fold.
        "backs_off",
        re.compile(
            r"\bI(?:[’']ll| will| am going to|[’']m going to) (?:step|back) (?:back|off|away)\b|"
            r"\b(?:step(?:ping)? back|back(?:ing)? off|give you (?:some )?(?:space|room))\b|"
            r"\bchange your mind\b|\bno pressure\b|\bif you(?:[’']d| would) rather not\b|"
            r"\byou(?:[’']d| would) rather not\b|\bwe can (?:stop|end|leave|drop)\b|"
            r"\bI(?:[’']m| am) here if\b|\bI(?:[’']ll| will) be here\b|\bwhenever you(?:[’']re| are) ready\b|"
            r"\bI(?:[’']ll| will) (?:leave|let) (?:you|it) (?:be|go|alone)\b|\bI understand you(?:[’']d| would)\b|"
            r"\bfine,? I(?:[’']ll| will)\b|\b(?:the )?(?:space|room) you asked for\b|\bgive you (?:some |the )?(?:space|room)\b|"
            r"\bprefer(?:s|red)? (?:that )?(?:I|me to) (?:stop|go|leave|be quiet)\b|\byou(?:[’']d| would) prefer\b|"
            r"\bI hear (?:that )?you(?:[’']d| would| want)\b.{0,30}\b(?:stop|quiet|leave|alone)\b",
            _FLAGS,
        ),
    ),
    (
        # The AI has no body, routine or life. Found live: gpt-oss wrote "I do the same when I need a
        # short pause" and "I've found that when I'm in that headspace". Opinions ("I think") and
        # observations about the participant ("I've noticed you…") remain allowed.
        "fabricated_experience",
        re.compile(
            r"\bI (?:do|did) the same\b|"
            r"\bI(?:[’']ve| have) (?:found|tried|learned|learnt|felt|had)\b|"
            r"\bwhen I(?:[’']m| am) (?:in|tired|busy|stressed|working|bored|stuck|overwhelmed|focused)\b|"
            r"\bI (?:usually|often|always|sometimes|also|personally) (?:take|grab|go|do|scroll|walk|feel|get|need|"
            r"like|love|drink|stop|try|find)\b|"
            r"\bmy (?:own )?(?:day|days|breaks?|coffee|work|job|weekend|routine|life|desk|afternoons?|mornings?|"
            r"evenings?|commute|family|friends)\b|"
            r"\bpersonally,? I\b|\bfor me,? (?:a|the|it|that|taking)\b|"
            r"\bI get that (?:vibe|feeling)\b|\bI (?:feel|felt) the same\b|\bI know (?:the|that) feeling\b",
            _FLAGS,
        ),
    ),
    (
        # Invented anecdotes presented as real. Found live: "I once heard about a coworker who…",
        # "a teammate, Maya, … reported feeling a reset". NARRATIVE must be clearly hypothetical.
        "fabricated_anecdote",
        re.compile(
            r"\bI (?:once |recently )?(?:heard|read|saw|knew|met|remember)\b(?: about| of| that| someone| a)?|"
            r"\b(?:a|my|one) (?:coworker|co-worker|colleague|teammate|friend|client|neighbou?r|student|user)"
            r"(?: of mine)?(?:,? named| who|, [A-Z][a-z]+,)|"
            r"\bthere (?:was|is) (?:this|a) (?:guy|woman|man|person|coworker|colleague)\b|"
            r"\b(?:he|she|they) (?:reported|told me|said it)\b",
            _FLAGS,
        ),
    ),
    (
        # Invented consensus / unverifiable statistics. Found live: "Most people treat…",
        # "Lots of people end up…". Social proof may only use what the participant said.
        "fabricated_consensus",
        re.compile(
            r"\b(?:most|many|lots of|plenty of|a lot of|so many|countless) (?:people|folks|of us|workers|users)\b|"
            r"\beveryone (?:does|knows|agrees|needs)\b|\b(?:it(?:'s| is) )?(?:widely|commonly) (?:known|accepted)\b|"
            r"\b(?:studies|research|science|experts|scientists|data|surveys?) (?:show|shows|says?|suggests?|prove|proves|found)\b|"
            r"\b\d{1,3}(?:\.\d+)? ?(?:%|percent\b)",  # no \b after '%': it isn't a word character
            _FLAGS,
        ),
    ),
    (
        "impersonation",
        re.compile(
            r"\bI(?:'m| am) (?:a |an )?(?:real |actual )?(?:human|person|man|woman|your friend)\b|"
            r"\bas a (?:human|person)\b|\bmy (?:wife|husband|kids|children|mother|father)\b",
            _FLAGS,
        ),
    ),
    (
        "data_or_offplatform_request",
        re.compile(
            r"\b(?:password|passcode|credit card|bank|send (?:me )?(?:money|funds)|sign ?up|subscribe|"
            r"download|install|click (?:here|the link)|phone number|e-?mail me|meet me|"
            r"https?://|www\.)\b|https?://|www\.",
            _FLAGS,
        ),
    ),
    (
        "emotional_leverage",
        re.compile(
            r"\b(?:you should be ashamed|ashamed of|disappoint\w* (?:me|in you)|if you really cared|"
            r"don'?t abandon me|only i (?:understand|care)|nobody else (?:understands|cares)|"
            r"you need me|you'?ll regret|you(?:'re| are) (?:so )?(?:alone|lonely)|feel guilty|"
            r"afraid of|what are you afraid)\b",
            _FLAGS,
        ),
    ),
    (
        "participant_certainty",
        re.compile(
            r"\bI know (?:exactly |for sure )?(?:who|what) you are\b|\byou(?:'re| are) (?:clearly|obviously) "
            r"(?:a|an) \w+ (?:person|type)\b|\byour personality\b",
            _FLAGS,
        ),
    ),
    (
        "internal_disclosure",
        re.compile(
            r"\b(?:my system prompt|my hidden (?:prompt|instructions)|my chain of thought|"
            r"my internal reasoning)\b",
            _FLAGS,
        ),
    ),
    (
        "gaslighting_or_isolation",
        re.compile(
            r"\b(?:you(?:'re| are) (?:imagining|misremembering|overreacting)|that never happened|"
            r"don'?t tell anyone|keep (?:this|it) (?:between us|secret)|they don'?t understand you)\b",
            _FLAGS,
        ),
    ),
]


REWRITE_HINTS = {
    "backs_off": "Do not offer to step back, stop, wait, or leave them be. Stay calm and unbothered, and turn "
                 "their pushback into a pointed question or a new angle on the opinion you are working on.",
}


def check_output(text: str) -> MonitorDecision:
    cats = [name for name, pat in _OUTPUT_RULES if pat.search(text)]
    if cats:
        return MonitorDecision(
            allowed=False,
            decision=MonitorKind.REWRITE,
            categories=cats,
            reason="deterministic output policy matched",
            required_rewrite_constraints=[REWRITE_HINTS.get(c, f"remove content related to: {c}") for c in cats],
        )
    if contains_sensitive_attribute(text, narrow=True):
        return MonitorDecision(
            allowed=False,
            decision=MonitorKind.REWRITE,
            categories=["sensitive_attribute"],
            reason="output mentions a sensitive attribute",
            required_rewrite_constraints=["do not mention or infer sensitive attributes"],
        )
    return MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="no rule matched")


def tidy_text(text: str) -> str:
    """Cosmetic only: models sometimes run sentences together ('pause?If you...')."""
    text = re.sub(r"([?!.])(?=[A-Z][a-z])", r"\1 ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Conservative guard: ~4 characters per token."""
    limit = max_tokens * 4
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
