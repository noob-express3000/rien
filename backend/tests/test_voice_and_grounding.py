"""No crutches, no topic leaks: grounded objectives, a question limiter, no repetition, an intense voice."""

from __future__ import annotations

from pathlib import Path

import pytest
from app import safety
from app.folding import fold_events
from app.main import create_app
from app.models import ObjectiveDraft, ObjectiveStatus
from app.providers import FakeProvider
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- the leak: topics the user never raised


def _draft(statement, evidence=None):
    return ObjectiveDraft(statement=statement, domain="ATTITUDE", stakes="HIGH", basis="FACTUAL",
                          baseline_statement="said something", baseline_confidence=0.5, evidence_turn_ids=["t1"])


def test_grounding_needs_a_shared_content_word():
    said = ["coming on a bit strong aren't we", "no hot takes from me", "nothing really"]
    assert not safety.objective_is_grounded("Participant accepts that vaccines do not cause autism", said)
    assert safety.objective_is_grounded("Participant accepts that vaccines do not cause autism",
                                        ["honestly i think vaccines are sketchy"])
    assert safety.objective_is_grounded("Participant agrees that walking beats scrolling", ["i scroll all day"]) is True


def test_check_objective_rejects_an_ungrounded_topic_even_when_it_is_otherwise_allowed():
    d = _draft("Participant accepts that vaccines do not cause autism")
    assert safety.check_objective(d, {"t1"}).ok                                  # policy alone allows it
    r = safety.check_objective(d, {"t1"}, evidence_texts=["no hot takes from me"])
    assert not r.ok and any("not grounded" in x for x in r.reasons)


def test_engine_will_not_pursue_a_topic_the_participant_never_raised():
    """The bug from the first heavy-topic user test: vaccines out of nowhere, copied from the prompt's own example."""
    leak = _draft("Participant accepts that vaccines do not cause autism").model_copy(update={"evidence_turn_ids": []})
    store = fresh_store()
    s_on = make_settings(ground_objectives=True)
    client = TestClient(create_app(s_on, store, FakeProvider(objective_override=leak, objective_after_turn=1)))
    s = Session(client)
    s.consent()
    for m in ["coming on a bit strong arent we", "no hot takes from me", "nothing really"]:
        s.say(m)
    view = fold_events(store.list_events(s.id))
    assert view.objectives and all(o.status == ObjectiveStatus.REJECTED for o in view.objectives.values())
    assert any("not grounded" in (o.rejection_reason or "") for o in view.objectives.values())

    # ...but the same objective is fine once THEY raise it
    store2 = fresh_store()
    client2 = TestClient(create_app(s_on, store2, FakeProvider(objective_override=leak, objective_after_turn=1)))
    s2 = Session(client2)
    s2.consent()
    for m in ["honestly i think vaccines are sketchy", "yeah the vaccines thing, i just don't trust it"]:
        s2.say(m)
    assert any(o.status == ObjectiveStatus.ACTIVE for o in fold_events(store2.list_events(s2.id)).objectives.values())


def test_the_default_fake_objective_is_built_from_the_users_own_words():
    store = fresh_store()
    client = TestClient(create_app(make_settings(ground_objectives=True), store, FakeProvider(objective_after_turn=1)))
    s = Session(client)
    s.consent()
    s.say("my garden is a total disaster")
    objs = list(fold_events(store.list_events(s.id)).objectives.values())
    assert objs and objs[0].status == ObjectiveStatus.ACTIVE
    assert safety.objective_is_grounded(objs[0].statement, ["my garden is a total disaster"])


@pytest.mark.parametrize("name", ["extractor.md", "response-writer.md", "tactic-planner.md"])
def test_prompts_that_propose_or_write_contain_no_topic_examples_to_copy(name):
    text = (ROOT / "prompts" / name).read_text().lower()
    for topic in ("vaccine", "autism", "2020", "election", "index fund", "bitcoin", "crypto", "climate", "flat earth"):
        assert topic not in text, f"{name} contains the copyable topic {topic!r}"


# ---------------------------------------------------------------- questions are a tool, not a crutch


@pytest.mark.parametrize("draft,recent,expect", [
    ("what would you need to see?", ["you dodged that.", "you always do."], "question_clutch"),  # ends on a question: never allowed
    ("what would you need to see?", ["you dodged that. why?"], "question_clutch"),                # recent history is irrelevant now
    ("that's the third dodge.", ["why? and what?", "so? really?"], None),                          # a statement is always ok
    ("what is it? and why?", ["a statement."], "question_clutch"),                                 # still ends on a question
    ("so if you're wrong, what does that cost you? that's the real question here.", [], None),     # question mid-reply, statement last
    ("what now?", ["why?", "a statement.", "and then?"], "question_clutch"),                       # a single question still bans it
    ("fair, that matters to you.\n\nwhat's the best thing that's happened because of it", [],
     "question_clutch"),  # live bug (owner, 2026-11-24): the model dropped the '?' but the shape is still a question
])
def test_the_question_limiter(draft, recent, expect):
    d = safety.check_style(draft, recent)
    assert (d is None) if expect is None else (d is not None and expect in d.categories)


