"""CoverageConfig: playlist_fallback's config plus the `coverage` section.

Every field is required and unknown keys are errors, as in playlist_fallback. The exact-search
limit is the inherited `max_island_tracks`.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from experiments.playlist_fallback.config import FallbackConfig

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChainsConfig(_Section):
    further: bool  # keep searching an island's remaining tracks after its best chain
    min_tracks: int = Field(ge=2)  # a further chain is kept only with at least this many


class SearchConfig(_Section):
    beam_width: int | None = Field(ge=1)  # None: ranges over the exact limit are skipped


class CoverageSection(_Section):
    threshold_ladder_db: list[float] = Field(min_length=1)
    vocal_weight: float = Field(ge=0)
    chains: ChainsConfig
    search: SearchConfig
    play_target_s: float | None = Field(gt=0)
    half_time_above_bpm: float | None = Field(gt=0)

    @model_validator(mode="after")
    def _ladder(self) -> "CoverageSection":
        ladder = self.threshold_ladder_db
        if any(b >= a for a, b in zip(ladder, ladder[1:])):
            raise ValueError("coverage.threshold_ladder_db must strictly decrease")
        return self


class CoverageConfig(FallbackConfig):
    coverage: CoverageSection

    @model_validator(mode="after")
    def _ladder_start(self) -> "CoverageConfig":
        if self.coverage.threshold_ladder_db[0] != self.windows.threshold_db:
            raise ValueError(
                "coverage.threshold_ladder_db must start at windows.threshold_db "
                f"({self.windows.threshold_db:g})"
            )
        if not self.mix.join_islands:
            raise ValueError("mix.join_islands must be true: this experiment makes one mix")
        return self


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> CoverageConfig:
    with Path(path).open() as f:
        return CoverageConfig(**yaml.safe_load(f))
