import pytest

from experiments.playlist_coverage.pairs import evaluate_all, evaluate_pair, vocal_term
from experiments.playlist_fallback.pairs import evaluate_pair as fallback_pair
from experiments.playlist_islands.config import ScoreConfig
from tests.experiments.playlist_coverage.fixtures import make
from tests.experiments.playlist_islands.fixtures import OPTIONS, SCORE

SC = ScoreConfig(**SCORE)


def test_exit_at_the_last_threshold_adds_the_full_weight():
    a, b = make(0, exit_step=2), make(1, entry_step=0)
    base = fallback_pair(a, b, 0.03, OPTIONS, SC)
    pair = evaluate_pair(a, b, 0.03, OPTIONS, SC, ladder_steps=3, vocal_weight=0.3)
    assert pair.vocal_term == 1.0
    assert pair.score == pytest.approx(base.score + 0.3)


def test_larger_side_counts():
    a, b = make(0, exit_step=1), make(1, entry_step=2)
    assert vocal_term(a, b, 3) == 1.0
    assert vocal_term(make(0, exit_step=1), make(1), 3) == 0.5


def test_no_relaxed_window_scores_as_fallback():
    a, b = make(0), make(1)
    base = fallback_pair(a, b, 0.03, OPTIONS, SC)
    pair = evaluate_pair(a, b, 0.03, OPTIONS, SC, ladder_steps=3, vocal_weight=0.3)
    assert pair.vocal_term == 0.0
    assert pair.score == base.score


def test_invalid_pair_unchanged():
    a, b = make(0, bpm=100.0, exit_step=2), make(1, bpm=130.0)
    pair = evaluate_pair(a, b, 0.03, OPTIONS, SC, ladder_steps=3, vocal_weight=0.3)
    assert not pair.valid and pair.score is None and pair.vocal_term is None


def test_one_step_ladder_gives_zero():
    a, b = make(0, exit_step=0), make(1)
    assert vocal_term(a, b, 1) == 0.0


def test_evaluate_all_is_every_ordered_pair():
    tracks = [make(0), make(1), make(2)]
    pairs = evaluate_all(tracks, 0.03, OPTIONS, SC, 3, 0.3)
    assert list(pairs) == [(a.id, b.id) for a in tracks for b in tracks if a is not b]
