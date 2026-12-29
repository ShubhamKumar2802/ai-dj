"""Entry and exit windows under the switchable rules, over windows and downbeats only.

Bars are numbered from 1, as in vocal_free_windows. A short entry window always gets the
shortest swap, so a track's exit has to wait for that swap as well as for the window's end.
"""

from dataclasses import replace

from experiments.playlist_fallback.config import STRICT, TransitionsConfig
from experiments.playlist_islands.schema import TrackAnalysis
from experiments.vocal_free_windows.mix import bars_left
from experiments.vocal_free_windows.windows import Window

WINDOW = "window"
TRIMMED = "trimmed"
SHORT_INTRO = "short intro"
NONE = "none"


def _from_lock(w: Window, lock: int, downbeats: list[float], trim: bool) -> Window | None:
    """`w` as an entry candidate: whole if it starts at or after the lock bar, else from the
    lock bar when trimming, else nothing."""
    if w.first_bar >= lock:
        return w
    if not trim or lock > w.last_bar:
        return None
    return Window(lock, w.last_bar, downbeats[lock - 1], w.end_s)


def entry_window(
    windows: list[Window],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    lock_bar: int | None,
    trim: bool = False,
    short_intro: bool = False,
) -> Window | None:
    """The earliest window of at least `min_swap` bars starting by `exit_after_bar`; failing
    that, with `short_intro`, the earliest of at least half that."""
    if lock_bar is None:
        return None
    candidates = [c for w in windows if (c := _from_lock(w, lock_bar, downbeats, trim))]
    candidates = [c for c in candidates if c.first_bar <= exit_after_bar]
    for shortest in (min_swap, min_swap // 2) if short_intro else (min_swap,):
        for c in candidates:
            if c.length >= shortest:
                return c
    return None


def exit_window(
    windows: list[Window],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    entry: Window | None,
    lock_bar: int | None,
) -> Window | None:
    """The earliest window of at least `min_swap` bars starting at or after the grid lock bar,
    after `exit_after_bar`, and after `entry` and its incoming swap have finished, with at
    least `min_swap` whole bars left from its first bar."""
    if lock_bar is None:
        return None
    entry_end = max(entry.last_bar, entry.first_bar + min_swap - 1) if entry else 0
    for w in windows:
        if (
            w.length >= min_swap
            and w.first_bar >= lock_bar
            and w.first_bar > exit_after_bar
            and w.first_bar > entry_end
            and bars_left(downbeats, w.first_bar) >= min_swap
        ):
            return w
    return None


def apply_rules(
    track: TrackAnalysis,
    exit_after_bar: int,
    min_swap: int,
    transitions: TransitionsConfig = STRICT,
) -> TrackAnalysis:
    """A copy of an analysed track with its entry and exit windows under these rules."""
    entry = entry_window(
        track.windows,
        track.downbeats,
        exit_after_bar,
        min_swap,
        track.grid_lock_bar,
        transitions.trim_entry_to_grid_lock,
        transitions.short_intro_entry,
    )
    exit_ = exit_window(
        track.windows, track.downbeats, exit_after_bar, min_swap, entry, track.grid_lock_bar
    )
    return replace(track, entry_window=entry, exit_window=exit_)


def entry_type(track: TrackAnalysis, min_swap: int) -> str:
    entry = track.entry_window
    if entry is None:
        return NONE
    if entry.length < min_swap:
        return SHORT_INTRO
    return WINDOW if entry in track.windows else TRIMMED
