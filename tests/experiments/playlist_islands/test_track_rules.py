from experiments.playlist_islands.track_rules import entry_window, exit_window, grid_lock_bar
from tests.experiments.playlist_islands.fixtures import window as _w

DOWNBEATS = [i * 2.0 for i in range(101)]  # 100 bars


def test_sung_opening_entry_skips_short_gap():
    assert entry_window([_w(3, 4), _w(10, 15), _w(40, 47)], 32, 4, 1) == _w(10, 15)


def test_instrumental_intro_entry():
    assert entry_window([_w(1, 8), _w(40, 47)], 32, 4, 1) == _w(1, 8)


def test_no_early_window():
    assert entry_window([_w(3, 4), _w(40, 47)], 32, 4, 1) is None


def test_short_gap_skipped_for_exit():
    windows = [_w(1, 8), _w(41, 42), _w(57, 63)]
    assert exit_window(windows, DOWNBEATS, 32, 4, _w(1, 8), 1) == _w(57, 63)


def test_no_exit_window():
    assert exit_window([_w(1, 8), _w(41, 43)], DOWNBEATS, 32, 4, _w(1, 8), 1) is None


def test_exit_starts_after_entry_ends():
    # entry runs past bar 32, so a window inside it can't be the exit
    windows = [_w(30, 40), _w(45, 50)]
    entry = entry_window(windows, 32, 4, 1)
    assert entry == _w(30, 40)
    assert exit_window(windows, DOWNBEATS, 32, 4, entry, 1) == _w(45, 50)


def test_exit_needs_bars_left():
    # last downbeat is bar 101: a window starting at bar 99 leaves 2 bars
    assert exit_window([_w(99, 100)], DOWNBEATS, 32, 2, None, 1) == _w(99, 100)
    assert exit_window([_w(99, 100)], DOWNBEATS, 32, 4, None, 1) is None


def _downbeats(lengths):
    out = [0.0]
    for n in lengths:
        out.append(out[-1] + n)
    return out


def test_short_opening_bars_lock_at_bar_5():
    lengths = [1.49, 1.50, 1.39, 1.53] + [1.745] * 20
    assert grid_lock_bar(_downbeats(lengths), 136.7, 4, 0.05) == 5


def test_steady_from_the_start():
    assert grid_lock_bar(_downbeats([1.76] * 20), 136.7, 4, 0.05) == 1


def test_never_locks_gives_no_windows():
    downbeats = _downbeats([1.4] * 60)
    lock = grid_lock_bar(downbeats, 136.7, 4, 0.05)
    assert lock is None
    assert entry_window([_w(1, 8)], 32, 4, lock) is None
    assert exit_window([_w(40, 48)], downbeats, 32, 4, None, lock) is None


def test_window_before_the_grid_locks():
    assert entry_window([_w(1, 4), _w(20, 25)], 32, 4, 5) == _w(20, 25)
