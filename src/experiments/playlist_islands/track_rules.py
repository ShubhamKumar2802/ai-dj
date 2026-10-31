"""Per-track grid lock bar, entry window and exit window, over windows and downbeats only.

Bars are numbered from 1 (bar N starts at the Nth downbeat), as in vocal_free_windows. The
exit starts after the entry window ends, and an incoming swap is never longer than the entry
window, so a middle track's incoming swap always finishes before its outgoing one starts.
"""

from experiments.vocal_free_windows.mix import bars_left
from experiments.vocal_free_windows.windows import Window


def grid_lock_bar(
    downbeats: list[float], bpm: float, lock_bars: int, tolerance: float
) -> int | None:
    """The first bar k from which bars k .. k+lock_bars-1 are each within `tolerance` of the
    bar length the BPM implies (four beats); None if the grid never locks."""
    expected = 240.0 / bpm
    lengths = [b - a for a, b in zip(downbeats, downbeats[1:])]  # lengths[i] = bar i+1
    for start in range(len(lengths) - lock_bars + 1):
        run = lengths[start : start + lock_bars]
        if all(abs(n - expected) <= tolerance * expected for n in run):
            return start + 1
    return None


def entry_window(
    windows: list[Window], exit_after_bar: int, min_swap: int, lock_bar: int | None
) -> Window | None:
    """The earliest window of at least `min_swap` bars starting at or after the grid lock bar
    and by `exit_after_bar`."""
    if lock_bar is None:
        return None
    for w in windows:
        if w.length >= min_swap and lock_bar <= w.first_bar <= exit_after_bar:
            return w
    return None


def exit_window(
    windows: list[Window],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    entry: Window | None,
    lock_bar: int | None,
) -> Window | None:
    """The earliest window of at least `min_swap` bars starting at or after the grid lock
    bar, after `exit_after_bar` and after `entry` ends, with at least `min_swap` whole bars
    left from its first bar."""
    if lock_bar is None:
        return None
    for w in windows:
        if (
            w.length >= min_swap
            and w.first_bar >= lock_bar
            and w.first_bar > exit_after_bar
            and (entry is None or w.first_bar > entry.last_bar)
            and bars_left(downbeats, w.first_bar) >= min_swap
        ):
            return w
    return None