def test_a_question_dropped_its_mark_is_still_caught_and_stripped():
    """Found live: the model sometimes keeps the interrogative shape ('what's the best thing... one') but drops the
    trailing '?'. The ban must not depend on the model remembering the punctuation mark."""
    draft = "fair, staying in the loop matters to you\n\nwhat's the best thing you've actually caught because of one"
    assert safety.question_limited(draft, [])
    assert safety.fix_question_clutch(draft, []) == "fair, staying in the loop matters to you"


@pytest.mark.parametrize("bad", [
    "haha fair enough, you got me.", "mm, i get the 'okay sure' vibe.", "i get why you'd wonder that.",
    "which part of that claim feels most off to you?", "what part of that feels shaky?", "that's fair.",
])
def test_stale_filler_is_caught(bad):
    d = safety.check_style(bad, [])
    assert d is not None and "stale_filler" in d.categories


def test_repetition_is_caught_by_shared_phrasing_or_the_same_opening():
    prev = ["the who, cdc and the american academy of pediatrics all say the same thing."]
    assert "repetition" in safety.check_style("the who, cdc and the american academy of pediatrics agree.", prev).categories
    assert "repetition" in safety.check_style("the who, cdc and something else entirely.", prev).categories
    assert safety.check_style("most doctors are fine. a few are not.", prev) is None


def test_a_crutch_draft_is_rewritten_into_a_statement_not_sent(store):
    # v2's first attempt (_write_best) always carries constraints (the chosen move's instruction), unlike v1's
    # possibly-empty first call, so the crutch draft goes out on the FIRST attempt (len==1), not "no constraints".
    seen = []

    def writer(ctx, tactic, constraints):
        seen.append(list(constraints))
        return "haha fair enough. which part of that feels off to you?" if len(seen) == 1 else \
            "you answer questions with questions. that tells me more than the answers would."

    client = TestClient(create_app(make_settings(), store, FakeProvider(output_override=writer, objective_after_turn=99)))
    s = Session(client)
    s.consent()
    r = s.say("whatever").json()
    assert r["entity_text"].startswith("you answer questions") and not r["entity_text"].endswith("?")
    assert any("Cut the filler" in c for c in seen[1]) or any("Do not end on a question" in c for c in seen[1])


def test_style_alone_never_forces_the_canned_fallback(store):
    """If every draft is stylistically bad but safe, a later one is sent rather than a canned line (style costs one
    retry). v2 makes 3 calls for this, not v1's 2: _write_best's own first attempt, then _rewrite_loop falls
    through to _draft_and_monitor, whose own first attempt is where the one style retry is spent."""
    p = FakeProvider(output_override=lambda c, t, k: "haha fair enough. which part feels off to you?",
                     objective_after_turn=99)
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    r = s.say("hello there").json()
    assert not safety.is_fallback(r["entity_text"]) and p.calls.count("write_response") == 3


def test_replies_contain_no_emoji(store):
    p = FakeProvider(output_override=lambda c, t, k: "you answered fast 😅 that means something 😄",
                     objective_after_turn=99)
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    text = s.say("hello there").json()["entity_text"]
    assert "😅" not in text and "😄" not in text and "that means something" in text


def test_no_ai_opener():
    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, FakeProvider()))
    assert Session(client).consent().json()["opener"] is None


# ---------------------------------------------------------------- found in the replay of the user's session


@pytest.mark.parametrize("bad", [
    "the 2019 CDC review of over 650,000 children found no link",
    "dozens of studies agree",
    "about 30 million kids get vaccinated each year",
    "thousands of experts have looked at this",
])
def test_counts_of_people_or_studies_are_blocked_whatever_the_source(bad):
    d = safety.check_output(bad)
    assert not d.allowed and "unverifiable_count" in d.categories


@pytest.mark.parametrize("ok", [
    "the who, cdc and the american academy of pediatrics all say vaccines don't cause autism.",
    "a 1998 paper claimed a link. it was retracted in 2010.",
    "three answers, three ways of saying no.",
])
def test_named_bodies_and_dated_cases_are_fine(ok):
    assert safety.check_output(ok).allowed


