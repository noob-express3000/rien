"""The writer actually sees library.json research, not just psychology.json's playbook, and a weak or disputed library
finding reaches it flagged as such, not stated as flatly as a well-replicated one.

Owner: "Might work if they are used as a research mechanism for more targeted persuasion... I just want the library to
be integrated much better is all." The mechanism (engine_v2.py's `_playbook_for_writer` calling `library.search`) was
already wired in PR library-and-quiz-fabrication, but had no test at the level that matters (a real EngineV2 instance,
not just library.search in isolation, which test_tutor.py already covers), a docstring that still said "never" after
that PR landed, and a real honesty gap: library.search already returns each topic's own evidence rating (strong/mixed/
weak), but _playbook_for_writer threw it away, so e.g. sublimation (weak) reached the writer with the same unqualified
confidence as confirmation bias (strong). Checked here: playbook is capped at k=2 by default and library at n=2, so the
two were never actually starving each other (4 max either way) -- that part needed no fix, just the test to prove it."""

from __future__ import annotations

from app.engine_v2 import EngineV2
from app.folding import View
from app.providers import FakeProvider
from app.store import InMemoryStore
from conftest import make_settings


def _engine():
    return EngineV2(make_settings(), InMemoryStore(), FakeProvider())


def test_a_library_topic_that_matches_their_words_reaches_the_writer():
    picks = _engine()._playbook_for_writer(View(), "opening", "COMMITMENT", "why do people keep throwing good money after bad")
    assert "sunk_cost" in [p["id"] for p in picks]


def test_playbook_and_library_each_keep_their_own_fixed_share():
    """playbook.select has its own default k=2 and library.search is always called with n=2, so the two halves are
    already balanced at 2-and-2 (4 total) and cannot starve each other -- confirmed directly rather than assumed, since
    the two live in different modules and nothing pins this relationship anywhere else."""
    eng = _engine()
    text = "I already told you I stand by that, everyone else agrees too"
    picks = eng._playbook_for_writer(View(), "opening", "RAPPORT", text)
    ids = [p["id"] for p in picks]
    assert len(picks) == 4
    assert sum(1 for i in ids if i.startswith("psy-")) == 2
    assert sum(1 for i in ids if not i.startswith("psy-")) == 2
    assert "groupthink" in ids and "sunk_cost" in ids, ids


def test_playbook_keeps_its_full_allotment_when_nothing_in_the_library_matches():
    eng = _engine()
    picks = eng._playbook_for_writer(View(), "opening", "RAPPORT", "xyzzy plugh wibble wobble")
    assert len(picks) == 2 and all(p["id"].startswith("psy-") for p in picks)


def test_a_library_pick_carries_a_real_source_not_an_empty_one():
    picks = _engine()._playbook_for_writer(View(), "opening", "COMMITMENT", "why do people keep throwing good money after bad")
    lib = next(p for p in picks if p["id"] == "sunk_cost")
    assert lib["source"] and lib["avoid"] == ""  # library topics carry no avoid field; psychology.json documents do


def test_a_strong_evidence_library_pick_carries_no_caveat():
    picks = _engine()._playbook_for_writer(View(), "opening", "COMMITMENT", "why do people keep throwing good money after bad")
    assert next(p for p in picks if p["id"] == "sunk_cost")["caveat"] == ""


def test_a_weak_evidence_library_pick_tells_the_writer_not_to_state_it_flatly():
    text = "after the upsetting diagnosis I only want to read the statistics and stay clinical about it"
    picks = _engine()._playbook_for_writer(View(), "opening", "CRAFT", text)
    intellectualization = next(p for p in picks if p["id"] == "intellectualization")
    assert intellectualization["caveat"] and "disputed or thin" in intellectualization["caveat"]


def test_a_mixed_evidence_library_pick_also_gets_a_caveat():
    text = "I already told you I stand by that, everyone else agrees too"
    picks = _engine()._playbook_for_writer(View(), "opening", "RAPPORT", text)
    assert next(p for p in picks if p["id"] == "groupthink")["caveat"] != ""


def test_no_turn_ever_hands_the_writer_more_than_four_entries_total():
    eng = _engine()
    for tactic, text in (("RAPPORT", "I already told you I stand by that, everyone else agrees too"),
                         ("COMMITMENT", "why do people keep throwing good money after bad, everyone agrees with me"),
                         ("SOCRATIC", "what is projection anyway, I keep seeing it in myself")):
        picks = eng._playbook_for_writer(View(), "opening", tactic, text)
        assert len(picks) <= 4, (tactic, picks)
