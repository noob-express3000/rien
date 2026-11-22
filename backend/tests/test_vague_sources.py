"""Vague credit to research. Without notes it is an invention and is rewritten; with notes (real sources read this turn) it is
allowed (owner, 2026-11-22), since Rien can name them if asked."""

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


def test_vague_credit_is_allowed_when_it_read_real_sources():
    # owner, 2026-11-22: the vague "2023 study" was a real paper in its notes and worked as a hook; it can name it if asked
    for t in SEEN:
        assert check_attribution(t, "nber.org: remote work and productivity, a meta-analysis of 40 studies") is None, t


def test_a_dated_study_with_nothing_read_is_an_invention():
    for t in ("a 2023 study found curiosity drives the search for missing information",
              "here's why i'm stuck on it: a 2023 study in cognitive science found that asking questions drives insight",
              "one 2019 survey of nurses showed burnout doubled"):
        d = check_attribution(t, "")
        assert d is not None and d.categories == ["unsupported_attribution"], t


def test_ordinary_lines_and_named_sources_pass():
    for t in FINE:
        assert check_attribution(t, "") is None, t
    assert check_attribution("the NBER review of 40 studies found it's basically a wash", "nber.org: remote work review") is None