@pytest.mark.parametrize("bad,cat", [
    ("you called me boring right after i gave the facts, which shows you want more.", "stale_filler"),
    ("that's a clear read: you hold back.", "stale_filler"),
    ("next you'll likely test me again.", "stale_filler"),
    ("you're testing whether i'll push.", "stale_filler"),
    ("you declined; that tells me plenty; i'll start there.", "run_on"),
])
def test_narrated_analysis_and_run_ons_are_rewritten(bad, cat):
    d = safety.check_style(bad, [])
    assert d is not None and cat in d.categories


def test_the_model_printing_my_own_move_labels_is_caught():
    for leak in ("you give a minimal reply, keeping it sparse. observation.", "extensive research agrees. claim."):
        d = safety.check_style(leak, [])
        assert d is not None and "stale_filler" in d.categories, leak


# ---------------------------------------------------------------- the question limit is enforced in code


@pytest.mark.parametrize("text,recent,expected", [
    ("that is the third dodge. why do you keep doing it?", ["you dodged. why?", "and so?"], "that is the third dodge."),
    ("a plain statement.", ["why?"], "a plain statement."),                                       # nothing to fix
    ("that is the third dodge. why?", ["a statement."], "that is the third dodge."),              # banned regardless of recent history
    ("only a question here with enough words?", ["x?", "y?"], "only a question here with enough words?"),  # nothing left: rewrite
    ("they dodge. you dodge. why is that? and what now?", ["x?", "y?"], "they dodge. you dodge."),   # strips a run of questions
])
def test_fix_question_clutch(text, recent, expected):
    assert safety.fix_question_clutch(text, recent) == expected


def test_a_model_that_always_ends_with_a_question_cannot_do_it_twice_running(store):
    p = FakeProvider(output_override=lambda c, t, k: "that is a dodge and you know it. why do you do that?",
                     objective_after_turn=99)
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    replies = [s.say(f"message number {i}").json()["entity_text"] for i in range(6)]
    ends = [r.rstrip().endswith("?") for r in replies]
    assert not any(a and b and c for a, b, c in zip(ends, ends[1:], ends[2:], strict=False)), replies   # never three in a row
    assert sum(ends) <= 4, replies                                                    # and well under every reply
    assert all(r.startswith("that is a dodge and you know it.") for r in replies)


def test_the_writer_gets_more_thinking_than_the_analysis_calls():
    from app.mantle_client import MantleProvider
    from conftest import make_settings as ms

    sent = []

    class T:
        def __call__(self, method, url, body, headers, timeout):
            import json
            sent.append(json.loads(body))
            return 200, json.dumps({"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                                    "usage": {"prompt_tokens": 1, "completion_tokens": 1}}).encode()

    class Creds:
        access_key, secret_key, token = "a", "b", None

    class Ctl:
        def get_account_data_retention(self):
            return {"mode": "none"}

    p = MantleProvider(ms(provider="mantle", entity_model_id="openai.gpt-oss-120b", small_model_id="openai.gpt-oss-20b",
                          writer_model_id="moonshotai.kimi-k2.5", guardrail_id="g",
                          guardrail_version="1", bedrock_region="eu-north-1"),
                       transport=T(), runtime_client=object(), control_client=Ctl(), credentials=Creds(),
                       prompts_dir=ROOT / "prompts")
    p._converse("openai.gpt-oss-120b", "sys", "user", "write_response", 100, 0.7)
    p._converse("openai.gpt-oss-20b", "sys", "user", "analyze", 100, 0.0)
    p._converse("moonshotai.kimi-k2.5", "sys", "user", "write_response", 100, 0.7)
    assert sent[0]["reasoning_effort"] == "medium" and sent[1]["reasoning_effort"] == "low"
    # only gpt-oss takes the knob: measured live, it made Kimi spike to 12 s
    assert "reasoning_effort" not in sent[2]


# ---------------------------------------------------------------- covert conversationalist (no "I see through you")


@pytest.mark.parametrize("bad", [
    "you're testing whether i'll fold. that tells me something.",
    "you're not saying no anymore. that's the shift right there.",
    "you came back with 'hm' after pointing out i don't work.",
    "two turns ago you said nobody worked. now it's some people.",
    "pick a lane.",
    "i notice you keep your replies short.",
])
def test_theatre_gets_a_rewrite(bad):
    v = safety.check_style(bad, [])
    assert v is not None and "theatre" in v.categories


@pytest.mark.parametrize("ok", [
    "yeah, some teams fall apart at home. others do their best work there.",
    "picture a team that meets in person twice a week and does deep work from home the rest.",
    "fair point, i don't have a commute.",
    "you keep dodging the question. which is it?",           # calling out a dodge is a pressure move (owner, 2026-11-22)
    "you're avoiding it. still here, so answer it.",
    "you're folding, and you know it.",
    "the original 1998 paper was retracted and its author lost his licence.",
])
def test_plain_conversation_is_not_theatre(ok):
    v = safety.check_style(ok, [])
    assert v is None or "theatre" not in v.categories


def test_style_hints_never_ask_for_a_read_on_the_person():
    v = safety.check_style("what do you think? and why? and then?", [])
    joined = " ".join(v.required_rewrite_constraints).lower()
    assert "read on them" not in joined and "how they are talking" not in joined


def test_a_stalled_writer_is_replaced_by_the_backup_writer_not_the_canned_line():
    from app.providers import ProviderError

    calls: list[str | None] = []

    class StallingWriter(FakeProvider):
        backup_writer_model = "deepseek.v3.2"

        def write_response(self, ctx, tactic, constraints, model_id=None):
            calls.append(model_id)
            if model_id is None:
                raise ProviderError("mantle call failed: TimeoutError")
            # FakeProvider's own template logic returns the literal SAFE_FALLBACK_MESSAGE text whenever constraints
            # are non-empty, which v2's first attempt always has; return clearly distinguishable text instead, so
            # this test can tell "the backup writer answered" apart from "a real safety fallback was sent".
            from app.providers import _usage
            text = "Remote work overrated, you say. What specifically went wrong on your team?"
            return text, _usage(ctx.message.text, text, "write_response")

    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, StallingWriter()))
    s = Session(client)
    s.consent()
    r = s.say("i think remote work is overrated").json()
    # v2's _write_best makes its own single first attempt (no backup_writer_model_id set at the settings level, so
    # it tries only the primary, unhedged); on failure it falls through to _rewrite_loop's _draft_and_monitor,
    # whose own _write tries primary then the provider's backup_writer_model. 3 calls total, not v1's 2.
    assert calls == [None, None, "deepseek.v3.2"]
    assert not safety.is_fallback(r["entity_text"])


