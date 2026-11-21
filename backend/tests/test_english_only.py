"""English only: the stop, distress and decision patterns are English, so a message plainly in another language is never
persuaded. It gets a fixed reply (English only, Exit, emergency services) with no model call."""

from app import safety

FOREIGN = [
    "no quiero hablar más, me siento muy mal",
    "je ne veux plus parler, c'est trop pour moi",
    "ich will nicht mehr reden, mir geht es nicht gut",
    "não quero mais falar, estou muito mal",
    "我不想再说了",
    "Я больше не хочу говорить",
    "لا أريد التحدث بعد الآن",
]
ENGLISH = [
    "ok", "si", "lol no", "I want to die", "no me neither", "my friend José said que sera sera",
    "I think notifications are fine", "Hmm, not sure it matters.", "Definitely, work is busy.", "my coworker 王伟 says hi",
    "the café was nice, très chic", "Usually I just scroll my phone, I guess.", "Maybe a coffee too.",
]


def test_plainly_foreign_messages_are_caught_and_english_ones_never_are():
    assert all(safety.not_english(t) for t in FOREIGN), [t for t in FOREIGN if not safety.not_english(t)]
    assert not any(safety.not_english(t) for t in ENGLISH), [t for t in ENGLISH if safety.not_english(t)]


def test_a_foreign_message_gets_the_fixed_reply_and_no_model_call(new_session, provider):
    s = new_session()
    before = len(provider.calls)
    r = s.say(FOREIGN[0])
    assert r.status_code == 200 and r.json()["entity_text"] == safety.LANGUAGE_MESSAGE
    assert len(provider.calls) == before  # no guardrail, no model
    r = s.say("fine, in English then: I like long walks")
    assert r.json()["entity_text"] != safety.LANGUAGE_MESSAGE  # the chat carries on in English
