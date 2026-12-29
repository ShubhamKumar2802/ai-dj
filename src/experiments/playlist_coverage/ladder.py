"""Entry and exit windows down a threshold ladder, under playlist_fallback's entry rules.

Pure: works on per-bar vocal levels and bar times, no audio. Each side keeps the first window
the ladder gives it, and records the ladder step it came from (0 = the first threshold).
"""

from dataclasses import dataclass

from experiments.playlist_fallback.config import STRICT, TransitionsConfig
from experiments.playlist_fallback.entry_rules import entry_window, exit_window
from experiments.vocal_free_windows.windows import Window, find_windows


@dataclass(frozen=True)
class Sides:
    entry: Window | None
    entry_step: int | None
    exit: Window | None
    exit_step: int | None


def windows_by_step(
    levels: list[float],
    bar_times: list[tuple[float, float]],
    ladder: list[float],
    floor_dbfs: float,
    min_bars: int,
) -> list[list[Window]]:
    return [find_windows(levels, bar_times, th, floor_dbfs, min_bars) for th in ladder]


def find_entry(
    steps: list[list[Window]],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    lock_bar: int | None,
    transitions: TransitionsConfig = STRICT,
) -> tuple[Window | None, int | None]:
    for n, windows in enumerate(steps):
        w = entry_window(
            windows,
            downbeats,
            exit_after_bar,
            min_swap,
            lock_bar,
            transitions.trim_entry_to_grid_lock,
            transitions.short_intro_entry,
        )
        if w is not None:
            return w, n
    return None, None


def find_exit(
    steps: list[list[Window]],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    entry: Window | None,
    lock_bar: int | None,
) -> tuple[Window | None, int | None]:
    for n, windows in enumerate(steps):
        w = exit_window(windows, downbeats, exit_after_bar, min_swap, entry, lock_bar)
        if w is not None:
            return w, n
    return None, None


def ladder_sides(
    steps: list[list[Window]],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    lock_bar: int | None,
    transitions: TransitionsConfig = STRICT,
) -> Sides:
    """The entry first, then the exit given that entry. A one-step ladder gives exactly
    `entry_rules.apply_rules`' windows."""
    entry, entry_step = find_entry(
        steps, downbeats, exit_after_bar, min_swap, lock_bar, transitions
    )
    exit_, exit_step = find_exit(steps, downbeats, exit_after_bar, min_swap, entry, lock_bar)
    return Sides(entry, entry_step, exit_, exit_step)


def relaxed(sides: Sides) -> list[Window]:
    """The windows used that came from below the first threshold."""
    return [
        w
        for w, step in ((sides.entry, sides.entry_step), (sides.exit, sides.exit_step))
        if w is not None and step
    ]
