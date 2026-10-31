"""Plain records shared by the pure modules (pairs, islands, tempo, report) — no audio."""

from dataclasses import dataclass, field

from experiments.vocal_free_windows.windows import Window

TEMPO = "tempo too far"
NO_EXIT = "no exit window"
NO_ENTRY = "no entry window"
GRID_DRIFT = "grid drift"
JUST_OVER = "just over the stretch limit"
TEMPO_ERROR = "possible half/double-tempo error"


@dataclass
class TrackAnalysis:
    index: int  # position in the input; breaks ties
    id: str
    name: str
    path: str
    duration: float
    bpm: float
    downbeats: list[float]
    key: str | None
    key_confidence: float | None
    lufs: float
    energy: list[float]  # per-bar LUFS, aligned with bars (bar N = energy[N - 1])
    windows: list[Window]
    cutoff_db: float
    grid_lock_bar: int | None  # first bar of a steady beat grid; None: never locks
    entry_window: Window | None  # None: can only open a chain
    exit_window: Window | None  # None: can only close a chain
    chart_path: str | None = None

    @property
    def entry_bar(self) -> int | None:
        return self.entry_window.first_bar if self.entry_window else None

    @property
    def exit_bar(self) -> int | None:
        return self.exit_window.first_bar if self.exit_window else None


@dataclass
class TrackFailure:
    path: str
    reason: str


@dataclass
class PairResult:
    a: str  # track ids
    b: str
    stretch: float  # how far each track moves to meet at a shared tempo
    reasons: list[str] = field(default_factory=list)  # every filter failed; empty = valid
    near_miss: str | None = None  # JUST_OVER / TEMPO_ERROR, only for tempo failures
    swap_bars: int | None = None  # None without both windows
    grid_drift_ms: float | None = None  # over the swap, at the pair's shared tempo
    key_term: float | None = None
    swap_term: float | None = None
    energy_term: float | None = None
    score: float | None = None  # valid pairs only

    @property
    def valid(self) -> bool:
        return not self.reasons
