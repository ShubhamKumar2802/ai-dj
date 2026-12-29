from typing import get_args

import pytest
import yaml
from pydantic import ValidationError

from experiments.playlist_fallback.bridges import BRIDGES
from experiments.playlist_fallback.config import DEFAULT_CONFIG_PATH, BridgeConfig, load_config


def _data():
    return yaml.safe_load(DEFAULT_CONFIG_PATH.read_text())


def _load(tmp_path, data):
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True))
    return load_config(path)


def test_committed_config_loads():
    cfg = load_config()
    assert cfg.outputs_dir == "src/experiments/playlist_fallback/outputs"
    assert cfg.chain_search == "tempo_ranges"
    assert cfg.transitions.trim_entry_to_grid_lock and cfg.transitions.short_intro_entry
    assert not cfg.transitions.cut.when_no_entry and not cfg.transitions.cut.when_grid_drift
    assert cfg.transitions.cut.max_per_chain == 2
    assert cfg.windows.threshold_db == 12
    assert cfg.mix.join_islands and cfg.mix.bridge.type == "echo_out"
    assert (cfg.mix.bridge.fade_bars, cfg.mix.bridge.tail_bars) == (4, 2)


@pytest.mark.parametrize("section", ["transitions", "chain_search", "mix"])
def test_required_sections(tmp_path, section):
    data = _data()
    del data[section]
    with pytest.raises(ValidationError, match=section):
        _load(tmp_path, data)


@pytest.mark.parametrize("key", ["trim_entry_to_grid_lock", "short_intro_entry", "cut"])
def test_required_transition_keys(tmp_path, key):
    data = _data()
    del data["transitions"][key]
    with pytest.raises(ValidationError, match=key):
        _load(tmp_path, data)


def test_max_per_chain_is_required(tmp_path):
    data = _data()
    del data["transitions"]["cut"]["max_per_chain"]
    with pytest.raises(ValidationError, match="max_per_chain"):
        _load(tmp_path, data)


def test_unknown_key(tmp_path):
    data = _data()
    data["transitions"]["crossfade"] = True
    with pytest.raises(ValidationError, match="crossfade"):
        _load(tmp_path, data)


def test_negative_penalty(tmp_path):
    data = _data()
    data["transitions"]["cut"]["penalty"] = -0.1
    with pytest.raises(ValidationError, match="penalty"):
        _load(tmp_path, data)


@pytest.mark.parametrize("value", [None, 0])
def test_max_per_chain_values(tmp_path, value):
    data = _data()
    data["transitions"]["cut"]["max_per_chain"] = value
    assert _load(tmp_path, data).transitions.cut.max_per_chain == value


def test_unknown_chain_search(tmp_path):
    data = _data()
    data["chain_search"] = "beam"
    with pytest.raises(ValidationError, match="chain_search"):
        _load(tmp_path, data)


@pytest.mark.parametrize("key", ["join_islands", "bridge"])
def test_required_mix_keys(tmp_path, key):
    data = _data()
    del data["mix"][key]
    with pytest.raises(ValidationError, match=key):
        _load(tmp_path, data)


def test_unknown_bridge_type(tmp_path):
    data = _data()
    data["mix"]["bridge"]["type"] = "tape_stop"
    with pytest.raises(ValidationError, match="type"):
        _load(tmp_path, data)


@pytest.mark.parametrize(
    "key, value",
    [("fade_bars", 0), ("tail_bars", -1), ("feedback", 0.0), ("feedback", 1.0)],
)
def test_invalid_bridge_values(tmp_path, key, value):
    data = _data()
    data["mix"]["bridge"][key] = value
    with pytest.raises(ValidationError, match=key):
        _load(tmp_path, data)


def test_config_lists_every_bridge():
    assert set(get_args(BridgeConfig.model_fields["type"].annotation)) == set(BRIDGES)
