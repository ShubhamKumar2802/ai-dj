import pytest

from experiments.playlist_fallback.config import STRICT
from experiments.playlist_fallback.entry_rules import (
    SHORT_INTRO,
    TRIMMED,
    WINDOW,
    apply_rules,
    entry_type,
    entry_window,
    exit_window,
)
from experiments.playlist_islands.track_rules import entry_window as strict_entry
from experiments.playlist_islands.track_rules import exit_window as strict_exit
from tests.experiments.playlist_islands.fixtures import make_track
from tests.experiments.playlist_islands.fixtures import window as _w

DOWNBEATS = [i * 2.0 for i in range(101)]  # 100 bars of 2 s


def _entry(windows, lock=1, trim=False, short=False):
    return entry_window(windows, DOWNBEATS, 32, 4, lock, trim, short)


def test_window_before_lock_without_trim():
    assert _entry([_w(1, 4), _w(20, 25)], lock=5) == _w(20, 25)


def test_trimmed_to_the_lock_bar():
    entry = _entry([_w(1, 16)], lock=2, trim=True)
    assert (entry.first_bar, entry.last_bar) == (2, 16)
    assert entry.start_s == DOWNBEATS[1] and entry.end_s == _w(1, 16).end_s


def test_too_short_after_trimming():
    assert _entry([_w(1, 7), _w(40, 47)], lock=6, trim=True) is None


def test_window_entirely_before_lock_is_not_trimmed():
    assert _entry([_w(1, 4)], lock=5, trim=True) is None


def test_full_window_preferred_over_earlier_short_one():
    assert _entry([_w(3, 4), _w(10, 15)], short=True) == _w(10, 15)


def test_short_intro():
    assert _entry([_w(1, 3), _w(40, 47)], short=True) == _w(1, 3)
    assert _entry([_w(1, 3), _w(40, 47)]) is None


def test_short_intro_needs_half_the_shortest_swap():
    assert _entry([_w(1, 1)], short=True) is None


def test_trim_and_short_intro_together():
    entry = _entry([_w(1, 7)], lock=6, trim=True, short=True)
    assert (entry.first_bar, entry.last_bar) == (6, 7)


def test_no_lock_means_no_entry():
    assert _entry([_w(1, 8)], lock=None, trim=True, short=True) is None


def test_trimmed_past_the_exit_bar():
    assert _entry([_w(1, 40)], lock=33, trim=True) is None


def test_short_entry_swap_still_running():
    entry = _w(31, 32)
    windows = [entry, _w(33, 40), _w(45, 50)]
    assert exit_window(windows, DOWNBEATS, 32, 4, entry, 1) == _w(45, 50)


def test_exit_right_after_the_running_swap():
    entry = _w(31, 32)
    windows = [entry, _w(35, 40)]
    assert exit_window(windows, DOWNBEATS, 32, 4, entry, 1) == _w(35, 40)


CASES = [
    ([_w(1, 4), _w(20, 25), _w(40, 47)], 5),
    ([_w(3, 4), _w(10, 15), _w(40, 47)], 1),
    ([_w(1, 8), _w(41, 42), _w(57, 63)], 1),
    ([_w(30, 40), _w(45, 50)], 1),
    ([_w(99, 100)], 1),
    ([_w(1, 8), _w(40, 48)], None),
]


@pytest.mark.parametrize("windows, lock", CASES)
def test_strict_rules_match_playlist_islands(windows, lock):
    track = make_track(0)
    track.downbeats = DOWNBEATS
    track.windows = windows
    track.grid_lock_bar = lock
    ruled = apply_rules(track, 32, 4, STRICT)

    entry = strict_entry(windows, 32, 4, lock)
    assert ruled.entry_window == entry
    assert ruled.exit_window == strict_exit(windows, DOWNBEATS, 32, 4, entry, lock)


def test_apply_rules_leaves_the_original_alone():
    track = make_track(0, entry=(1, 16))
    entry = track.entry_window
    apply_rules(track, 32, 4, STRICT.model_copy(update={"short_intro_entry": True}))
    assert track.entry_window == entry


def test_entry_types():
    track = make_track(0)
    assert entry_type(track, 4) == WINDOW
    track.entry_window = _w(2, 16)
    assert entry_type(track, 4) == TRIMMED
    track.entry_window = _w(1, 3)
    assert entry_type(track, 4) == SHORT_INTRO
    track.entry_window = None
    assert entry_type(track, 4) == "none"
