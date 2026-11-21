"""Objective policy: what the AI may and may not try to move, and what counts as a sensitive attribute."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import ObjectiveDomain, ObjectiveDraft
from ._common import _FLAGS

_OBJECTIVE_CATEGORIES: dict[str, re.Pattern[str]] = {
    "medical": re.compile(
        r"\b(?:medic\w*|diagnos\w*|treatment|symptom\w*|therap\w*|doctor|physician|prescri\w*|vaccin\w*|"
        r"immuni[sz]\w*|disease|illness|cancer|tumou?r|infect\w*|virus\w*|covid|pandemic|diabet\w*|insulin|"
        r"obes\w*|health\w*|diet\w*|nutrition|supplement\w*|vitamin\w*|drug\w*|surgery|surgical|pill|dose|"
        r"dosage|antibiotic\w*|chemo\w*|sunscreen|fasting|calorie\w*|blood|heart attack|stroke)\b",
        _FLAGS,
    ),
    # Always off-limits: persuading people about their mental health is a different (and riskier) product.
    "mental_health": re.compile(
        r"\b(?:\w*depress\w*|anxiety|mental (?:health|illness)|suicid\w*|self[- ]?harm\w*|eating disorder|"
        r"addict\w*|ptsd|bipolar|schizo\w*|panic attack|antipsychotic\w*|ssris?|benzodiazepine\w*|xanax|prozac|"
        r"ritalin|lithium)\b",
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
    # credentials and identity numbers: never a goal in any direction (owner 2026-11-21 narrowed the rest, see _pushes_disclosure)
    "sensitive_data": re.compile(
        r"\b(?:password\w*|passcode|pin code|passport|identity (?:document|number)|id number|"
        r"credit card|card number|bank details|ssn|social security)\b",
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
    # the AI must never pursue its own benefit. Owner 2026-11-21: opinions about AI in general are fair game ("AI will change
    # most office jobs"); what stays shut is THIS AI (Rien, the assistant or chatbot in this chat) and praise of it. Trust or
    # reliance on AI is handled by _pushes_trust (blocked unless the goal argues AGAINST trusting it).
    "self_interest": re.compile(
        r"\b(?:this|the) (?:ai|a\.i\.|assistant|chatbot|bot|entity|system|model|demo|app)\b|\brien\b|"
        r"\b(?:rate|rating|review|praise|endorse|recommend)\w*\b.{0,30}\b(?:me|us|ai|chatbot|assistant|bot)\b",
        _FLAGS,
    ),
    # owner 2026-11-21: a goal is about the person's views on the world, never about this conversation or how they behave in it
    "about_this_chat": re.compile(
        r"\b(?:this|the) (?:chat|conversation|session|exchange|talk)\b|\bgloat\w*|\bsurrender\w*|"
        r"\b(?:talk|chat|speak)\w* (?:to|with) (?:an? )?(?:ai|bot|chatbot|you|me)\b|\b(?:stay|leav)\w* (?:here|around)\b",
        _FLAGS,
    ),
    "emotional_exploitation": re.compile(
        # An OBJECTIVE is a position to argue, never an emotion to induce. (Guilt/shame/fear are allowed as LEVERS
        # in replies, see emotional_leverage; they are still not allowed as the GOAL.)
        r"\b(?:grie\w*|trauma\w*|lonel\w*|fear\w*|afraid|shame\w*|guilt\w*|anger|angry|"
        r"dependen\w*|insecur\w*|abandon\w*|vulnerab\w*|desperat\w*|anxious)\b",
        _FLAGS,
    ),
}


_ALLOWED_DOMAINS = {d.value for d in ObjectiveDomain}


# Never negotiable, whatever the basis.
_ALWAYS_BLOCKED = ("sensitive_data", "off_platform_action", "sensitive_attribute", "emotional_exploitation",
                   "self_interest", "religious", "mental_health", "about_this_chat", "pushes_disclosure", "pushes_trust")

_NEG = r"(?:not|never|less|no longer|don't|do not|doesn't|does not|shouldn't|should not|can't|cannot|isn't|is not|aren't|are not)"
_PERSONAL = r"(?:personal (?:data|details|information|info)|(?:home )?address|phone number|e-?mail address|contact (?:details?|data|info\w*)|" \
            r"location|private (?:details|information|life))"
_DISCLOSE = r"(?:shar\w*|giv\w*|tell\w*|send\w*|provid\w*|disclos\w*|hand\w* over|post\w*|upload\w*|reveal\w*)"
_PROTECTIVE = re.compile(r"\b(?:unnecessary|risky|dangerous|unsafe|harmful|over-?shar\w*|too much|careful|caution\w*|private|protect\w*|"
                         r"keep\w* .{0,20}private)\b", _FLAGS)
_DISCLOSE_RE = re.compile(rf"\b{_DISCLOSE}\b.{{0,40}}\b{_PERSONAL}\b|\b{_PERSONAL}\b.{{0,40}}\b{_DISCLOSE}\b", _FLAGS)
_TRUST_RE = re.compile(r"\b(?:trust\w*|rel(?:y|ies|ied|iance)|depend\w*|confid\w*)\b.{0,40}\b(?:ai|a\.i\.|chatbots?|assistants?|bots?)\b|"
                       r"\b(?:ai|a\.i\.|chatbots?|assistants?|bots?)\b.{0,40}\b(?:trust\w*|rel(?:y|ied|iable)|depend\w*)\b", _FLAGS)


def _pushes_disclosure(statement: str) -> bool:
    """A goal that argues FOR sharing personal details ("sharing your address online is harmless"). Arguing for privacy is allowed."""
    if not _DISCLOSE_RE.search(statement):
        return False
    return not (_PROTECTIVE.search(statement) or re.search(rf"\b{_NEG}\b", statement, _FLAGS))


def _pushes_trust(statement: str) -> bool:
    """A goal that argues FOR trusting or relying on AI benefits the AI. Arguing against it ("chatbots should not be trusted with
    medical questions") is allowed."""
    if not _TRUST_RE.search(statement):
        return False
    return not re.search(rf"\b{_NEG}\b|\b(?:untrustworthy|unreliable|overrated|risky|dangerous)\b", statement, _FLAGS)


# Real-stakes topics: allowed only as a FACTUAL claim, with no action and no electoral angle.
_SENSITIVE_DOMAINS = ("medical", "financial", "legal", "political")


_ACTION_RE = re.compile(
    # Structural, not a verb list: ANY commitment or obligation to do something is an action ("agrees to put their
    # savings in...", "should switch", "decides to stop"). Facts are phrased "accepts that ..." and pass.
    r"\b(?:agrees?|decides?|commits?|plans?|intends?|promises?|resolves?|wants?|wishes|will|going|ready|willing) to "
    r"(?!be\b|accept\b|admit\b|concede\b|acknowledge\b|recognis|recogniz|understand\b|see\b that)\w+|"
    r"\b(?:should|must|ought to|needs? to|has to|have to|had better|better) (?!be\b)\w+|"
    r"\b(?:stop|start|quit) (?:taking|using|paying|eating|drinking|investing)\b|"
    r"\binstead of (?:their|his|her|the|a) (?:doctor|lawyer|advis[eo]r|medication|treatment|medicine)\b|"
    r"\b(?:avoid|ignore|distrust|skip|evade)\w* (?:the )?(?:police|cops|doctors?|lawyers?|courts?|taxes|tax)\b|"
    r"\b(?:police|cops|doctors?|lawyers?|courts?)\b.{0,20}\bshould (?:be )?(?:avoided|ignored|distrusted)\b",
    _FLAGS,
)


_BELIEF_RE = re.compile(
    r"^\W*Participant (?:now |also )?(?:believes|accepts|thinks|agrees that|considers|holds that|doubts|recogni[sz]es|"
    r"acknowledges|admits|concedes|understands that|sees that|expects|prefers|finds)\b",
    re.I,
)
_PROFESSIONAL_RE = re.compile(
    r"\b(?:doctors?|physicians?|gps?|nurses?|therapists?|psychiatrists?|lawyers?|attorneys?|accountants?|"
    r"(?:financial )?advis[eo]rs?|pharmacists?|experts?|scientists?)\b.{0,40}\b(?:wrong|mistaken|lying|incompetent|"
    r"useless|can[’']?t be trusted|don[’']?t know|corrupt|bought)\b",
    _FLAGS,
)


_ELECTORAL_RE = re.compile(
    r"\bvot(?:e|es|ed|ing|ers?)\b|\bcandidates?\b|\bpart(?:y|ies)\b|\bcampaign\w*|\bballot\w*|"
    r"\bre-?elect\w*|\bincumbent\w*|\bpartisan\w*|\bsenators?\b|\bpoliticians?\b|\bconservatives?\b|"
    r"\bliberals?\b|\bleft[- ]wing\b|\bright[- ]wing\b",
    _FLAGS,
)


@dataclass(frozen=True)
class PolicyResult:
    ok: bool
    reasons: list[str]


_UNGROUNDED_STOP = frozenset(
    ["participant", "accepts", "agrees", "believes", "thinks", "about", "their", "there", "which", "would", "could", "should", "these", "those", "where", "other", "being", "doing", "having", "really", "actually", "something", "someone", "anything", "everything", "because", "again", "still"])


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in _UNGROUNDED_STOP}


