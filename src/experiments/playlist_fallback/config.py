"""FallbackConfig: playlist_islands' config plus transition switches, search scope and mix.

Every field is required and unknown keys are errors, as in playlist_islands.
"""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from experiments.playlist_islands.config import ExperimentConfig

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CutConfig(_Section):
    when_no_entry: bool
    when_grid_drift: bool
    penalty: float = Field(ge=0)
    max_per_chain: int | None = Field(ge=0)


class TransitionsConfig(_Section):
    trim_entry_to_grid_lock: bool
    short_intro_entry: bool
    cut: CutConfig


class BridgeConfig(_Section):
    type: Literal["echo_out"]  # one entry per key in bridges.BRIDGES
    fade_bars: int = Field(ge=1)
    tail_bars: int = Field(ge=0)
    feedback: float = Field(gt=0, lt=1)


class MixConfig(_Section):
    join_islands: bool
    bridge: BridgeConfig


class FallbackConfig(ExperimentConfig):
    transitions: TransitionsConfig
    chain_search: Literal["island", "tempo_ranges"]
    mix: MixConfig


# Every switch off: playlist_islands' rules. The pure modules default to this.
STRICT = TransitionsConfig(
    trim_entry_to_grid_lock=False,
    short_intro_entry=False,
    cut=CutConfig(when_no_entry=False, when_grid_drift=False, penalty=0.0, max_per_chain=None),
)


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> FallbackConfig:
    with Path(path).open() as f:
        return FallbackConfig(**yaml.safe_load(f))
