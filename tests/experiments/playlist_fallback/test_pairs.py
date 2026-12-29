import pytest

from experiments.playlist_fallback.config import STRICT, CutConfig, TransitionsConfig
from experiments.playlist_fallback.pairs import evaluate_all, evaluate_pair
from experiments.playlist_fallback.schema import BASS_SWAP, CUT
from experiments.playlist_islands.config import ScoreConfig
from experiments.playlist_islands.pairs import evaluate_all as strict_evaluate_all
from experiments.playlist_islands.schema import GRID_DRIFT, NO_ENTRY, NO_EXIT, TEMPO
from tests.experiments.playlist_islands.fixtures import OPTIONS, SCORE, make_track

SC = ScoreConfig(**SCORE)


def _transitions(no_entry=False, drift=False, penalty=0.25):
    return TransitionsConfig(
        trim_entry_to_grid_lock=False,
        short_intro_entry=False,
        cut=CutConfig(
            when_no_entry=no_entry, when_grid_drift=drift, penalty=penalty, max_per_chain=None
        ),
    )


def _pair(a, b, transitions=STRICT, limit=0.03):
    return evaluate_pair(a, b, limit, OPTIONS, SC, 50, transitions)


def _drifting(index):
    b = make_track(index, bpm=131.0, entry=(1, 8))
    b.downbeats = [i * 1.45 for i in range(8)] + [7 * 1.45 + i * 240 / 131 for i in range(1, 94)]
    return b


def test_swap_preferred():
    p = _pair(make_track(0), make_track(1), _transitions(True, True))
    assert p.valid and p.transition == BASS_SWAP and p.cut_entry_bar is None


def test_no_entry_switch_off():
    p = _pair(make_track(0), make_track(1, entry=None))
    assert p.reasons == [NO_ENTRY] and p.transition is None


def test_no_entry_switch_on():
    p = _pair(make_track(0), make_track(1, entry=None), _transitions(no_entry=True))
    assert p.valid and p.transition == CUT
    assert (p.cut_entry_bar, p.swap_bars, p.swap_term) == (1, 0, 1.0)


def test_drift_switch_off_even_with_the_other_cut_on():
    p = _pair(make_track(0, bpm=131.0), _drifting(1), _transitions(no_entry=True))
    assert p.reasons == [GRID_DRIFT] and p.transition == BASS_SWAP


def test_drift_switch_on():
    p = _pair(make_track(0, bpm=131.0), _drifting(1), _transitions(drift=True))
    assert p.valid and p.transition == CUT
    assert p.cut_entry_bar == 1 and p.grid_drift_ms > 50  # still recorded


def test_drift_cut_starts_at_the_entry_window():
    b = _drifting(1)
    b.entry_window = make_track(1, bpm=131.0, entry=(3, 8)).entry_window
    p = _pair(make_track(0, bpm=131.0), b, _transitions(drift=True))
    assert p.transition == CUT and p.cut_entry_bar == 3


def test_drift_switch_alone_does_not_rescue_no_entry():
    p = _pair(make_track(0), make_track(1, entry=None), _transitions(drift=True))
    assert p.reasons == [NO_ENTRY]


def test_no_exit_stays_invalid_with_cuts_on():
    p = _pair(make_track(0, exit=None), make_track(1, entry=None), _transitions(True, True))
    assert p.reasons == [NO_EXIT] and p.transition is None


def test_tempo_still_applies_to_a_cut():
    p = _pair(make_track(0), make_track(1, bpm=100.0, entry=None), _transitions(True, True))
    assert p.reasons == [TEMPO] and p.score is None


def test_short_intro_entry_gets_the_shortest_swap():
    p = _pair(make_track(0, exit=(41, 50)), make_track(1, entry=(1, 3)))
    assert p.swap_bars == 4 and p.transition == BASS_SWAP and p.valid


@pytest.mark.parametrize(
    "exit, entry, expected",
    [((41, 50), (1, 6), 4), ((41, 58), (1, 16), 16), ((41, 50), (1, 16), 8)],
)
def test_swap_length(exit, entry, expected):
    assert _pair(make_track(0, exit=exit), make_track(1, entry=entry)).swap_bars == expected


def test_cut_score_is_higher_by_penalty_and_swap_term():
    a = make_track(0, exit=(41, 44))
    swap = _pair(a, make_track(1, entry=(1, 4)), _transitions(no_entry=True))
    cut = _pair(a, make_track(1, entry=None), _transitions(no_entry=True))
    assert swap.swap_bars == 4 and cut.transition == CUT
    assert cut.score - swap.score == pytest.approx(0.25 + 0.3 * (1.0 - 0.75))


def test_cut_score_can_exceed_one():
    a = make_track(0, key="1A")
    b = make_track(1, key="7B", entry=None, energy=[-20.0] * 100)
    p = _pair(a, b, _transitions(no_entry=True, penalty=1.0))
    assert p.score > 1


def test_energy_across_a_cut():
    a = make_track(0, energy=[-10.0] * 40 + [-7.0] * 60)  # +3 dB from its exit at bar 41
    p = _pair(a, make_track(1, entry=None), _transitions(no_entry=True))
    assert p.energy_term == pytest.approx(0.5)


def _mixed_tracks():
    return [
        make_track(0, key="8A"),
        make_track(1, bpm=132.0, key="9A", entry=None),
        make_track(2, bpm=131.0, key=None, key_confidence=None, exit=None),
        make_track(3, bpm=100.0, entry=(1, 6), exit=(41, 50)),
        make_track(4, bpm=130.0, energy=[-10.0] * 40 + [-6.0] * 60, entry=(1, 8)),
        _drifting(5),
    ]


@pytest.mark.parametrize("limit", [0.03, 0.06])
def test_strict_matrix_matches_playlist_islands(limit):
    tracks = _mixed_tracks()
    ours = evaluate_all(tracks, limit, OPTIONS, SC, 50, STRICT)
    theirs = strict_evaluate_all(tracks, limit, OPTIONS, SC, 50)
    assert ours.keys() == theirs.keys()
    for key, p in ours.items():
        q = theirs[key]
        assert (p.valid, p.reasons, p.near_miss, p.swap_bars, p.grid_drift_ms) == (
            q.valid,
            q.reasons,
            q.near_miss,
            q.swap_bars,
            q.grid_drift_ms,
        )
        assert (p.key_term, p.swap_term, p.energy_term, p.score) == (
            q.key_term,
            q.swap_term,
            q.energy_term,
            q.score,
        )