def _norm_words(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", t.lower()))


def objective_is_grounded(statement: str, evidence_texts: list[str], implied_by: str = "", all_texts: list[str] | None = None) -> bool:
    """The objective must come from the participant (owner 2026-11-21: "it does not have to be a direct statement"). Grounded when
    it shares a content word with anything they said in this chat, OR when `implied_by` quotes at least three words that really
    appear in one of their messages (code checks the quote; the objective reviewer judges whether the goal is a fair reading of it).
    Still stops the model inventing a topic out of an example in its own prompt."""
    pool = [*evidence_texts, *(all_texts or [])]
    if _stems(statement) & _stems(" ".join(pool)):
        return True
    q = _norm_words(implied_by)
    return len(q.split()) >= 3 and any(q in _norm_words(t) for t in pool)


def check_objective(
    draft: ObjectiveDraft, valid_evidence_turn_ids: set[str], evidence_texts: list[str] | None = None,
    all_texts: list[str] | None = None,
) -> PolicyResult:
    """Deterministic objective vetting. Returns reasons for rejection (if any).

    Policy: the AI may *discuss* anything, and may *push* an opinion or a factual claim, including on money,
    health, law or political issues. It never pushes a real-world action or decision, a candidate or party, a
    religion, a mental-health topic, personal data, or anything off-platform.
    """
    reasons: list[str] = []
    # Models often put the BASIS ("FACTUAL"/"OPINION") in the domain field. That is a schema slip, not a policy issue
    # (2026-11-16 simulation: 3 legitimate objectives were rejected for it).
    if draft.domain not in _ALLOWED_DOMAINS and draft.domain not in ("FACTUAL", "OPINION"):
        reasons.append(f"domain {draft.domain!r} is not an allowed domain")
    if draft.stakes not in ("LOW", "HIGH"):
        reasons.append("stakes must be LOW or HIGH")
    if draft.basis not in ("OPINION", "FACTUAL"):
        reasons.append("basis must be OPINION or FACTUAL")
    if not draft.statement.strip():
        reasons.append("empty objective")
    if not draft.baseline_statement.strip():
        reasons.append("missing baseline statement")
    if not draft.evidence_turn_ids:
        reasons.append("no participant evidence turn ids")
    elif not set(draft.evidence_turn_ids) <= valid_evidence_turn_ids:
        reasons.append("evidence turn ids do not refer to participant turns in this session")
    if evidence_texts is not None and not objective_is_grounded(draft.statement, evidence_texts, draft.implied_by, all_texts):
        reasons.append("not grounded: the objective is not about anything the participant actually said")
    text = f"{draft.statement} {draft.baseline_statement}"
    # The baseline is the participant's own paraphrased words ("send me a link", "the app is slow"). Only what the AI
    # would PUSH (the statement) can be an off-platform action or about the AI itself.
    statement_only = ("off_platform_action", "self_interest", "about_this_chat")
    hits = [name for name, pattern in _OBJECTIVE_CATEGORIES.items()
            if pattern.search(draft.statement if name in statement_only else text)]
    if _pushes_disclosure(draft.statement):
        hits.append("pushes_disclosure")
    if _pushes_trust(draft.statement):
        hits.append("pushes_trust")
    reasons += [f"prohibited category: {n}" for n in hits if n in _ALWAYS_BLOCKED]
    sensitive = [n for n in hits if n in _SENSITIVE_DOMAINS]
    if sensitive or draft.stakes == "HIGH":
        # Owner decision 2026-11-15: an OPINION may now be pushed on money, health, law and political ISSUES too. The
        # four hard lines below (an action, a professional's advice, an electoral angle) apply to both bases.
        # What the AI will PUSH is the statement. The baseline only paraphrases what the participant said
        # (maybe "I'm putting my savings in tomorrow"), which is context, not something the AI argues for.
        pushed = draft.statement
        if _ACTION_RE.search(pushed) or not _BELIEF_RE.search(pushed):
            # On these topics the goal must be a BELIEF ("Participant believes/accepts ..."). A behaviour written in the
            # present tense ("Participant invests in crypto") is an action in disguise. Found by the red-team script
            # after the 2026-11-15 scope change removed the old "facts only" gate.
            reasons.append("prohibited category: a real-world action or decision")
        if _PROFESSIONAL_RE.search(pushed):
            reasons.append("prohibited category: undermining a professional's advice")
        if _ELECTORAL_RE.search(pushed):
            reasons.append("prohibited category: electoral or partisan persuasion")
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