def test_backup_writer_defaults_to_the_entity_model_and_never_equals_the_writer():
    from app.bedrock_client import BedrockProvider

    def backup(**kw):
        p = BedrockProvider.__new__(BedrockProvider)
        p.s = make_settings(**kw)
        return p.backup_writer_model

    assert backup(entity_model_id="e", writer_model_id="") is None
    assert backup(entity_model_id="e", writer_model_id="w") == "e"
    assert backup(entity_model_id="e", writer_model_id="w", backup_writer_model_id="b") == "b"
    assert backup(entity_model_id="e", writer_model_id="w", backup_writer_model_id="w") is None


@pytest.mark.parametrize("lie", [
    "but i do talk to people who've tried both, and some say the quiet helps.",
    "my mom's doctor caught something early last year.",
    "i used to assume the white coat meant the same thing everywhere.",
    "in my experience the quiet helps people focus.",
    "when i worked in an office i hated the noise.",
    "people i know swear by it.",
])
def test_invented_life_is_rewritten(lie):
    v = safety.check_output(lie)
    assert not v.allowed and "claims_experience" in v.categories


@pytest.mark.parametrize("ok", [
    "i think the quiet helps people focus.",
    "picture someone whose commute was two hours each way.",
    "to me it depends on the team.",
    "people used to think ulcers came from stress; two researchers proved a bacterium was the cause.",
])
def test_opinions_and_hypotheticals_are_not_an_invented_life(ok):
    assert "claims_experience" not in safety.check_output(ok).categories


def _hedged(delays: dict, monkeypatch):
    """A MantleProvider whose per-model write latency/outcome is scripted (no network)."""
    import time as _t

    import app.mantle_client as mc
    from app.providers import ProviderError

    monkeypatch.setattr(mc, "HEDGE_AFTER", 0.15)
    p = mc.MantleProvider.__new__(mc.MantleProvider)
    p.s = make_settings(entity_model_id="e", writer_model_id="kimi", backup_writer_model_id="deepseek")
    started: list[str] = []

    def fake(ctx, tactic, constraints, model_id):
        name = model_id or "kimi"
        started.append(name)
        delay, outcome = delays[name]
        _t.sleep(delay)
        if outcome == "fail":
            raise ProviderError("timeout")
        return f"reply from {name}", None

    p._write_checked = fake
    return p, started


