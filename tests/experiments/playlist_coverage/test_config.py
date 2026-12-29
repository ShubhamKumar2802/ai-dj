import pytest
import yaml
from pydantic import ValidationError

from experiments.playlist_coverage.config import DEFAULT_CONFIG_PATH, load_config


def _data():
    return yaml.safe_load(DEFAULT_CONFIG_PATH.read_text())


def _load(tmp_path, data):
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True))
    return load_config(path)


def test_committed_config_loads():
    cfg = load_config()
    c = cfg.coverage
    assert cfg.outputs_dir == "src/experiments/playlist_coverage/outputs"
    assert c.threshold_ladder_db == [12, 10, 8]
    assert c.vocal_weight == 0.3
    assert c.chains.further and c.chains.min_tracks == 3
    assert c.search.beam_width == 5000
    assert c.play_target_s == 120
    assert c.half_time_above_bpm is None
    assert cfg.max_island_tracks == 16


@pytest.mark.parametrize(
    "key",
    [
        "threshold_ladder_db",
        "vocal_weight",
        "chains",
        "search",
        "play_target_s",
        "half_time_above_bpm",
    ],
)
def test_every_coverage_key_is_required(tmp_path, key):
    data = _data()
    del data["coverage"][key]
    with pytest.raises(ValidationError):
        _load(tmp_path, data)


def test_coverage_section_is_required(tmp_path):
    data = _data()
    del data["coverage"]
    with pytest.raises(ValidationError):
        _load(tmp_path, data)


def test_unknown_key_is_an_error(tmp_path):
    data = _data()
    data["coverage"]["chains"]["extra"] = 1
    with pytest.raises(ValidationError):
        _load(tmp_path, data)


def test_ladder_must_start_at_the_window_threshold(tmp_path):
    data = _data()
    data["coverage"]["threshold_ladder_db"] = [10, 8]
    with pytest.raises(ValidationError, match="start at windows.threshold_db"):
        _load(tmp_path, data)


@pytest.mark.parametrize("ladder", [[12, 12], [12, 14], [12, 8, 10]])
def test_ladder_must_strictly_decrease(tmp_path, ladder):
    data = _data()
    data["coverage"]["threshold_ladder_db"] = ladder
    with pytest.raises(ValidationError, match="strictly decrease"):
        _load(tmp_path, data)


def test_min_tracks_at_least_two(tmp_path):
    data = _data()
    data["coverage"]["chains"]["min_tracks"] = 1
    with pytest.raises(ValidationError):
        _load(tmp_path, data)


def test_beam_width_at_least_one(tmp_path):
    data = _data()
    data["coverage"]["search"]["beam_width"] = 0
    with pytest.raises(ValidationError):
        _load(tmp_path, data)


def test_one_mix_per_island_rejected(tmp_path):
    data = _data()
    data["mix"]["join_islands"] = False
    with pytest.raises(ValidationError, match="one mix"):
        _load(tmp_path, data)


def test_all_off_values_accepted(tmp_path):
    data = _data()
    c = data["coverage"]
    c["threshold_ladder_db"] = [12]
    c["chains"]["further"] = False
    c["search"]["beam_width"] = None
    c["play_target_s"] = None
    c["half_time_above_bpm"] = None
    cfg = _load(tmp_path, data)
    assert cfg.coverage.search.beam_width is None and cfg.coverage.play_target_s is None
