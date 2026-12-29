"""A half-time view of a track's bar grid, for a likely double-tempo detection.

Pure: works on BPM, downbeats, per-bar energy and bar times. Each half-time bar spans two
detected bars, starting at the first downbeat; an odd last bar stays on its own.
"""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class HalfTime:
    bpm: float
    downbeats: list[float]
    energy: list[float]  # per half-time bar, LUFS
    bar_times: list[tuple[float, float]]  # per half-time bar, (start, end)


def is_half_time(bpm: float, above_bpm: float | None) -> bool:
    return above_bpm is not None and bpm > above_bpm


def _power_mean_lufs(values: list[float]) -> float:
    return float(10 * np.log10(np.mean([10 ** (v / 10) for v in values])))


def half_time(
    bpm: float,
    downbeats: list[float],
    energy: list[float],
    bar_times: list[tuple[float, float]],
) -> HalfTime:
    pairs = [bar_times[i : i + 2] for i in range(0, len(bar_times), 2)]
    return HalfTime(
        bpm=bpm / 2,
        downbeats=list(downbeats[0::2]),
        energy=[_power_mean_lufs(energy[i : i + 2]) for i in range(0, len(energy), 2)],
        bar_times=[(p[0][0], p[-1][1]) for p in pairs],
    )
