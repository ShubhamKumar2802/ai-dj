import pytest
import yaml
from pydantic import ValidationError

from experiments.playlist_islands.config import DEFAULT_CONFIG_PATH, load_config


def _data():
    return yaml.safe_load(DEFAULT_CONFIG_PATH.read_text())


def _load(tmp_path, data):
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True))
    return load_config(path)


def test_committed_config_loads():
    cfg = load_config()
    assert cfg.tracks_dir == "music/gold-set" and cfg.tracks is None
    assert cfg.max_stretches == [0.03, 0.06]
    assert cfg.swap_bars_options == [16, 8, 4] and cfg.exit_after_bar == 32
    assert (cfg.min_swap_bars, cfg.max_swap_bars) == (4, 16)
    assert cfg.score.weights.key == 0.5


def test_shares_vocal_free_windows_separator_settings():
    from experiments.vocal_free_windows.config import load_config as load_vfw

    assert load_config().separator == load_vfw().separator
    assert load_config().windows == load_vfw().windows


def test_unknown_key_fails(tmp_path):
    data = _data()
    data["score"]["intro_target_bars"] = 4
    with pytest.raises(ValidationError, match="intro_target_bars"):
        _load(tmp_path, data)


@pytest.mark.parametrize("tracks_dir, tracks", [("music/gold-set", ["a.mp3"]), (None, None)])
def test_both_or_neither_track_source_fails(tmp_path, tracks_dir, tracks):
    data = {**_data(), "tracks_dir": tracks_dir, "tracks": tracks}
    with pytest.raises(ValidationError, match="tracks_dir and tracks"):
        _load(tmp_path, data)


@pytest.mark.parametrize("options", [[16, 15, 4], [4, 8, 16], [], [16, 16, 8]])
def test_bad_swap_options_fail(tmp_path, options):
    with pytest.raises(ValidationError, match="swap_bars_options"):
        _load(tmp_path, {**_data(), "swap_bars_options": options})


@pytest.mark.parametrize("stretches", [[0.0], [1.0], [0.03, -0.01], []])
def test_bad_stretches_fail(tmp_path, stretches):
    with pytest.raises(ValidationError, match="max_stretches"):
        _load(tmp_path, {**_data(), "max_stretches": stretches})


def test_key_weight_must_be_largest(tmp_path):
    data = _data()
    data["score"]["weights"] = {"key": 0.3, "swap": 0.5, "energy": 0.2}
    with pytest.raises(ValidationError, match="key must be larger"):
        _load(tmp_path, data)


def test_folder_discovery_lists_audio_sorted(tmp_path):
    for name in ["b.mp3", "a.wav", "notes.txt", ".DS_Store"]:
        (tmp_path / name).write_bytes(b"x")
    data = {**_data(), "tracks_dir": str(tmp_path), "tracks": None}
    cfg = _load(tmp_path, data)
    assert [p.rsplit("/", 1)[1] for p in cfg.track_paths()] == ["a.wav", "b.mp3"]


def test_explicit_list_kept_in_order(tmp_path):
    cfg = _load(tmp_path, {**_data(), "tracks_dir": None, "tracks": ["z.mp3", "a.mp3"]})
    assert cfg.track_paths() == ["z.mp3", "a.mp3"]