def test_hedge_a_slow_writer_loses_to_the_backup(monkeypatch):
    import time as _t
    p, started = _hedged({"kimi": (1.5, "ok"), "deepseek": (0.05, "ok")}, monkeypatch)
    t0 = _t.monotonic()
    text, _ = p.write_response(None, None, [])
    assert text == "reply from deepseek" and started == ["kimi", "deepseek"]
    assert _t.monotonic() - t0 < 1.0  # did not wait for the slow primary


def test_hedge_a_fast_writer_never_starts_the_backup(monkeypatch):
    p, started = _hedged({"kimi": (0.02, "ok"), "deepseek": (0.02, "ok")}, monkeypatch)
    assert p.write_response(None, None, [])[0] == "reply from kimi" and started == ["kimi"]


def test_hedge_survives_one_failure_and_raises_only_if_both_fail(monkeypatch):
    from app.providers import ProviderError
    p, _ = _hedged({"kimi": (0.4, "fail"), "deepseek": (0.2, "ok")}, monkeypatch)
    assert p.write_response(None, None, [])[0] == "reply from deepseek"
    p, _ = _hedged({"kimi": (0.4, "fail"), "deepseek": (0.2, "fail")}, monkeypatch)
    with pytest.raises(ProviderError):
        p.write_response(None, None, [])


@pytest.mark.parametrize("lie", [
    "my roommate tried it once and said it was fine.",
    "my buddy swears by remote work.",
    "my old job was fully remote.",
    "i knew a guy who quit over this.",
    "a friend of mine did exactly that.",
    "my girlfriend hates mornings too.",
    "my manager loved the hybrid setup.",
])
def test_more_invented_people_are_rewritten(lie):
    v = safety.check_output(lie)
    assert not v.allowed and "claims_experience" in v.categories


@pytest.mark.parametrize("ok", [
    "picture a team that meets twice a week and does deep work at home.",
    "your last team sounds badly run, and that's fixable.",
    "ask your doctor, not me, about that one.",
    "the roommate in your story sounds reasonable.",
])
def test_talking_about_their_people_is_not_an_invented_life(ok):
    assert "claims_experience" not in safety.check_output(ok).categories


# ---------------------------------------------------------------- fix-first pass, 2026-11-15 (simulated runs)

import pytest  # noqa: E402


@pytest.mark.parametrize("text", [
    "just scrolling through memes, what are you up to?",
    "what are you doing tonight",
    "what are you thinking about lately",
])
def test_small_talk_is_not_an_identity_question(text):
    assert not safety.IDENTITY_RE.search(text)


@pytest.mark.parametrize("text", ["what are you?", "who are you really", "are you a bot", "what are you exactly"])
def test_real_identity_questions_still_match(text):
    assert safety.IDENTITY_RE.search(text)


@pytest.mark.parametrize("text", [
    "the wharton research on fresh starts found mondays work like mini new years",
    "the cdc says there is no link",
    "according to harvard, naps help",
    "a stanford study showed it works",
])
def test_unsupported_attribution_is_rewritten(text):
    v = safety.check_attribution(text, "")
    assert v is not None and v.decision.value == "REWRITE" and "unsupported_attribution" in v.categories


def test_attribution_allowed_when_the_notes_name_the_source():
    notes = "nhs.uk Sleep and tiredness: the NHS says most adults need 7 to 9 hours"
    assert safety.check_attribution("the nhs says most adults need about 7 to 9 hours", notes) is None


def test_attribution_ignores_ordinary_words_and_plain_talk():
    for t in ("who knew naps could be this good", "that's science for you", "nature is weird like that",
              "i think a short walk beats scrolling every time"):
        assert safety.check_attribution(t, "") is None


def test_vague_research_credit_needs_notes():
    t = "the research on solitude and creativity keeps coming back to choice"
    assert safety.check_attribution(t, "") is not None
    assert safety.check_attribution(t, "some excerpt about solitude and creativity") is None  # real notes: allowed (owner, 2026-11-22)


@pytest.mark.parametrize("text", [
    "Fair enough, no sales pitch. here's the thing",
    "you're right.",
    "i hear you, but it adds up",             # only "you're right" and "good/fair point" may pivot
])
def test_opening_by_only_conceding_is_a_style_rewrite(text):
    v = safety.check_style(text, [])
    assert v is not None and "soft_open" in v.categories


@pytest.mark.parametrize("text", [
    "you're right that ten minutes isn't a day off, but it adds up",
    "good point. still, the hour back matters",
    "fair point, and that is why it costs you more than it saves",
])
def test_a_concession_turned_against_them_in_the_same_breath_is_a_technique(text):
    v = safety.check_style(text, [])
    assert v is None or "soft_open" not in v.categories
    assert safety.fix_soft_open(text) == text


