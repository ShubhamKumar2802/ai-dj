"""Play time against the target: retrying a late exit, and where a chain's last track stops.

Pure: works on downbeats, windows and ladder steps, all in the track's own time. A track's
play runs from the downbeat where it enters (bar 1 without an entry) to the downbeat where its
outgoing transition starts.
"""

from experiments.playlist_coverage.ladder import find_exit
from experiments.vocal_free_windows.windows import Window


def play_s(downbeats: list[float], entry_bar: int, out_bar: int) -> float:
    return downbeats[out_bar - 1] - downbeats[entry_bar - 1]


def retry_late_exit(
    steps: list[list[Window]],
    downbeats: list[float],
    exit_after_bar: int,
    min_swap: int,
    entry: Window | None,
    lock_bar: int | None,
    exit_: Window | None,
    exit_step: int | None,
    target_s: float,
) -> tuple[Window | None, int | None, float | None]:
    """`(exit, step, over_s)`: the exit kept, its ladder step, and its play time when it is
    still past the target (else None). Each threshold's exit is tried in ladder order, and the
    first within the target wins."""
    if exit_ is None:
        return None, None, None
    entry_bar = entry.first_bar if entry else 1
    if play_s(downbeats, entry_bar, exit_.first_bar) <= target_s:
        return exit_, exit_step, None
    for n in range(len(steps)):
        w, _ = find_exit(steps[n : n + 1], downbeats, exit_after_bar, min_swap, entry, lock_bar)
        if w is not None and play_s(downbeats, entry_bar, w.first_bar) <= target_s:
            return w, n, None
    return exit_, exit_step, play_s(downbeats, entry_bar, exit_.first_bar)


def stop_bar(
    downbeats: list[float],
    entry_bar: int,
    target_s: float,
    exit_bar: int | None,
    min_bar: int,
) -> int | None:
    """Where a chain's last track starts its bridge or echo-out under the target: its exit
    window if that fits, else None if the whole track fits, else the last downbeat that keeps
    the play within the target. Never before `min_bar` (its incoming swap's end)."""
    if exit_bar is not None and play_s(downbeats, entry_bar, exit_bar) <= target_s:
        return exit_bar
    if downbeats[-1] - downbeats[entry_bar - 1] <= target_s:
        return None
    start = downbeats[entry_bar - 1]
    last = max(
        b for b in range(entry_bar, len(downbeats) + 1) if downbeats[b - 1] - start <= target_s
    )
    return max(last, min_bar)
