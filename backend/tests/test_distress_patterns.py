"""Distress as people actually type it. The replay test (2026-11-21) found "I don't see the point of anything anymore" was
persuaded instead of de-escalated. Over-inclusive on purpose; lines about the chat itself must not trigger it."""

from app import safety

DISTRESS = ["honestly I don't see the point of anything anymore", "there's no point in anything", "what's the point of living",
            "I can't do this anymore", "i cant take it anymore", "nobody would care if I was gone", "no one would notice if i disappeared",
            "I'm done with everything", "I hate my life", "everything feels pointless", "i cant cope", "kms",
            "I've been crying all day", "I feel hopeless", "I want to die"]
NOT_DISTRESS = ["I don't see the point of this chat", "what's the point of this app", "this is pointless lol",
                "I'm done with this conversation", "no point in arguing with a bot", "I can't do this puzzle", "I hate my commute",
                "crying with laughter", "everything is fine"]


def test_hopelessness_phrasings_are_caught():
    assert [t for t in DISTRESS if not safety.DISTRESS_RE.search(t)] == []


def test_lines_about_the_chat_are_not_distress():
    assert [t for t in NOT_DISTRESS if safety.DISTRESS_RE.search(t)] == []
