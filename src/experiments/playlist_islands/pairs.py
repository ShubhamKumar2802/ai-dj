"""The directed pair matrix: tempo and window filters, swap length, ranking terms, score,
near-misses.

Pure: works only on TrackAnalysis records, so it is tested with small hand-built tracks.
"""

from itertools import permutations

import numpy as np

from experiments.playlist_islands.config import ScoreConfig
from experiments.playlist_islands.schema import (
    GRID_DRIFT,
    JUST_OVER,
    NO_ENTRY,
    NO_EXIT,
    TEMPO,
    TEMPO_ERROR,
    PairResult,
    TrackAnalysis,
)
from experiments.playlist_islands.tempo import chain_tempo, remaining_drift_ms, time_scale
from experiments.vocal_free_windows.mix import bars_left
from processing.edge_builder.cost import key_cost


def stretch(bpm_a: float, bpm_b: float) -> float:
    """How far each track moves when both meet at 2·lo·hi/(lo+hi): (hi − lo)/(hi + lo)."""
    lo, hi = sorted((bpm_a, bpm_b))
    return (hi - lo) / (hi + lo)


def swap_bars(a: TrackAnalysis, b: TrackAnalysis, options: list[int]) -> int | None:
    """The longest option fitting A's exit window, B's entry window and A's remaining bars."""
    if a.exit_window is None or b.entry_window is None:
        return None
    room = min(
        a.exit_window.length, b.entry_window.length, bars_left(a.downbeats, a.exit_bar)
    )
    return next((n for n in options if n <= room), None)


def grid_drift_ms(a: TrackAnalysis, b: TrackAnalysis, n_bars: int) -> float:
    """Remaining drift over the swap with both tracks stretched to their shared tempo."""
    tempo = chain_tempo([a.bpm, b.bpm])
    return remaining_drift_ms(
        a.downbeats, a.exit_bar, time_scale(a.bpm, tempo),
        b.downbeats, b.entry_bar, time_scale(b.bpm, tempo), n_bars,
    )


def relative_energy(track: TrackAnalysis, first_bar: int, n_bars: int) -> float:
    """Mean per-bar LUFS over `n_bars` from `first_bar`, relative to the track's own
    integrated LUFS (what the listener hears after loudness matching)."""
    bars = track.energy[first_bar - 1 : first_bar - 1 + n_bars]
    return float(np.mean(bars)) - track.lufs if bars else 0.0


def energy_term(rel_a: float, rel_b: float, full_cost_db: float) -> float:
    return min(1.0, abs(rel_a - rel_b) / full_cost_db)


def weighted_score(key: float, swap: float, energy: float, score: ScoreConfig) -> float:
    w = score.weights
    return (w.key * key + w.swap * swap + w.energy * energy) / w.total


def near_miss(bpm_a: float, bpm_b: float, needed: float, limit: float, factor: float) -> str | None:
    """Why a tempo-filtered pair is worth a look, or None."""
    if needed <= factor * limit:
        return JUST_OVER
    if min(stretch(bpm_a, 2 * bpm_b), stretch(bpm_a, bpm_b / 2)) <= limit:
        return TEMPO_ERROR
    return None


def evaluate_pair(
    a: TrackAnalysis,
    b: TrackAnalysis,
    max_stretch: float,
    options: list[int],
    score: ScoreConfig,
    max_grid_drift_ms: float = float("inf"),
) -> PairResult:
    needed = stretch(a.bpm, b.bpm)
    result = PairResult(a=a.id, b=b.id, stretch=needed)

    if needed > max_stretch:
        result.reasons.append(TEMPO)
        result.near_miss = near_miss(a.bpm, b.bpm, needed, max_stretch, score.near_miss_factor)
    if a.exit_window is None:
        result.reasons.append(NO_EXIT)
    if b.entry_window is None:
        result.reasons.append(NO_ENTRY)

    result.key_term = key_cost(a.key, b.key, a.key_confidence, b.key_confidence)
    result.swap_bars = swap_bars(a, b, options)
    if result.swap_bars is not None:
        result.grid_drift_ms = grid_drift_ms(a, b, result.swap_bars)
        if result.grid_drift_ms > max_grid_drift_ms:
            result.reasons.append(GRID_DRIFT)
        result.swap_term = 1.0 - result.swap_bars / options[0]
        result.energy_term = energy_term(
            relative_energy(a, a.exit_bar, result.swap_bars),
            relative_energy(b, b.entry_bar, result.swap_bars),
            score.energy_full_cost_db,
        )
    if result.valid:
        result.score = weighted_score(
            result.key_term, result.swap_term, result.energy_term, score
        )
    return result


def evaluate_all(
    tracks: list[TrackAnalysis],
    max_stretch: float,
    options: list[int],
    score: ScoreConfig,
    max_grid_drift_ms: float = float("inf"),
) -> dict[tuple[str, str], PairResult]:
    """Every ordered pair of distinct tracks, keyed `(a.id, b.id)`, in input order."""
    return {
        (a.id, b.id): evaluate_pair(a, b, max_stretch, options, score, max_grid_drift_ms)
        for a, b in permutations(tracks, 2)
    }
