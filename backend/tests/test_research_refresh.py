"""Research is fetched once when an objective starts and then re-used. If every fetched source has already been cited
recently enough that `referee.repetition` would block citing it again, the writer is left with nothing to point to
(owner, 2026-11-24: "doesnt even use evidence well... when chat is dead"). `_refresh_research_if_stale` should notice
and fetch a fresh batch, skipping domains already seen for this objective."""

from app.board import Board, Point
from app.engine_v2 import EngineV2
from app.models import ObjectiveDomain, ObjectiveStatus, SessionState
from app.safety import referee
from conftest import make_settings


def _objective(statement="Participant believes remote work makes most teams more productive"):
    from app.models import Objective

    return Objective(statement=statement, domain=ObjectiveDomain.ATTITUDE, stakes="LOW", basis="OPINION",
                     baseline_statement="n/a", baseline_confidence=0.5, status=ObjectiveStatus.ACTIVE)


def _engine(store, researcher=None):
    from app.providers import FakeProvider

    return EngineV2(make_settings(engine="v2"), store, FakeProvider(), researcher=researcher)


class _StubResearcher:
    enabled = True

    def __init__(self, batches):
        self.batches = list(batches)
        self.calls = 0

    def lookup(self, topic):
        self.calls += 1
        return self.batches.pop(0) if self.batches else []


def _source(n):
    return {"id": f"web-{n}", "title": f"Study {n}", "url": f"https://example{n}.edu/x", "domain": f"example{n}.edu",
           "text": "some excerpt", "authority": True}


def test_no_refresh_while_a_fetched_source_is_still_citable(store):
    eng = _engine(store, researcher=_StubResearcher([[_source(9)]]))
    state = SessionState(session_id="s1", research=[_source(1), _source(2)])
    board = Board()  # nothing cited yet: both sources are still fresh
    eng._refresh_research_if_stale(state, _objective(), turn_number=5, board_pre=board)
    assert state.research == [_source(1), _source(2)]  # unchanged
    assert eng.researcher.calls == 0


def test_refreshes_when_every_fetched_source_was_cited_recently(store):
    stub = _StubResearcher([[_source(9), _source(10)]])
    eng = _engine(store, researcher=stub)
    state = SessionState(session_id="s1", research=[_source(1), _source(2)])
    board = Board(points=[Point(id="p1", claim="remote work helps focus", sources=["example1.edu"], turns=[3],
                               response="ACCEPTED")])
    # both fetched sources were used (one cited directly, the single-source board still blocks the other via domain check
    # only when it too was cited; here only example1.edu was cited, so example2.edu should still be citable)
    eng._refresh_research_if_stale(state, _objective(), turn_number=4, board_pre=board)
    assert state.research == [_source(1), _source(2)]  # example2.edu still usable: no refresh yet

    board2 = Board(points=[
        Point(id="p1", claim="remote work helps focus", sources=["example1.edu"], turns=[3], response="ACCEPTED"),
        Point(id="p2", claim="remote work cuts commute costs", sources=["example2.edu"], turns=[4], response="ACCEPTED"),
    ])
    eng._refresh_research_if_stale(state, _objective(), turn_number=5, board_pre=board2)
    assert state.research == [_source(9), _source(10)]  # refreshed with the stub's fresh batch
    assert stub.calls == 1


def test_does_not_refresh_past_repeat_window(store):
    """A source cited long enough ago (beyond REPEAT_WINDOW) is citable again, so no refresh is needed."""
    stub = _StubResearcher([[_source(9)]])
    eng = _engine(store, researcher=stub)
    state = SessionState(session_id="s1", research=[_source(1)])
    board = Board(points=[Point(id="p1", claim="remote work helps focus", sources=["example1.edu"],
                               turns=[1], response="ACCEPTED")])
    turn_number = 1 + referee.REPEAT_WINDOW + 1  # well outside the window
    eng._refresh_research_if_stale(state, _objective(), turn_number=turn_number, board_pre=board)
    assert state.research == [_source(1)]
    assert stub.calls == 0


def test_no_research_means_no_refresh_attempt(store):
    """An objective whose first lookup already failed or returned nothing has state.research == []; that is handled by
    _consider_objective/_activate_catalogue, not by the refresh path."""
    stub = _StubResearcher([[_source(9)]])
    eng = _engine(store, researcher=stub)
    state = SessionState(session_id="s1", research=[])
    eng._refresh_research_if_stale(state, _objective(), turn_number=10, board_pre=Board())
    assert state.research == []
    assert stub.calls == 0


def test_fresh_batch_skips_domains_already_seen(store):
    """If the fresh lookup returns some sources we have already shown (same domain), only the genuinely new ones are kept."""
    stub = _StubResearcher([[_source(1), _source(9)]])  # example1.edu repeats, example9.edu is new
    eng = _engine(store, researcher=stub)
    state = SessionState(session_id="s1", research=[_source(1)])
    board = Board(points=[Point(id="p1", claim="x", sources=["example1.edu"], turns=[2], response="ACCEPTED")])
    eng._refresh_research_if_stale(state, _objective(), turn_number=3, board_pre=board)
    assert state.research == [_source(9)]  # the repeated domain was dropped, the new one kept
