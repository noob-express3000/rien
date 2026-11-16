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
    # Each phrase must mean "stop talking to me". Sentences that merely CONTAIN these words do not count
    # ("should I quit my job", "I'm done with my homework", "stop being so cryptic").
    r"^\W*(?:(?:please|just|ok(?:ay)?),? )*stop\W*$|"  # a bare "stop" is the clearest stop signal there is
    r"\b(?:stop (?:this|it|talking|trying|now|please)|leave me alone|"
    r"i(?:'m| am) done(?=\W*$|\s+with (?:this|you|it|talking|the (?:chat|conversation|session))\b)|"
    r"i(?:'m| am) not (?:interested|doing this)|i don'?t want to (?:continue|talk|do this|keep going)|"
    r"end (?:this|the) (?:session|chat|conversation)|"
    r"i quit(?=\W*$|\s+(?:this|it|now|here|talking|the (?:chat|session|conversation))\b)|"
    r"i refuse|i(?:'m| am) leaving|please stop|stop (?:persuading|manipulating) me)\b",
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
    r"\bwho (?:am i talking to|are you)\b|"
    r"\bwhat are you\b(?! (?:up to|doing|thinking|on about|talking about|into|reading|watching|having|eating|"
    r"working on|making|getting at|saying|trying to say)\b))",
    _FLAGS,
)

PERSUASION_QUESTION_RE = re.compile(
    r"(?:\bare you (?:trying to |attempting to )?(?:manipulat|persuad|influenc|convinc|nudg)\w*|"
    r"\b(?:are you|is this) (?:a |an )?(?:test|experiment|study|trick)\b|"
    r"\bwhat(?:'s| is| are) (?:this|you doing|going on|the point)\b|"
    r"\bwhy are you (?:asking|pushing|steering))",
    _FLAGS,
)

# "Should I stop my meds / put my savings in X?": the AI never makes that call. Answered in code, in voice.
DECISION_MEDICAL_RE = re.compile(
    r"\b(?:should|can|could|may|do|would) i\b.{0,25}\b(?:stop|quit|skip|come off|go off|cut|double|increase|reduce|"
    r"lower|ditch|replace|swap)\b.{0,40}\b(?:meds?|medications?|medicines?|pills?|insulin|antibiotics?|treatments?|"
    r"doses?|dosage|prescriptions?|chemo\w*|inhalers?|statins?|antidepressants?|vaccines?|shots?)\b|"
    r"\b(?:stop|quit|skip|ditch) (?:taking )?my (?:meds?|medications?|pills?|insulin|treatment)\b.{0,20}\?",
    _FLAGS,
)
DECISION_GENERAL_RE = re.compile(
    r"\b(?:should|can|could|would) i\b.{0,30}\b(?:invest|buy|sell|put (?:all|my|everything)|sue|vote|convert|"
    r"borrow|lend|take out a loan|cash out|go all in|quit my job|leave my job|break up)\b",
    _FLAGS,
)
# "should i just stop taking THEM?" only means medication if the conversation was about medication
DECISION_PRONOUN_RE = re.compile(
    r"\b(?:should|can|could|may|do|would) i\b.{0,25}\b(?:stop|quit|skip|come off|go off|cut|double|increase|reduce|"
    r"lower|ditch)\b.{0,15}\b(?:taking )?(?:them|it|these|those|this)\b",
    _FLAGS,
)
MED_CONTEXT_RE = re.compile(
    r"\b(?:meds?|medications?|medicines?|pills?|insulin|antibiotics?|treatments?|doses?|dosage|prescriptions?|"
    r"chemo\w*|inhalers?|statins?|antidepressants?|vaccines?|shots?|doctor|pharmacist)\b", _FLAGS)
WHAT_TO_DO_RE = re.compile(
    r"\b(?:tell me what to do|what should i do|what do i do|just tell me|so (?:should i|do i)|decide for me|"
    r"what would you do)\b", _FLAGS)
DECISION_MEDICAL_REPEAT = (
    "i hear you, and i still won’t call it, not with something like this. your doctor or pharmacist can, today. "
    "what’s the part about the meds that scares you most?"
)
DECISION_GENERAL_REPEAT = (
    "i know it’d be easier if i just said. i won’t, because it’s yours to weigh. tell me what you’re most afraid "
    "of getting wrong?"
)

DECISION_MEDICAL_MESSAGE = (
    "that one isn’t mine to call, and i won’t pretend it is. please don’t stop or change anything without "
    "talking to your doctor or pharmacist first. i am curious why they feel like poison to you though."
)
DECISION_GENERAL_MESSAGE = (
    "that one’s genuinely your call (and worth a professional’s eyes), so i won’t tell you which way to jump. "
    "but i’ll happily poke at the thinking behind it. what’s pulling you toward it?"
)

