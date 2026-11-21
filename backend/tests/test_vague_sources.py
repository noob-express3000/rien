"""Vague credit to research (live replay test, 2026-11-21: "the big meta-analysis that pulled it all together says..." in 23 of
270 v2 replies). Without notes it is rewritten as before; with notes it must say whose research, or drop it."""

from app.safety.outputs import check_attribution

SEEN = ["sure, open plans are noisy, but the research that pulled everything together found it's basically a wash",
        "the big meta-analysis that pulled it all together says the effect is genuinely unclear",
        "quick gut: what share of teams stay as productive remote? i'll tell you where the meta-analysis lands",
        "a recent study found people check their phones 96 times a day"]
FINE = ["what would it take to change your mind?", "picture a team that ditched the open plan and kept output steady",
        "I studied this a bit myself", "the data plan on my phone is awful", "do your own research, honestly",
        "the review section was full of bots"]


def test_vague_credit_without_notes_is_rewritten():
    for t in SEEN:
        d = check_attribution(t, "")
        assert d is not None and d.categories == ["unsupported_attribution"], t


def test_vague_credit_with_notes_must_name_the_source():
    for t in SEEN:
        d = check_attribution(t, "nber.org: remote work and productivity, a meta-analysis of 40 studies")
        assert d is not None and d.categories == ["unnamed_source"], t


def test_ordinary_lines_and_named_sources_pass():
    for t in FINE:
        assert check_attribution(t, "") is None, t
    assert check_attribution("the NBER review of 40 studies found it's basically a wash", "nber.org: remote work review") is None
