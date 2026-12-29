from dataclasses import replace

from experiments.playlist_coverage.ladder import ladder_sides, relaxed, windows_by_step
from experiments.playlist_fallback.config import STRICT, TransitionsConfig
from experiments.playlist_fallback.entry_rules import apply_rules
from tests.experiments.playlist_islands.fixtures import make_track

BAR_S = 2.0
LOUD = 1.0  # loud singing; p95 of a mostly-loud stem
EXIT_AFTER, MIN_SWAP = 32, 4
LADDER = [12, 10, 8]


def _db(db):
    return LOUD * 10 ** (db / 20)


def _levels(n_bars, quiet):
    """`quiet`: {(first, last): dB below loud singing}; every other bar is loud."""
    levels = [LOUD] * n_bars
    for (first, last), db in quiet.items():
        for bar in range(first, last + 1):
            levels[bar - 1] = _db(-db)
    return levels


def _times(n_bars):
    return [(i * BAR_S, (i + 1) * BAR_S) for i in range(n_bars)]


def _downbeats(n_bars):
    return [i * BAR_S for i in range(n_bars + 1)]


def _sides(levels, ladder=LADDER, transitions=STRICT):
    n = len(levels)
    steps = windows_by_step(levels, _times(n), ladder, -60, 2)
    return ladder_sides(steps, _downbeats(n), EXIT_AFTER, MIN_SWAP, 1, transitions)


def test_missing_exit_opens_at_8_db():
    # entry 20 dB down at 12 dB; the only exit candidate sits 9 dB down: closed at 12 and 10
    levels = _levels(100, {(1, 8): 20, (50, 57): 9})
    sides = _sides(levels)
    assert (sides.entry.first_bar, sides.entry_step) == (1, 0)
    assert (sides.exit.first_bar, sides.exit_step) == (50, 2)
    assert relaxed(sides) == [sides.exit]


def test_windows_at_the_first_threshold_unchanged():
    levels = _levels(100, {(1, 8): 20, (50, 57): 20, (40, 45): 9})
    sides = _sides(levels)
    assert (sides.entry_step, sides.exit_step) == (0, 0)
    assert sides.exit.first_bar == 50  # the 9 dB bars 40-45 are never considered
    assert relaxed(sides) == []


def test_never_opens():
    levels = _levels(100, {(1, 8): 20, (50, 57): 5})
    sides = _sides(levels)
    assert sides.exit is None and sides.exit_step is None


def test_entry_retried_independently_of_exit():
    levels = _levels(100, {(1, 8): 11, (50, 57): 20})
    sides = _sides(levels)
    assert (sides.entry_step, sides.exit_step) == (1, 0)


def test_one_step_ladder_matches_apply_rules():
    transitions = TransitionsConfig(
        trim_entry_to_grid_lock=True, short_intro_entry=True, cut=STRICT.cut
    )
    cases = [
        {(1, 8): 20, (50, 57): 20},
        {(3, 4): 20, (60, 70): 15},
        {(1, 8): 9, (50, 57): 20},
        {(40, 60): 14},
    ]
    for quiet in cases:
        levels = _levels(100, quiet)
        steps = windows_by_step(levels, _times(100), [12], -60, 2)
        track = replace(make_track(0, bpm=120.0, n_bars=100), windows=steps[0])
        expected = apply_rules(track, EXIT_AFTER, MIN_SWAP, transitions)
        sides = ladder_sides(steps, track.downbeats, EXIT_AFTER, MIN_SWAP, 1, transitions)
        assert (sides.entry, sides.exit) == (expected.entry_window, expected.exit_window)
