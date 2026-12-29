"""The directed pair matrix: filters, transition choice, swap length, score.

Pure: works only on TrackAnalysis records. Builds on playlist_islands' pair helpers.
"""

from itertools import permutations

from experiments.playlist_fallback.config import STRICT, TransitionsConfig
from experiments.playlist_fallback.schema import BASS_SWAP, CUT, FallbackPair
from experiments.playlist_islands.config import ScoreConfig
from experiments.playlist_islands.pairs import (
    energy_term,
    grid_drift_ms,
    near_miss,
    relative_energy,
    stretch,
    weighted_score,
)
from experiments.playlist_islands.schema import (
    GRID_DRIFT,
    NO_ENTRY,
    NO_EXIT,
    TEMPO,
    TrackAnalysis,
)
from experiments.vocal_free_windows.mix import bars_left
from processing.edge_builder.cost import key_cost


def swap_bars(a: TrackAnalysis, b: TrackAnalysis, options: list[int]) -> int | None:
    """The longest option fitting A's exit window, B's entry window and A's remaining bars. An
    entry window shorter than the shortest option counts as that option."""
    if a.exit_window is None or b.entry_window is None:
        return None
    room = min(
        a.exit_window.length,
        max(b.entry_window.length, options[-1]),
        bars_left(a.downbeats, a.exit_bar),
    )
    return next((n for n in options if n <= room), None)


def _energy(
    a: TrackAnalysis, b: TrackAnalysis, b_bar: int, n_bars: int, score: ScoreConfig
) -> float:
    return energy_term(
        relative_energy(a, a.exit_bar, n_bars),
        relative_energy(b, b_bar, n_bars),
        score.energy_full_cost_db,
    )


def evaluate_pair(
    a: TrackAnalysis,
    b: TrackAnalysis,
    max_stretch: float,
    options: list[int],
    score: ScoreConfig,
    max_grid_drift_ms: float = float("inf"),
    transitions: TransitionsConfig = STRICT,
) -> FallbackPair:
    needed = stretch(a.bpm, b.bpm)
    result = FallbackPair(a=a.id, b=b.id, stretch=needed)
    cut = transitions.cut

    if needed > max_stretch:
        result.reasons.append(TEMPO)
        result.near_miss = near_miss(a.bpm, b.bpm, needed, max_stretch, score.near_miss_factor)
    if a.exit_window is None:
        result.reasons.append(NO_EXIT)
    if b.entry_window is None and not cut.when_no_entry:
        result.reasons.append(NO_ENTRY)

    result.key_term = key_cost(a.key, b.key, a.key_confidence, b.key_confidence)
    result.swap_bars = swap_bars(a, b, options)
    use_cut = a.exit_window is not None and b.entry_window is None and cut.when_no_entry
    if result.swap_bars is not None:
        result.transition = BASS_SWAP
        result.grid_drift_ms = grid_drift_ms(a, b, result.swap_bars)
        if result.grid_drift_ms > max_grid_drift_ms:
            if cut.when_grid_drift:
                use_cut = True
            else:
                result.reasons.append(GRID_DRIFT)
        result.swap_term = 1.0 - result.swap_bars / options[0]
        result.energy_term = _energy(a, b, b.entry_bar, result.swap_bars, score)

    if use_cut:
        result.transition = CUT
        result.swap_bars = 0
        result.cut_entry_bar = b.entry_bar or 1
        result.swap_term = 1.0
        result.energy_term = _energy(a, b, result.cut_entry_bar, options[-1], score)
    if result.valid:
        result.score = weighted_score(result.key_term, result.swap_term, result.energy_term, score)
        if use_cut:
            result.score += cut.penalty
    return result


def evaluate_all(
    tracks: list[TrackAnalysis],
    max_stretch: float,
    options: list[int],
    score: ScoreConfig,
    max_grid_drift_ms: float = float("inf"),
    transitions: TransitionsConfig = STRICT,
) -> dict[tuple[str, str], FallbackPair]:
    """Every ordered pair of distinct tracks, keyed `(a.id, b.id)`, in input order."""
    return {
        (a.id, b.id): evaluate_pair(
            a, b, max_stretch, options, score, max_grid_drift_ms, transitions
        )
        for a, b in permutations(tracks, 2)
    }