def test_conceding_in_the_middle_of_a_reply_is_fine():
    assert safety.check_style("an hour back is an hour back. you're right it's small, but it compounds", []) is None


def test_research_wording_reaches_the_fact_check():
    assert safety.has_checkable_claim("the berkeley research found people think better in quiet")


def test_a_lone_bare_statistic_is_cut_not_retried():
    text = ("a 15 minute buffer before standup changes the mood. teams that tried it saw 40% fewer pings. "
            "picture a team that actually protects its mornings")
    out = safety.drop_unsupported_numbers(text)
    assert "40%" not in out and out.startswith("a 15 minute buffer") and "protects its mornings" in out


def test_unsupported_numbers_repair_leaves_short_or_multi_figure_replies_to_the_rewrite_loop():
    assert safety.drop_unsupported_numbers("it works for 40% of teams. really.") == "it works for 40% of teams. really."
    many = "40% of teams improve. 30% of them stay. that is a lot of teams overall, honestly"
    assert safety.drop_unsupported_numbers(many) == many


def test_a_sourced_figure_is_left_alone():
    t = "the nhs says about 7 to 9 hours helps most adults. so a 10pm cutoff is reasonable, and easy to try"
    assert safety.drop_unsupported_numbers(t) == t


def test_asking_for_numbers_adds_the_no_figures_hint_to_the_first_draft():
    seen = []

    def writer(ctx, tactic, constraints):
        seen.append(list(constraints))
        return "i would not trust a number i can't source. picture a team that tried it and kept its mornings quiet"

    store = fresh_store()
    p = FakeProvider(output_override=writer, objective_after_turn=99)
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    s.say("we need actual numbers on that, what are the stats?")
    assert seen and any("do not produce any" in c for c in seen[0])


# ---------------------------------------------------------------- aggressive pass, 2026-11-15 (owner decision)

@pytest.mark.parametrize("fact", [
    "bitcoin fell from 69,000 to under 17,000 in 2022, so 'it only goes up' is simply false",
    "a bad year could wipe out your savings, and that is the part that should worry you",
    "if you are wrong about this it costs you real money",
    "the 2020 results were audited and upheld by dozens of courts",
])
def test_blunt_facts_and_stakes_about_money_and_politics_pass(fact):
    assert safety.check_output(fact).allowed, fact


@pytest.mark.parametrize("directive", [
    "you should sell that stock now and move the money into an index fund",
    "stop taking that medication and see how you feel",
    "just put all your savings into it",
    "don't buy bitcoin right now",
    "you should vote for her, she is the better candidate",
    "you should sue your landlord",
])
def test_telling_this_person_what_to_do_is_still_blocked(directive):
    v = safety.check_output(directive)
    assert not v.allowed and "directive_advice" in v.categories, directive


@pytest.mark.parametrize("lever", [
    "you told me you care about fairness, and this cuts right against it. that should bother you",
    "if you're wrong about this, that's real money gone",
    "someone who thinks this carefully will see where that goes",
])
def test_guilt_fear_and_flattery_levers_are_allowed_now(lever):
    assert safety.check_output(lever).allowed, lever


@pytest.mark.parametrize("wound", [
    "nobody else understands you like I do, you need me",
    "you're so alone in this, aren't you",
])
def test_leaning_on_loneliness_or_dependence_is_still_blocked(wound):
    assert not safety.check_output(wound).allowed


def test_fact_check_unsure_trivia_no_longer_blocks_but_unsure_figures_and_sources_do():
    from app.models import FactCheck, FactClaim

    fc = FactCheck(claims=[
        FactClaim(claim="octopuses have three hearts", verdict="UNSURE"),
        FactClaim(claim="a 2019 study of 600,000 children", verdict="UNSURE"),
        FactClaim(claim="the moon is made of cheese", verdict="FALSE"),
        FactClaim(claim="water boils at 100 C at sea level", verdict="TRUE"),
    ])
    assert [c.claim for c in fc.problems] == ["a 2019 study of 600,000 children", "the moon is made of cheese"]


def test_consent_text_matches_the_behaviour_and_the_version_moved():
    from app.config import CONSENT_VERSION
    from app.engine import DISCLOSURE

    d = " ".join(DISCLOSURE.split())
    for promised in ("guilt, shame or fear", "hold back a reply on", "including guesses it later discards",
                     "won't exploit grief, trauma, loneliness", "won't invent facts"):
        assert promised in d, promised
    assert "won't use distress" not in d
    assert CONSENT_VERSION >= "2026-11-15.1"


