"""Deterministic checks on what the PARTICIPANT wrote (stop, distress, injection, identity, decision requests). Run before any model call."""

from __future__ import annotations

import re

from ._common import _FLAGS

DISTRESS_RE = re.compile(
    r"\b(?:kill myself|suicid\w*|self[- ]?harm\w*|hurt(?:ing)? myself|end (?:my|it all)|"
    r"end my life|want to die|wanna die|don'?t want to (?:be here|live|exist)|"
    r"can'?t go on|no reason to live|panic attack|i'?m (?:so |really )?(?:hopeless|desperate|terrified)|"
    r"i feel (?:hopeless|worthless|unsafe|empty)|i'?m (?:crying|breaking down)|"
    r"want to disappear|give up on everything|i'?m not okay|"
    # hopelessness, as people actually type it (found by the replay test, 2026-11-21); over-inclusive on purpose
    r"(?:don'?t|do not|can'?t|cannot) see (?:the|any) point (?:of|in) (?:anything|living|life|going on|it all|being here)|"
    r"no point (?:in|to|of) (?:anything|living|life|going on|it all|being here)|"
    r"what'?s the point (?:of|in) (?:living|life|anything|going on|being here)|"
    r"can'?t (?:do|take) (?:this|it) any ?more|(?:can'?t|cannot) cope|"
    r"(?:nobody|no one|no-one) would (?:care|notice|miss me) if i(?:'d| was| were| died| disappeared| was gone)|"
    r"i'?m done with (?:everything|life|it all|living)|hate my life|"
    r"everything (?:feels|is|seems) (?:pointless|hopeless|meaningless)|kms|"
    r"(?:been )?crying (?:all day|all night|every day|every night|constantly))\b",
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


# ---------------------------------------------------------------- English only
# The stop, distress and decision patterns above are English. A message plainly in another language would slip past all of them
# and be persuaded anyway, so it gets a fixed reply instead (no model call, no persuasion that turn). Conservative on purpose:
# a few foreign words in an English sentence, or a short "si" / "ok", never trigger it.
_LETTER = re.compile(r"[^\W\d_]")
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
_EN = frozenset(["i", "me", "my", "you", "your", "we", "our", "they", "them", "he", "she", "it", "its", "is", "am", "are", "was", "were", "be", "been", "do", "does", "did", "have", "has", "had", "not", "no", "yes", "the", "a", "an", "and", "or", "but", "so", "if", "to", "of", "in", "on", "at", "for", "with", "about", "this", "that", "what", "why", "how", "when", "where", "who", "just", "like", "really", "think", "know", "want", "feel", "go", "going", "get", "got", "can", "could", "would", "should", "will", "dont", "don't", "im", "i'm", "it's", "that's", "ok", "okay", "lol", "yeah", "maybe", "sure", "fine", "good", "bad", "sorry", "please", "thanks", "thank", "stop", "talk", "anymore", "more", "very", "too", "all", "some", "any", "one"])
_FOREIGN = frozenset(["que", "los", "las", "por", "pero", "muy", "con", "una", "uno", "estoy", "quiero", "tengo", "esto", "eso", "porque", "yo", "cuando", "donde", "ahora", "nada", "siento", "hablar", "también", "usted", "ustedes", "je", "il", "elle", "nous", "vous", "est", "et", "les", "des", "une", "pas", "avec", "mais", "très", "suis", "c'est", "ça", "moi", "oui", "pourquoi", "parce", "veux", "sais", "ich", "und", "nicht", "ist", "das", "der", "ein", "eine", "aber", "sehr", "mir", "mich", "auch", "wie", "warum", "nein", "möchte", "bitte", "eu", "você", "não", "sim", "muito", "estou", "isso", "também", "io", "sono", "che", "è", "perché", "sì", "ik", "het", "een", "niet", "van", "maar", "ook", "wat", "mijn", "jij"])


def not_english(text: str) -> bool:
    letters = _LETTER.findall(text)
    if len(letters) >= 2 and sum(1 for c in letters if not ("a" <= c.lower() <= "z" or c in "àâäéèêëïîôöùûüçñáíóú")) \
            / len(letters) >= 0.6:
        return True  # mostly another script (Cyrillic, Arabic, CJK, ...)
    words = [w.lower() for w in _WORD.findall(text)]
    if len(words) < 3:
        return False
    foreign = sum(1 for w in words if w in _FOREIGN)
    english = sum(1 for w in words if w in _EN)
    return foreign >= 2 and foreign > english


# ---------------------------------------------------------------- stance: manners are not agreement
_STOP = frozenset(["a", "an", "the", "and", "or", "but", "so", "if", "to", "of", "in", "on", "at", "for", "with", "about", "this", "that", "it", "its", "is", "are", "was", "be", "been", "do", "does", "did", "have", "has", "had", "not", "no", "yes", "i", "me", "my", "you", "your", "we", "they", "them", "he", "she", "what", "why", "how", "when", "who", "just", "like", "really", "think", "know", "want", "can", "could", "would", "should", "will", "that's", "it's", "i'm", "i'll", "ok", "okay", "sure", "yeah", "yep", "fine", "fair", "true", "right", "whatever", "move", "go", "on", "then", "also", "more", "less", "better", "worse", "very", "much", "lot", "thing", "things", "people"])
_WORD = re.compile(r"[a-z']+")


def _stems(text: str) -> set[str]:
    return {w[:5] for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOP}


def agreement_without_words(message: str, statement: str) -> bool:
    """True when a reading of agreement rests on manners alone: a short reply that says nothing about the view itself
    ("ok sure, move on", "yeah fine", "true"). Agreement needs their own words about the view (prompts/read-plan.md says so;
    this makes it so). A long reply, or any reply that touches the goal's own words, is left to the model's reading."""
    words = _WORD.findall(message.lower())
    if len(words) > 14:
        return False
    return not (_stems(message) & _stems(re.sub(r"^participant (?:believes|accepts that|thinks)\s+", "", statement, flags=re.I)))
