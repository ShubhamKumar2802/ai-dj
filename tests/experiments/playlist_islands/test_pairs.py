import pytest

from experiments.playlist_islands.config import ScoreConfig
from experiments.playlist_islands.pairs import evaluate_all, evaluate_pair, stretch, weighted_score
from experiments.playlist_islands.schema import (
    GRID_DRIFT,
    JUST_OVER,
    NO_ENTRY,
    NO_EXIT,
    TEMPO,
    TEMPO_ERROR,
)
from tests.experiments.playlist_islands.fixtures import OPTIONS, SCORE, make_track

SC = ScoreConfig(**SCORE)


def _pair(a, b, limit=0.03):
    return evaluate_pair(a, b, limit, OPTIONS, SC)


def test_pair_count_and_no_self_pairs():
    tracks = [make_track(i) for i in range(15)]
    pairs = evaluate_all(tracks, 0.03, OPTIONS, SC)
    assert len(pairs) == 210
    assert all(a != b for a, b in pairs)


def test_close_tempos():
    p = _pair(make_track(0, bpm=132.0), make_track(1, bpm=130.7))
    assert p.stretch == pytest.approx(0.0049, abs=1e-4)
    assert p.valid


@pytest.mark.parametrize("limit, valid", [(0.03, False), (0.06, True)])
def test_across_two_limits(limit, valid):
    p = _pair(make_track(0, bpm=130.0), make_track(1, bpm=140.0), limit)
    assert p.stretch == pytest.approx(0.037, abs=1e-3)
    assert p.valid is valid


def test_stretch_is_symmetric():
    assert stretch(130.0, 140.0) == stretch(140.0, 130.0)


def test_no_entry_window():
    p = _pair(make_track(0), make_track(1, entry=None))
    assert p.reasons == [NO_ENTRY] and p.swap_bars is None


def test_no_exit_window_only_affects_a_first():
    a, b = make_track(0, exit=None), make_track(1)
    assert _pair(a, b).reasons == [NO_EXIT]
    assert _pair(b, a).valid


def test_fails_three():
    p = _pair(make_track(0, exit=None), make_track(1, bpm=100.0, entry=None))
    assert p.reasons == [TEMPO, NO_EXIT, NO_ENTRY]


@pytest.mark.parametrize(
    "exit, entry, expected",
    [((41, 50), (1, 6), 4), ((41, 58), (1, 16), 16), ((41, 50), (1, 16), 8)],
)
def test_swap_length_fits_both_windows(exit, entry, expected):
    p = _pair(make_track(0, exit=exit), make_track(1, entry=entry))
    assert p.swap_bars == expected


def test_swap_limited_by_bars_left():
    # A has 100 bars (last downbeat = bar 101); exit at bar 93 leaves 8 bars
    p = _pair(make_track(0, exit=(93, 100)), make_track(1))
    assert p.swap_bars == 8


def test_perfect_pair_scores_zero():
    assert _pair(make_track(0), make_track(1)).score == 0.0


def test_key_outweighs_swap_length():
    assert weighted_score(1.0, 0.0, 0.0, SC) > weighted_score(0.0, 1.0, 0.0, SC)


def test_louder_exit_than_entry_and_terms():
    a = make_track(0, key="8A", energy=[-10.0] * 40 + [-7.0] * 60)  # +3 dB from bar 41
    b = make_track(1, key="9A", entry=(1, 8))
    p = _pair(a, b)
    assert p.swap_bars == 8
    assert p.key_term == pytest.approx(0.25)
    assert p.swap_term == pytest.approx(0.5)
    assert p.energy_term == pytest.approx(0.5)
    assert p.score == pytest.approx(0.5 * 0.25 + 0.3 * 0.5 + 0.2 * 0.5)


def test_just_over_is_a_near_miss():
    p = _pair(make_track(0, bpm=130.0), make_track(1, bpm=140.8))  # ~4%
    assert not p.valid and p.near_miss == JUST_OVER


def test_half_tempo_is_flagged():
    p = _pair(make_track(0, bpm=130.0), make_track(1, bpm=65.0))
    assert not p.valid and p.near_miss == TEMPO_ERROR


def test_far_pair_is_not_a_near_miss():
    assert _pair(make_track(0, bpm=130.0), make_track(1, bpm=100.0)).near_miss is None


def test_broken_grid_at_the_entry():
    b = make_track(1, bpm=131.0, entry=(1, 8))
    b.downbeats = [i * 1.45 for i in range(8)] + [7 * 1.45 + i * 240 / 131 for i in range(1, 94)]
    p = evaluate_pair(make_track(0, bpm=131.0), b, 0.03, OPTIONS, SC, max_grid_drift_ms=50)
    assert p.swap_bars == 8
    assert p.grid_drift_ms > 50
    assert GRID_DRIFT in p.reasons and p.score is None


def test_steady_grids_pass():
    p = evaluate_pair(make_track(0, bpm=132.0), make_track(1, bpm=130.7), 0.03, OPTIONS, SC, 50)
    assert p.grid_drift_ms == pytest.approx(0, abs=1)
    assert p.valid
