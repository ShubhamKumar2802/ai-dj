"""The directed pair matrix: playlist_fallback's pairs plus the vocal term for relaxed windows.

Pure: works only on track records. The term is added after playlist_islands' weighted score, so
the weight checks there stay as they are, and it never turns a valid pair invalid.
"""

from dataclasses import dataclass
from itertools import permutations

from experiments.playlist_coverage.schema import CoverageTrack
from experiments.playlist_fallback.config import STRICT, TransitionsConfig
from experiments.playlist_fallback.pairs import evaluate_pair as fallback_pair
from experiments.playlist_fallback.schema import FallbackPair
from experiments.playlist_islands.config import ScoreConfig


@dataclass
class CoveragePair(FallbackPair):
    vocal_term: float | None = None  # None on an invalid pair


def vocal_term(a: CoverageTrack, b: CoverageTrack, ladder_steps: int) -> float:
    """How far down the ladder A's exit or B's entry came, the larger of the two: 0 at the
    first threshold, 1 at the last."""
    if ladder_steps < 2:
        return 0.0
    step = max(a.exit_step or 0, b.entry_step or 0)
    return step / (ladder_steps - 1)


def evaluate_pair(
    a: CoverageTrack,
    b: CoverageTrack,
    max_stretch: float,
    options: list[int],
    score: ScoreConfig,
    ladder_steps: int,
    vocal_weight: float,
    max_grid_drift_ms: float = float("inf"),
    transitions: TransitionsConfig = STRICT,
) -> CoveragePair:
    pair = CoveragePair(
        **vars(fallback_pair(a, b, max_stretch, options, score, max_grid_drift_ms, transitions))
    )
    if pair.valid:
        pair.vocal_term = vocal_term(a, b, ladder_steps)
        if pair.vocal_term:
            pair.score += vocal_weight * pair.vocal_term
    return pair


def evaluate_all(
    tracks: list[CoverageTrack],
    max_stretch: float,
    options: list[int],
    score: ScoreConfig,
    ladder_steps: int,
    vocal_weight: float,
    max_grid_drift_ms: float = float("inf"),
    transitions: TransitionsConfig = STRICT,
) -> dict[tuple[str, str], CoveragePair]:
    """Every ordered pair of distinct tracks, keyed `(a.id, b.id)`, in input order."""
    return {
        (a.id, b.id): evaluate_pair(
            a,
            b,
            max_stretch,
            options,
            score,
            ladder_steps,
            vocal_weight,
            max_grid_drift_ms,
            transitions,
        )
        for a, b in permutations(tracks, 2)
    }