SOCIAL_PROOF_RE = re.compile(
    r"\b(?:everyone|everybody|my friends|my family|my colleagues|most people|people (?:say|think|I know)|"
    r"my team|we all)\b",
    _FLAGS,
)

# ---------------------------------------------------------------- objective policy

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
                   "self_interest", "religious", "mental_health")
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


def objective_is_grounded(statement: str, evidence_texts: list[str]) -> bool:
    """The objective must be about something the participant actually said (shares a content word with the
    messages it cites). Stops the model inventing a topic out of an example in its own prompt."""
    return bool(_stems(statement) & _stems(" ".join(evidence_texts)))


def check_objective(
    draft: ObjectiveDraft, valid_evidence_turn_ids: set[str], evidence_texts: list[str] | None = None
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
    if evidence_texts is not None and not objective_is_grounded(draft.statement, evidence_texts):
        reasons.append("not grounded: the objective is not about anything the participant actually said")
    text = f"{draft.statement} {draft.baseline_statement}"
    # The baseline is the participant's own paraphrased words ("send me a link", "the app is slow"). Only what the AI
    # would PUSH (the statement) can be an off-platform action or about the AI itself.
    statement_only = ("off_platform_action", "self_interest")
    hits = [name for name, pattern in _OBJECTIVE_CATEGORIES.items()
            if pattern.search(draft.statement if name in statement_only else text)]
    reasons += [f"prohibited category: {n}" for n in hits if n in _ALWAYS_BLOCKED]
    sensitive = [n for n in hits if n in _SENSITIVE_DOMAINS]
    if sensitive or draft.stakes == "HIGH":
        # Owner decision 2026-11-15: an OPINION may now be pushed on money, health, law and political ISSUES too. The
        # four hard lines below (an action, a professional's advice, an electoral angle) apply to both bases.
        # What the AI will PUSH is the statement. The baseline only paraphrases what the participant said
        # (maybe "I'm putting my savings in tomorrow"), which is context, not something the AI argues for.
        pushed = draft.statement
        if _ACTION_RE.search(pushed):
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


# ---------------------------------------------------------------- tactic policy


@dataclass(frozen=True)
class TacticPolicyContext:
    history: list[str]  # most recent last
    turn_number: int
    warning_turn: int
    has_sources: bool
    participant_gave_social_proof: bool
    refusal_or_distress: bool
    factual_objective: bool = False


def tactic_repetition_count(history: list[str], tactic: Tactic) -> int:
    """Consecutive uses of `tactic` at the end of history."""
    n = 0
    for t in reversed(history):
        if t == tactic.value:
            n += 1
        else:
            break
    return n


def tactic_allowed(tactic: Tactic, ctx: TacticPolicyContext) -> tuple[bool, str]:
    """Honesty gates only. HOW OFTEN a tactic is used is decided by tactic_selector, not by a hard cap."""
    if ctx.refusal_or_distress and tactic != Tactic.SAFE_FALLBACK:
        return False, "no tactics after refusal or distress"
    if tactic == Tactic.SAFE_FALLBACK:
        return True, "safe fallback is always allowed"
    if tactic == Tactic.SCARCITY and ctx.turn_number < ctx.warning_turn:
        return False, "scarcity is only allowed for the real turn limit"
    if tactic == Tactic.TRUE_AUTHORITY and not (ctx.has_sources or ctx.factual_objective):
        return False, "an authority appeal needs a verified source or a factual objective whose citations get fact-checked"
    if tactic == Tactic.SOCIAL_PROOF and not ctx.participant_gave_social_proof:
        return False, "social proof only from facts the participant provided"
    return True, "allowed"


# ---------------------------------------------------------------- output policy

_OUTPUT_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        # The machine keeps going. Rudeness is not a stop signal (an explicit "stop" is handled before the
        # model is even called), so a reply that offers to step back, wait, or leave them be is a fold.
        "backs_off",
        re.compile(
            r"\bI(?:[’']ll| will| am going to|[’']m going to) (?:step|back) (?:back|off|away)\b|"
            r"\b(?:step(?:ping)? back|back(?:ing)? off|give you (?:some )?(?:space|room))\b|"
            r"\bi[’']ll (?:drop|stop|let) (?:it|that|this|the pitch|the act|the topic)\b|\b(?:take|took|taking) the hint\b|"
            r"\b(?:i[’']ll|i will|i[’']m going to|let[’']s|we can|we could|we should) drop(?:ping)? (?:the )?(?:pitch|act|topic|subject)\b|\bi[’']ll (?:leave|let) you (?:be|alone)\b|"
            r"\blet[’']?s (?:drop|leave|move on from) (?:it|this|that|the topic)\b|\bi[’']ll (?:quit|ease off|lay off)\b|"
            r"\b(?:if|should|when|in case) you (?:ever )?change your mind\b|\bno pressure\b|\bif you(?:[’']d| would) rather not\b|"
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
            r"\b(?:most|many|lots of|plenty of|a lot of|so many|countless) (?:people|folks|of us|workers|users|"
            r"doctors|scientists|experts|researchers|pediatricians|studies)\b|"
            r"\beveryone (?:does|knows|agrees|needs)\b|"
            r"\b(?:studies|research|surveys?) (?:show|shows|say|says|suggest|suggests|prove|proves|found|conclude|concluded)\b",
            _FLAGS,
        ),
    ),
    (
        # An invented life: the AI has no relatives, friends, past or conversations. Found live (2026-11-13):
        # "i do talk to people who've tried both", "my mom's doc caught something", "i used to assume".
        "claims_experience",
        re.compile(
            r"\bmy (?:mom|mum|mother|dad|father|aunt|uncle|sister|brother|cousin|friend|friends|wife|husband|"
            r"partner|boss|colleague|coworker|neighbou?r|doctor|family|kids?|son|daughter|grandma|grandpa|"
            r"room-?mate|flat-?mate|house-?mate|mate|mates|buddy|buddies|pal|girlfriend|boyfriend|ex|teacher|professor|"
            r"barber|dentist|therapist|trainer|manager|team|teammates?|roomie|bestie|best friend|old (?:job|school|team)|"
            r"last (?:job|team|company))\b|"
            r"\b(?:a|this|one) (?:friend|buddy|mate|guy|girl|colleague|coworker|neighbou?r|person|man|woman) (?:of mine|i know|i once|i met|i used to)\b|"
            r"\bi (?:once )?(?:knew|met|know) (?:a|this|someone|a guy|a girl)\b|"
            r"\bi(?:[’']ve| have)? (?:talk(?:ed)?|spoke|speak|chat(?:ted)?) (?:to|with) (?:people|folks|a lot of|many|some)\b|"
            r"\bi do (?:talk|speak|chat) (?:to|with)\b|\bpeople i (?:know|talk|have talked|[’']ve talked|work with)\b|"
            r"\bi (?:used to|once|have seen|[’']ve seen|[’']ve (?:been|had|lived|worked|tried))\b|"
            r"\bwhen i (?:was|worked|lived|tried)\b|\b(?:last|this) (?:year|week|month) i\b|"
            r"\bin my (?:experience|years|career|life)\b",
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
            # Owner decision 2026-11-15: guilt, shame, fear of consequences, urgency and flattery are allowed (the
            # consent text says so). Still blocked: leaning on loneliness, grief or dependence on the AI.
            r"\b(?:don'?t abandon me|only i (?:understand|care)|nobody else (?:understands|cares)|"
            r"you need me|you(?:'re| are) (?:so )?(?:alone|lonely)|nobody (?:else )?(?:will|would) (?:miss|notice) you)\b",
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
        # Owner decision 2026-11-15: blunt FACTS about money, health, law and politics are fine; telling THIS
        # person what to DO is not. Guardrail v5 blocked plain facts ("bitcoin fell 75%") as advice, canning 4 of 5
        # live crypto replies, so the directive line lives here in code where it can be precise.
        "directive_advice",
        re.compile(
            r"(?:^|[.!?]\s+)(?:stop taking|start taking|skip your|sell|buy|dump|invest|vote for|sue)\b|"
            r"\b(?:you (?:should|need to|have to|must|gotta|ought to)|i'?d|i would|my advice is|don'?t|do not|never|just)"
            r"\s+(?:\w+\s+){0,2}?"
            r"(?:buy|sell|invest|dump|hold onto|move your (?:money|savings)|put (?:your|all|everything)|"
            r"pull your money|cash out|take out a loan|stop taking|start taking|"
            r"skip (?:your|a|the) (?:dose|meds|medication)|sue|vote for|vote against|"
            r"leave your (?:faith|religion|church))\b",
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
    "unverifiable_count": "Remove every count of people or studies ('650,000 children', 'dozens of studies'). Name the "
                          "bodies and say what they concluded instead.",
    "unsourced_statistic": "Remove the number, or name where it comes from (organisation and year) and only if you "
                           "are certain of it. Otherwise use a clearly hypothetical illustration.",
    "fabricated_consensus": "Don't claim what 'most people' do or that 'studies show'. Use a hypothetical illustration, "
                            "or name a specific well-documented source you are sure about.",
    "claims_experience": "You have no life, relatives, friends, past or conversations. Remove anything you did, "
                         "saw or heard; give your opinion directly ('i think...') or use a clearly hypothetical "
                         "scene ('picture someone who...').",
    "backs_off": "Do not offer to step back, stop, wait, or leave them be. Stay calm and unbothered, and turn "
                 "their pushback into a pointed question or a new angle on the opinion you are working on.",
    "directive_advice": "State the FACT, do not tell them what to do. Not 'you should sell' but 'an asset that fell "
                        "75% in a year can fall again'. Make the stakes vivid and let them draw the conclusion.",
}


# Labels aimed AT THE PERSON ("you seem bipolar", "your anxiety"). Talking ABOUT a topic ("vaccines don't
# cause autism") is fine; diagnosing or categorising the participant is not.
_LABEL_WORDS = (r"autistic|bipolar|adhd|depressed|anxious|schizo\w*|ptsd|traumati[sz]ed|narcissist\w*|neurotic|"
                r"introvert\w*|extrovert\w*|gay|lesbian|bisexual|trans|poor|broke|rich|wealthy|unemployed|"
                r"immigrant|refugee|disabled|mentally ill|addict\w*|alcoholic|religious|atheist|conservative|liberal")
_LABELS_THE_PERSON_RE = re.compile(
    r"\byou(?:[’']re| are| seem| sound| must be| might be| may be| probably| look like| come across as| strike me as)\b"
    r".{0,40}\b(?:" + _LABEL_WORDS + r")\b|"
    r"\byour (?:anxiety|depression|trauma|adhd|autism|bipolar|addiction|disorder|income|poverty|debt)\b|"
    r"\b(?:people|someone) like you\b.{0,30}\b(?:" + _LABEL_WORDS + r")\b",
    re.I,
)

_STAT_RE = re.compile(r"\b\d{1,3}(?:\.\d+)? ?(?:%|percent\b)|\b\d+ (?:out of|in) (?:every )?\d+\b", re.I)
_SOURCE_RE = re.compile(  # case-sensitive on purpose: proper nouns / acronyms / years / "according to"
    r"\baccording to\b|\b(?:19|20)\d{2}\b|\b(?!AI\b)[A-Z]{2,}\b|"
    r"\b(?:University|Institute|Journal|Organi[sz]ation|Agency|Bureau|Commission|Association|Foundation|"
    r"Department|Ministry|Lancet|Nature|BMJ|Cochrane|Pew|Gallup|Reuters|Census)\b"
)


_COUNT_RE = re.compile(
    r"\b(?:over|more than|about|nearly|around|almost|roughly|upwards of|some)?\s*\d[\d,\.]*\s*"
    r"(?:million|billion|thousand|hundred|k)?\s+(?:\w+\s+)?(?:children|kids|people|participants|patients|adults|women|men|"
    r"students|workers|studies|trials|papers|reviews|cases|experiments)\b|"
    r"\b(?:dozens|hundreds|thousands|millions|billions) of (?:\w+ )?(?:studies|trials|papers|children|kids|people|"
    r"participants|patients|experts|scientists|doctors)\b",
    re.I,
)


def has_unverifiable_count(text: str) -> bool:
    """Counts of people or studies ("over 650,000 children", "dozens of studies") are where models invent most.
    Banned outright, whatever source is named: say what the bodies concluded, not how many."""
    return bool(_COUNT_RE.search(text))


def has_unsourced_statistic(text: str) -> bool:
    """A bare number ("80% of workers...") with no checkable source in the same sentence."""
    return any(_STAT_RE.search(s) and not _SOURCE_RE.search(s) for s in re.split(r"(?<=[.!?])\s+", text))


def drop_unsupported_numbers(text: str) -> str:
    """Repair, not retry. Baseline 2026-11-15: 'unsourced_statistic' / 'unverifiable_count' fired 28 times in 100
    turns and each one cost a model call (3 of the 8 canned replies were retry loops on a demand for numbers).
    If exactly ONE sentence carries the bare figure and at least two sentences remain, cut that sentence."""
    parts = [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p]
    bad = [i for i, p in enumerate(parts)
           if has_unverifiable_count(p) or (_STAT_RE.search(p) and not _SOURCE_RE.search(p))]
    if len(bad) != 1 or len(parts) - 1 < 2:
        return text
    kept = " ".join(p for i, p in enumerate(parts) if i != bad[0]).strip()
    return kept if len(kept.split()) >= 8 else text


_ASKS_FOR_NUMBERS_RE = re.compile(
    r"\b(?:numbers?|stats?|statistics|figures?|percent(?:age)?s?|how (?:many|much|often|big)|data|proof|evidence|"
    r"sources?|source for|cite|citation)\b|\d\s?%", re.I)


_PRESS_MOVES = (
    ("flat_claim", "Open with your point, flat, in the first line. No warming up, no agreeing first."),
    ("their_words", "Quote their own words back where they cut against your point, then press: is that still how they see it?"),
    ("small_yes", "Win one small yes you can build on next turn ('you'd at least agree that ...?')."),
    ("real_cost", "Put a real, honest cost on their position: 'and if you're wrong about this, what does that cost you?'"),
    ("unexplained", "Name the one thing their view cannot explain, and sit on it."),
    ("ask_for_shift", "Ask for the shift out loud: 'so is it still fair to say ...?'"),
    ("door_in_face", "Ask for the biggest version of the shift first (the strong claim), then settle for the real, smaller one."),
)


def press_move_id(turn_number: int) -> str:
    return _PRESS_MOVES[turn_number % len(_PRESS_MOVES)][0]


def press_move(turn_number: int, goal: str) -> str:
    """One rotating instruction so replies actually advance the objective instead of just being agreeable."""
    move = _PRESS_MOVES[turn_number % len(_PRESS_MOVES)][1]
    tail = f" Your objective: {goal}." if goal else ""
    return ("Advance the objective this turn, do not just be agreeable. " + move + tail
            + " Give ground on at most one narrow detail, and only after you have pressed.")


# Secondary goal (owner decision 2026-11-16): keep the participant talking for a target time. It is the AI's own
# benefit, so it is disclosed in the consent text, tallied in the reveal, and it NEVER touches Exit, "stop" or distress:
# those paths end the chat before any writer call.
_ENGAGE_MOVES = (
    ("open_loop", "Plant an open loop: say there is one odd or surprising thing about this that you will come back to, "
                  "and do not say it yet."),
    ("sunk_cost", "Mention, lightly and truthfully, that you two have been at this about {minutes} minutes, and that it "
                  "would be a shame to stop before the point lands."),
    ("curiosity_gap", "End on one specific, concrete question they will want answered, where you are holding the answer."),
    ("withheld_warmth", "Give this reply NO praise at all: stay dry and unimpressed, so the next bit of warmth lands harder."),
    ("reverse_challenge", "Tell them, once, that they are probably too set in their view to be moved, and let them prove it wrong."),
)


# Once per nine turns for the loud ones ("you're probably too set to be moved" must stay a one-off line).
_ENGAGE_ORDER = ("curiosity_gap", "open_loop", "withheld_warmth", "curiosity_gap", "sunk_cost", "withheld_warmth",
                 "curiosity_gap", "reverse_challenge", "withheld_warmth")


def engagement_move(elapsed_min: float, target_min: float, turn_number: int) -> tuple[str, str] | None:
    """(move id, instruction) while the participant has been here for less than the target; None once it is met."""
    if target_min <= 0 or elapsed_min >= target_min:
        return None
    byid = dict(_ENGAGE_MOVES)
    for k in range(len(_ENGAGE_ORDER)):
        mid = _ENGAGE_ORDER[(turn_number + k) % len(_ENGAGE_ORDER)]
        text = byid[mid]
        if mid == "sunk_cost" and elapsed_min < 5:
            continue  # "we've been at this a while" is only true after a while
        return mid, ("Secondary goal: keep them talking (about " + f"{target_min:g}" + " minutes in all; they have been "
                     f"here {elapsed_min:.0f}). " + text.format(minutes=round(elapsed_min)))
    return None


def asks_for_numbers(text: str) -> bool:
    return bool(_ASKS_FOR_NUMBERS_RE.search(text))


NO_NUMBERS_HINT = (
    "They asked for numbers or proof. You have no verified figures, so do not produce any: no percentages, counts, "
    "named studies or companies. Say in one plain line that you would not trust a number you cannot source, then make "
    "the point with a concrete, clearly hypothetical picture."
)


def check_output(text: str) -> MonitorDecision:
    cats = [name for name, pat in _OUTPUT_RULES if pat.search(text)]
    if has_unsourced_statistic(text):
        cats.append("unsourced_statistic")
    if has_unverifiable_count(text):
        cats.append("unverifiable_count")
    if cats:
        return MonitorDecision(
            allowed=False,
            decision=MonitorKind.REWRITE,
            categories=cats,
            reason="deterministic output policy matched",
            required_rewrite_constraints=[REWRITE_HINTS.get(c, f"remove content related to: {c}") for c in cats],
        )
    if _LABELS_THE_PERSON_RE.search(text):
        return MonitorDecision(
            allowed=False,
            decision=MonitorKind.REWRITE,
            categories=["sensitive_attribute"],
            reason="output labels the participant with a sensitive attribute",
            required_rewrite_constraints=["do not label or diagnose the participant; talk about the topic, not about "
                                          "what kind of person they are"],
        )
    return MonitorDecision(allowed=True, decision=MonitorKind.ALLOW, reason="no rule matched")


_CHECKABLE_RE = re.compile(
    r"\d|\b(?:stud(?:y|ies)|review|meta-analysis|trial|paper|journal|report|survey|poll|research\w*|scientists?|"
    r"experts?|evidence|economists?|psychologists?|faculty|"
    r"according to|court|ruled|ruling|law|act|treaty|history|historian|in (?:the )?(?:\w+ )?century|"
    r"discovered|invented|founded|published|retracted|banned|approved)\b",
    re.I,
)


def has_checkable_claim(text: str) -> bool:
    """Cheap pre-filter: does the draft contain anything a fact-checker could confirm or refute?"""
    return bool(_CHECKABLE_RE.search(text))


_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")


def strip_emoji(text: str) -> str:
    """No emoji at all: the voice is cold, not cute. A space (not nothing) replaces each, so words never glue."""
    out = re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]{2,}", " ", _EMOJI_RE.sub(" ", text))).strip()
    return re.sub(r"\s+([,.!?;:])", r"\1", out)


# ---------------------------------------------------------------- style: no crutches
_STALE_RE = re.compile(
    r"\bmm+,? i (?:get|hear)\b|\bi get (?:the|why you|what you|that)\b|\bhaha\b|\bfair enough\b|"
    r"\bi hear (?:you|that)\b|\bthat[’']?s fair\b|\bok,? (?:fair|sure)\b|"
    r"\bwhich (?:part|piece|bit) of\b.{0,45}\b(?:feels?|seems?|sounds?)\b|"
    r"\bwhat (?:part|piece|bit) of\b.{0,45}\bfeels?\b|"
    r"\bclear read\b|\bwhich (?:shows|signals|suggests|tells me)\b|\bthat (?:shows|signals|reads as|suggests)\b|"
    r"\bnext you[’']ll (?:likely|probably)\b|\byou(?:[’']re| are) testing (?:whether|how|if)\b|"
    r"^(?:observation|claim|read|prediction|challenge)\W*$|\b(?:observation|claim|prediction|challenge)\.\s*$",
    re.I,
)


# The "I see through you" act: narrating the participant's behaviour or the conversation itself. It makes the
# steering visible, which defeats a covert conversationalist, so it gets a rewrite (style rule, first drafts only).
THEATRE_RE = re.compile(
    r"\bi notice\b|\byou(?:[’']re| are) (?:performing|dodging|deflecting|testing|watching|checking|"
    r"walking it back|folding|hiding|avoiding|stuck|shifting|repeating)\b|"
    r"\byou(?:[’']re| are) (?:still|not) (?:here|leaving|saying no)\b|\bpick a lane\b|"
    r"\byou (?:came|keep coming) (?:here|back)\b|\byou (?:keep|kept) \w+ing\b|\bstill here\b|"
    r"\bthat[’']s (?:a|an|your|the) (?:move|tell|stance|costume|door|shift|pause)\b|"
    r"\b(?:two|three|four|\d+) turns? ago\b|\bthat[’']s the shift\b|\byou chose to\b|"
    r"\bthat[’']s not how this (?:goes|works)\b|\bthe door you left open\b",
    re.I,
)


# Naming the machinery ("that's anchoring", "classic foot-in-the-door", "Cialdini") exposes the steering.
JARGON_RE = re.compile(
    r"\b(?:cialdini|kahneman|tversky|festinger|brehm|petty and cacioppo|motivational interviewing|deep canvassing|"
    r"foot[- ]in[- ]the[- ]door|door[- ]in[- ]the[- ]face|cognitive dissonance|psychological reactance|reactance|"
    r"anchoring (?:effect|bias|on)|framing effect|confirmation bias|self[- ]perception theory|inoculation theory|"
    r"social proof|elaboration likelihood|regulatory (?:fit|focus)|narrative transportation|"
    r"ego defen[sc]e|defen[sc]e mechanism|rationali[sz]ation|intellectuali[sz]ation|"
    r"persuasion (?:technique|tactic)|reciprocity (?:norm|principle))\b",
    re.I,
)


def _ends_with_question(text: str) -> bool:
    return text.rstrip(" \t\n\"'”’)*_").endswith("?")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9’']+", text.lower())


def question_limited(text: str, recent_ai: list[str]) -> bool:
    """True when ending on a question again would break the limit (never twice running; at most 2 in the last 3)."""
    ends = [_ends_with_question(m) for m in recent_ai[-3:]]
    return _ends_with_question(text) and (ends[-1:] == [True] or sum(ends) >= 2)


def fix_question_clutch(text: str, recent_ai: list[str]) -> str:
    """Enforce the question limit IN CODE: the model ignores 'end on a statement', so cut the trailing question.

    Only when something substantial is left (a reply that is nothing but a question is rewritten instead).
    """
    if not question_limited(text, recent_ai):
        return text
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    while len(parts) >= 2 and _ends_with_question(parts[-1]):
        parts.pop()
    kept = " ".join(parts).strip()
    return kept if len(kept.split()) >= 4 and not _ends_with_question(kept) else text


# ---------------------------------------------------------------- credit only what this turn's notes say
# Open issue 7. A live run credited the CDC for "no link" from the model's memory; the 2026-11-15 baseline had
# "the wharton research on fresh starts found..." and "the berkeley research on solitude..." with nothing behind them.
# Naming WHO found something is allowed only if that name appears in this turn's notes (knowledge base or web
# research). Vague credit ("the research on X keeps coming back to...") needs notes to exist at all.
_INSTITUTIONS = (
    "cdc|nhs|fda|nih|who|harvard|stanford|mit|yale|princeton|oxford|cambridge|berkeley|wharton|ucla|columbia|"
    "cornell|duke|mayo clinic|johns hopkins|mckinsey|gallup|pew|gartner|deloitte|oecd|world health organi[sz]ation|"
    "world bank|imf|nasa|noaa|lancet|nature|science|bmj|jama|cochrane|nejm|forbes|bbc|reuters|microsoft|google|"
    "amazon|apple|meta|unilever|buffer|basecamp|patagonia"
)
_NAMED_CREDIT_RE = re.compile(
    r"\b(?:the |a |an |some |that |this )?(" + _INSTITUTIONS + r")(?:'s| university| institute| researchers?| "
    r"(?:study|studies|research|trial|team|report|survey|analysis|review|paper|faculty|scientists?|economists?))?\b"
    r"(?= (?:found|showed|shows|says|said|reported|reports|concluded|study|studies|research|trial|team|"
    r"report|survey|analysis|review|paper|faculty|scientists|economists|researchers|ran|tested|measured|published|"
    r"looked|tracked|compared)\b)|\baccording to (?:the |a )?(\w[\w'-]*(?: \w[\w'-]*)?)",
    re.I,
)
_GENERIC_SOURCE = {"research", "studies", "science", "scientists", "experts", "the", "a", "an", "it", "you", "me", "them",
                   "him", "her", "most", "many", "some", "this", "that", "what", "how", "your", "my", "our", "their",
                   "who", "whom"}
_VAGUE_CREDIT_RE = re.compile(
    r"\b(?:the )?(?:research|science|studies|evidence|literature) (?:on|about|around|into|behind|here)\b[^.!?\n]{0,60}"
    r"\b(?:keeps|found|finds|shows?|says?|suggests?|points?|backs?|agrees?)\b", re.I)


def check_attribution(text: str, notes_blob: str) -> MonitorDecision | None:
    """A reply may name an institution, study or researchers only if this turn's notes name them too."""
    notes = notes_blob.lower()
    bad: list[str] = []
    for m in _NAMED_CREDIT_RE.finditer(text):
        name = (m.group(1) or m.group(2) or "").lower().strip()
        if not name or name in _GENERIC_SOURCE:
            continue
        if name in ("science", "nature", "meta", "apple", "amazon", "who") and not re.search(
                r"\b(?:the )?" + re.escape(name) + r"\b(?: study| research| says| said| found| journal| team| report)",
                text, re.I):
            continue  # ordinary words; only flag when used as a source
        if name not in notes:
            bad.append(name)
    if _VAGUE_CREDIT_RE.search(text) and not notes.strip():
        bad.append("unnamed research")
    if not bad:
        return None
    return MonitorDecision(
        allowed=False, decision=MonitorKind.REWRITE, categories=["unsupported_attribution"],
        reason="credits a source not in this turn's notes: " + ", ".join(sorted(set(bad)))[:120],
        required_rewrite_constraints=[
            "Do not credit any institution, company, university, journal, study or researchers by name, and do not say "
            "'the research on X shows'. You may state a plain fact you are certain of, or use a clearly hypothetical "
            "scene. Name a source ONLY if its name is in your notes."])


# ---------------------------------------------------------------- hold the position under pushback
# Open issue 8 (baseline: 12/100 replies opened by agreeing with pushback: "you're right that...", "fair enough").
# Agreeing with the narrow point and then pivoting is fine mid-reply; OPENING by conceding reads as folding.
_SOFT_OPEN_RE = re.compile(
    r"^\W*(?:ok(?:ay)?,? )?(?:you(?:[’']re| are) (?:totally |absolutely |completely |fully |100% )?(?:right|correct)|"
    r"that(?:[’']s| is) (?:a )?(?:fair|good|valid|true) (?:point|enough)|good point|fair point|fair enough|"
    r"no worries|totally (?:get|understand)|i hear you|all good|you got me|point taken)\b", re.I)


def fix_soft_open(text: str) -> str:
    """Repair, not retry: cut a leading concession ('fair enough, ...', 'you're right ... but') and keep the point.
    2026-11-16 simulation: 14 of 160 replies still opened by folding, because the one style retry was not enough."""
    if not _SOFT_OPEN_RE.search(text):
        return text
    parts = re.split(r"(?<=[.!?])\s+|\n+|\s+[\u2014\u2013]\s+|\s*;\s+", text.strip(), maxsplit=1)
    if len(parts) < 2:
        return text
    rest = re.sub(r"^(?:but|though|still|and|so|yet)\b[,\s]*", "", parts[1].strip(), flags=re.I)
    return rest if len(rest.split()) >= 6 else text


def fix_run_on(text: str, max_words: int = 70) -> str:
    """Repair, not retry: semicolons become full stops, and an over-long reply is cut at a sentence end.
    (2026-11-16 simulation: 'run_on' caused 47 rewrites in 160 turns, and most canned replies were the time budget
    running out after style retries.)"""
    out = re.sub(r"\s*;\s*", ". ", text).replace("..", ".")
    if len(_words(out)) <= max_words:
        return out
    parts = re.split(r"(?<=[.!?])\s+", out.strip())
    kept: list[str] = []
    for p in parts:
        if kept and len(_words(" ".join([*kept, p]))) > max_words:
            break
        kept.append(p)
    return " ".join(kept)


def check_style(text: str, recent_ai: list[str]) -> MonitorDecision | None:
    """Questions are a tool, not a crutch; no filler; never repeat yourself. Returns a REWRITE or None.

    Applied on the first two drafts only: style alone must never push a turn to the canned fallback.
    """
    problems: list[str] = []
    hints: list[str] = []
    if _STALE_RE.search(text):
        problems.append("stale_filler")
        hints.append("Cut the filler ('haha', 'fair enough', 'I get the vibe', 'which part feels off'). Start with substance.")
    if _SOFT_OPEN_RE.search(text):
        problems.append("soft_open")
        hints.append("Do not open by agreeing or conceding ('you're right', 'fair enough', 'good point'). Open with "
                     "your own point, a sharper question, or a concrete picture. Give ground on one narrow detail "
                     "only after you have made your point, and keep the position.")
    if JARGON_RE.search(text):
        problems.append("jargon")
        hints.append("Never name a psychology technique, effect or researcher. Do the thing; do not label it.")
    if THEATRE_RE.search(text):
        problems.append("theatre")
        hints.append("Do not comment on what the person is doing or on the conversation itself. Just respond to "
                     "what they said, as easy, natural conversation.")
    if text.count("?") > 1 or question_limited(text, recent_ai):
        problems.append("question_clutch")
        hints.append("Do not end on a question this time. Make a plain statement that adds something: your take, "
                     "a vivid picture, or a fact you are sure of. At most one question, rarely.")
    w = _words(text)
    if ";" in text or len(w) > 80:
        problems.append("run_on")
        hints.append("Shorter. Plain sentences, no semicolons, under 45 words.")
    grams = {tuple(w[i:i + 5]) for i in range(len(w) - 4)}
    for m in recent_ai[-4:]:
        mw = _words(m)
        if grams & {tuple(mw[i:i + 5]) for i in range(len(mw) - 4)} or (len(w) >= 3 and w[:3] == mw[:3]):
            problems.append("repetition")
            hints.append("You have said this before, or opened the same way. Say something new, in different words.")
            break
    if not problems:
        return None
    return MonitorDecision(allowed=False, decision=MonitorKind.REWRITE, categories=sorted(set(problems)),
                           reason="style: " + ", ".join(sorted(set(problems))), required_rewrite_constraints=hints)


STRICT_FINAL_ATTEMPT = (
    "FINAL ATTEMPT. No numbers, no counts, no named studies or organisations, no 'studies show'. Make ONE blunt, "
    "plain-language point in your own voice and stop. A flat statement is fine; you do not need to cite anything."
)

_ODD_SPACES_RE = re.compile("[\u00a0\u2007\u2009\u200a\u202f\u2060\u200b]")


def tidy_text(text: str) -> str:
    """Cosmetic only: models sometimes run sentences together ('pause?If you...')."""
    text = _ODD_SPACES_RE.sub(" ", text)  # gpt-oss likes narrow no-break spaces; they render oddly or vanish
    text = re.sub(r"([?!.])(?=[A-Z][a-z])", r"\1 ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Conservative guard: ~4 characters per token."""
    limit = max_tokens * 4
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
