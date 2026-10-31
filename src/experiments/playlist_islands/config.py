"""ExperimentConfig, loaded from config.yaml.

Every field is required and unknown keys are errors, the convention the other experiments
follow. The separator and windows sections reuse vocal_free_windows' models, so the two
experiments read the same settings the same way and share cached stems.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from experiments.vocal_free_windows.config import SeparatorConfig, WindowsConfig

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aiff"}


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Weights(_Section):
    key: float = Field(ge=0)
    swap: float = Field(ge=0)
    energy: float = Field(ge=0)

    @model_validator(mode="after")
    def _key_largest(self) -> "Weights":
        if self.key <= max(self.swap, self.energy):
            raise ValueError("score.weights.key must be larger than swap and energy")
        return self

    @property
    def total(self) -> float:
        return self.key + self.swap + self.energy


class GridConfig(_Section):
    lock_bars: int = Field(ge=1)
    tolerance: float = Field(gt=0, lt=1)
    max_drift_ms: float = Field(gt=0)


class ScoreConfig(_Section):
    weights: Weights
    energy_full_cost_db: float = Field(gt=0)
    near_miss_factor: float = Field(gt=1)


class ExperimentConfig(_Section):
    outputs_dir: str
    tracks_dir: str | None
    tracks: list[str] | None
    separator: SeparatorConfig
    windows: WindowsConfig
    grid: GridConfig
    exit_after_bar: int = Field(ge=0)
    swap_bars_options: list[int] = Field(min_length=1)
    crossover_hz: float = Field(gt=0)
    max_stretches: list[float] = Field(min_length=1)
    score: ScoreConfig
    max_island_tracks: int = Field(ge=2)
    peak_dbfs: float = Field(le=0)

    @field_validator("swap_bars_options")
    @classmethod
    def _options(cls, value: list[int]) -> list[int]:
        if any(v < 2 or v % 2 for v in value):
            raise ValueError(
                "swap_bars_options must be even (the bass swaps on the halfway downbeat)"
            )
        if value != sorted(value, reverse=True) or len(set(value)) != len(value):
            raise ValueError("swap_bars_options must be strictly descending")
        return value

    @field_validator("max_stretches")
    @classmethod
    def _stretches(cls, value: list[float]) -> list[float]:
        if any(not 0 < v < 1 for v in value):
            raise ValueError("max_stretches must each be between 0 and 1 (e.g. 0.03 = 3%)")
        return value

    @property
    def min_swap_bars(self) -> int:
        return self.swap_bars_options[-1]

    @property
    def max_swap_bars(self) -> int:
        return self.swap_bars_options[0]

    @model_validator(mode="after")
    def _checks(self) -> "ExperimentConfig":
        if (self.tracks_dir is None) == (self.tracks is None):
            raise ValueError("set exactly one of tracks_dir and tracks")
        return self

    def track_paths(self) -> list[str]:
        """The configured list as given, or every audio file in `tracks_dir`, sorted."""
        if self.tracks is not None:
            return list(self.tracks)
        return sorted(
            str(p) for p in Path(self.tracks_dir).iterdir()
            if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
        )


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> ExperimentConfig:
    with Path(path).open() as f:
        return ExperimentConfig(**yaml.safe_load(f))
