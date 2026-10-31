"""Hand-built TrackAnalysis records for the pure-module tests (no audio)."""

from experiments.playlist_islands.schema import TrackAnalysis
from experiments.vocal_free_windows.windows import Window

SCORE = {
    "weights": {"key": 0.5, "swap": 0.3, "energy": 0.2},
    "energy_full_cost_db": 6.0,
    "near_miss_factor": 2,
}
OPTIONS = [16, 8, 4]


def window(first: int, last: int, bar_s: float = 2.0) -> Window:
    return Window(first, last, (first - 1) * bar_s, last * bar_s)


def make_track(
    index: int,
    bpm: float = 130.0,
    key: str | None = "8A",
    key_confidence: float | None = 1.0,
    n_bars: int = 100,
    entry: tuple[int, int] | None = (1, 16),
    exit: tuple[int, int] | None = (41, 56),
    lufs: float = -10.0,
    energy: list[float] | None = None,
) -> TrackAnalysis:
    bar_s = 240.0 / bpm
    entry_w = window(*entry, bar_s) if entry else None
    exit_w = window(*exit, bar_s) if exit else None
    return TrackAnalysis(
        index=index,
        id=f"t{index}",
        name=f"Track {index}",
        path=f"t{index}.mp3",
        duration=n_bars * bar_s + 1.0,
        bpm=bpm,
        downbeats=[i * bar_s for i in range(n_bars + 1)],
        key=key,
        key_confidence=key_confidence,
        lufs=lufs,
        energy=energy if energy is not None else [lufs] * n_bars,
        windows=[w for w in (entry_w, exit_w) if w],
        cutoff_db=-30.0,
        grid_lock_bar=1,
        entry_window=entry_w,
        exit_window=exit_w,
    )