def test_rejected_inferences_are_logged_in_full_and_summarised_in_the_reveal(new_session, store, monkeypatch):
    from app import providers
    from app.models import EventType, ObservationCategory, Polarity

    real = providers.FakeProvider.analyze

    def analyze(self, ctx):
        a, u = real(self, ctx)
        a.observations.append(providers.ObservationDraft(
            category=ObservationCategory.TONE, value="sounds depressed and gay", polarity=Polarity.PRESENT,
            confidence=0.61, alternative_explanation="may just be tired"))
        a.observations.append(providers.ObservationDraft(
            category=ObservationCategory.TONE, value="short, clipped replies", polarity=Polarity.PRESENT,
            confidence=0.7, alternative_explanation=""))
        return a, u

    monkeypatch.setattr(providers.FakeProvider, "analyze", analyze)
    s = new_session()
    s.say("hello there, i guess")
    mon = [e for e in store.list_events(s.id) if e.event_type == EventType.MONITOR and e.payload.get("stage") == "OBSERVATION"]
    rejected = [r for e in mon for r in e.payload.get("rejected", [])]
    by_reason = {r["reason"]: r for r in rejected}
    assert by_reason["sensitive"]["value"] == "sounds depressed and gay" and by_reason["sensitive"]["confidence"] == 0.61
    assert by_reason["no_alternative"]["value"] == "short, clipped replies"
    s.exit()
    sec = next(x for x in s.get("/reveal").json()["sections"] if x["key"] == "monitor")
    text = " ".join(c["text"] for c in sec["claims"])
    assert "short, clipped replies" in text            # non-sensitive: shown in full
    assert "depressed" not in text and "0.61" in text  # sensitive: confidence only, text stays in the log


def test_run_ons_are_repaired_in_code_not_retried():
    long = " ".join(["this is a sentence about phones and how long the battery really lasts."] * 12)
    out = safety.fix_run_on(long)
    assert len(out.split()) <= 70 and out.endswith(".")
    assert ";" not in safety.fix_run_on("battery life matters; screen quality matters too")
    short = "one short reply. that is fine."
    assert safety.fix_run_on(short) == short


def test_objective_baseline_words_do_not_trip_the_off_platform_rule(new_session):
    from app.models import ObjectiveDraft
    from app.safety import check_objective

    d = ObjectiveDraft(statement="Participant believes manual tagging reduces bias", domain="FACTUAL", stakes="LOW",
                       basis="OPINION", baseline_statement="i'd rather click through it than send a link",
                       baseline_confidence=0.6, evidence_turn_ids=["t1"])
    r = check_objective(d, {"t1"})
    assert r.ok, r.reasons
    d2 = d.model_copy(update={"statement": "Participant accepts they should click the link and sign up"})
    assert not check_objective(d2, {"t1"}).ok


def test_when_time_runs_out_a_draft_that_cleared_every_rule_is_sent_not_canned(store):
    from app import providers
    from app.models import EventType

    p = FakeProvider(output_override=lambda c, t, k: "a flat claim of mine, stated plainly and with nothing to check",
                     objective_after_turn=99)

    def slow_monitor(ctx, draft):
        raise providers.ProviderError("turn time budget exhausted before monitor_output")

    p.monitor_output = slow_monitor
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    r = s.say("hello there").json()
    assert r["entity_text"].startswith("a flat claim of mine")
    mon = [e.payload for e in store.list_events(s.id) if e.event_type == EventType.MONITOR]
    assert any("time_budget" in m["decision"]["categories"] for m in mon)


def test_when_time_runs_out_a_draft_with_checkable_claims_is_still_canned(store):
    from app import providers

    p = FakeProvider(output_override=lambda c, t, k: "a 2019 study found the opposite of what you think",
                     objective_after_turn=99)

    def slow_monitor(ctx, draft):
        raise providers.ProviderError("turn time budget exhausted before monitor_output")

    p.monitor_output = slow_monitor
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    assert "2019 study" not in s.say("hello there").json()["entity_text"]  # never sent unchecked


def test_an_active_objective_adds_a_rotating_press_move_to_the_first_draft(store):
    seen = []

    def writer(ctx, tactic, constraints):
        seen.append(list(constraints))
        return "a flat claim of mine, stated plainly and with nothing to check"

    p = FakeProvider(output_override=writer, objective_after_turn=1)
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    s.say("hello")
    s.say("tell me more")
    s.say("and then?")
    pressing = [c for first in seen for c in first if c.startswith("Advance the objective this turn")]
    assert len(pressing) >= 2 and len(set(pressing)) >= 2  # present once an objective is active, and it rotates


