"""Hand-built CoverageTrack records for the pure-module tests (no audio)."""

from experiments.playlist_coverage.schema import CoverageTrack, from_analysis
from tests.experiments.playlist_islands.fixtures import make_track


def make(
    index: int, entry_step: int | None = 0, exit_step: int | None = 0, **kwargs
) -> CoverageTrack:
    """`make_track(index, **kwargs)` as a CoverageTrack, its windows from the given steps."""
    base = make_track(index, **kwargs)
    return from_analysis(
        base,
        entry_step=entry_step if base.entry_window else None,
        exit_step=exit_step if base.exit_window else None,
    )
