"""The track record with its ladder steps and play flags; the rest is playlist_islands' schema."""

from dataclasses import dataclass, field, fields

from experiments.playlist_islands.schema import TrackAnalysis
from experiments.vocal_free_windows.windows import Window

OUTRO = "outro"  # the mix's final echo-out; never a pair's transition


@dataclass
class CoverageTrack(TrackAnalysis):
    levels: list[float] = field(default_factory=list)  # vocal stem RMS per bar
    bar_times: list[tuple[float, float]] = field(default_factory=list)  # per bar, own time
    entry_step: int | None = None  # ladder index the entry window came from
    exit_step: int | None = None
    relaxed_windows: list[Window] = field(default_factory=list)  # used windows below step 0
    over_target_s: float | None = None  # play time, when its exit is still past the target
    half_time: bool = False
    detected_bpm: float | None = None  # before half-time

    def step_db(self, ladder: list[float], side: str) -> float | None:
        step = self.entry_step if side == "entry" else self.exit_step
        return None if step is None else ladder[step]


def from_analysis(base: TrackAnalysis, **changes) -> CoverageTrack:
    """`base` as a CoverageTrack, with `changes` applied."""
    values = {f.name: getattr(base, f.name) for f in fields(TrackAnalysis)}
    return CoverageTrack(**{**values, **changes})