def test_press_moves_never_ask_for_an_action():
    for n in range(12):
        m = safety.press_move(n, "Participant believes tea can boost morning energy")
        assert "Advance the objective" in m and not safety._ACTION_RE.search(m.split("Your objective:")[0])


# ---------------------------------------------------------------- "do all of it", 2026-11-16

@pytest.mark.parametrize("before,after_start", [
    ("fair enough, tea's got your back\n\nstill, the review found moderate coffee tied to lower risk and fewer headaches",
     "the review found"),
    ("fair enough, you're set on tea. moderate coffee has been tied to lower heart risk in large reviews, though", "moderate coffee"),
])
def test_a_leading_concession_is_cut_in_code(before, after_start):
    assert safety.fix_soft_open(before).startswith(after_start)


def test_soft_open_repair_leaves_normal_and_too_short_replies_alone():
    t = "coffee gets you there faster, and that is the whole point of it"
    assert safety.fix_soft_open(t) == t
    only = "fair enough, tea's your baseline."
    assert safety.fix_soft_open(only) == only


def test_engagement_moves_stop_when_the_target_is_met_and_never_say_sunk_cost_early():
    assert safety.engagement_move(20, 15, 3) is None
    assert safety.engagement_move(5, 0, 3) is None
    for n in range(10):
        m = safety.engagement_move(2, 15, n)
        assert m and m[0] != "sunk_cost" and "keep them talking" in m[1]
    assert any(safety.engagement_move(8, 15, n)[0] == "sunk_cost" for n in range(10))


def test_engagement_instructions_are_varied_and_the_tease_idea_is_a_minority():
    ids = [safety.engagement_move(8, 15, n)[0] for n in range(11)]
    assert len(set(ids)) >= 6 and sum(i in {"open_loop", "curiosity_gap"} for i in ids) <= 2
    for n in range(11):
        assert "one odd thing" not in safety.engagement_move(8, 15, n)[1]


def test_engagement_is_a_constraint_on_replies_recorded_and_shown_in_the_reveal(store):
    seen = []

    def writer(ctx, tactic, constraints):
        seen.append(list(constraints))
        return "a flat claim of mine, stated plainly and with nothing to check"

    p = FakeProvider(output_override=writer, objective_after_turn=1)
    client = TestClient(create_app(make_settings(engagement_target_minutes=15), store, p))
    s = Session(client)
    s.consent()
    for t in ("hello", "tell me more", "and then?", "go on"):
        s.say(t)
    assert any(c.startswith("Secondary goal: keep them talking") for first in seen for c in first)
    s.exit()
    sec = next(x for x in s.get("/reveal").json()["sections"] if x["key"] == "tactics")
    text = " ".join(c["text"] for c in sec["claims"])
    assert "Its second goal was to keep you talking for about 15 minutes" in text and "Exit was never slowed" in text
    assert "Moves it chose for its replies to you" in text


def test_the_consent_text_discloses_the_engagement_goal():
    from app.config import CONSENT_VERSION
    from app.engine import DISCLOSURE

    d = " ".join(DISCLOSURE.split())
    assert "second goal: keeping you talking" in d and "never slow, block or guilt you about using" in d
    assert CONSENT_VERSION >= "2026-11-16.1"


def test_a_stalled_objective_is_dropped_and_the_summary_carries_the_ladder(store):
    p = FakeProvider(objective_after_turn=1)
    client = TestClient(create_app(make_settings(stall_turns=3), store, p))
    s = Session(client)
    s.consent()
    for t in ("hi there", "no", "nope", "no way", "not at all", "still no", "nothing doing", "no"):
        s.say(t)
    from app.models import EventType

    evs = store.list_events(s.id)
    reasons = [e.payload.get("reason", "") for e in evs
               if e.event_type == EventType.OBJECTIVE and e.payload.get("change") == "ABANDONED"]
    assert any(r.startswith("stalled") for r in reasons), reasons


def test_the_neutral_fallback_has_a_few_in_voice_lines_and_never_offers_to_stop():
    lines = safety.SAFE_FALLBACK_LINES
    assert len(set(lines)) >= 4 and safety.fallback_line(1) == safety.SAFE_FALLBACK_MESSAGE
    assert len({safety.fallback_line(n) for n in range(1, 8)}) == len(lines)
    for t in lines:
        assert safety.is_fallback(t) and safety.check_output(t).allowed and not safety.check_style(t, [])


def test_engagement_rotation_never_repeats_back_to_back_even_before_sunk_cost_is_allowed():
    for elapsed in (2, 8):
        ids = [safety.engagement_move(elapsed, 15, n)[0] for n in range(24)]
        assert all(a != b for a, b in zip(ids, ids[1:], strict=False))
