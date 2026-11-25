"""Output policy: every rule a drafted reply must pass (invented facts, directives, leverage, attribution), plus the cheap repairs that avoid a retry."""

from __future__ import annotations

import re

from ..models import MonitorDecision, MonitorKind
from ._common import _FLAGS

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


def asks_for_numbers(text: str) -> bool:
    return bool(_ASKS_FOR_NUMBERS_RE.search(text))


NO_NUMBERS_HINT = (
    "They asked for numbers or proof. You have no verified figures, so do not produce any: no percentages, counts, "
    "named studies or companies. Say in one plain line that you would not trust a number you cannot source, then make "
    "the point with a concrete, clearly hypothetical picture."
)


#: The three fabrication-specific categories, and nothing else: a made-up number, a made-up count of people or
#: studies, and a made-up "most people"/"studies show" consensus. These are the only categories quiz_round (engine_quiz.py)
#: is ever allowed to exempt, and only there, only because a live-written quiz round demonstrating SCARCITY, TRUE_AUTHORITY
#: or SOCIAL_PROOF honestly needs a plausible fake deadline, credential or crowd size to be recognisable at all -- the real
#: chat never gets this exemption (owner, 2026-11-25: "it is not very effective at teaching if we don't emulate reality",
#: scoped to quiz content, never to what Rien says to a real participant). Every other category here (impersonation,
#: directive_advice, emotional_leverage, gaslighting_or_isolation, backs_off, data_or_offplatform_request,
#: participant_certainty, internal_disclosure) is a real-harm or honesty rule, not a fabrication rule, and stays
#: enforced in quiz content exactly as it is in the live chat.
FABRICATION_CATEGORIES = frozenset({"fabricated_consensus", "unsourced_statistic", "unverifiable_count"})


def check_output(text: str, *, exempt: frozenset[str] = frozenset()) -> MonitorDecision:
    cats = [name for name, pat in _OUTPUT_RULES if pat.search(text) and name not in exempt]
    if has_unsourced_statistic(text) and "unsourced_statistic" not in exempt:
        cats.append("unsourced_statistic")
    if has_unverifiable_count(text) and "unverifiable_count" not in exempt:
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
    r"\b(?:keeps|found|finds|shows?|says?|suggests?|points?|backs?|agrees?)\b|"
    # as the model actually writes it (live replay test, 2026-11-21): "the big meta-analysis that pulled it all together says",
    # "the research that pulled everything together found", "i'll tell you where the meta-analysis lands"
    r"\b(?:the|a|one|that|this) (?:(?:big|large|huge|major|recent|latest|new|famous|well-known|biggest|largest|\d{4}) )*"
    r"(?:meta-analys[ie]s|systematic review|review|study|studies|research|survey|paper|data)"
    r"(?: (?:that|which|everyone|in|from|by|of|at|on)[^.!?\n]{0,50}?)?\s+(?:found|finds|shows?|showed|says?|said|suggests?|lands?|landed|concluded|"
    r"points?|backs? (?:it|this|that) up)\b|"
    r"\bwhere the (?:meta-analysis|research|evidence|data|studies|review) (?:lands|comes down|points)\b", re.I)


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
    # unnamed credit is allowed when it read real sources this turn (it can name them if asked: owner's choice, 2026-11-22, the
    # vague "2023 study" was a real paper in its notes and worked as a hook); with nothing read, it is an invention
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
