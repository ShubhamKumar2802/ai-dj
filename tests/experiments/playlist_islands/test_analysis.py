from types import SimpleNamespace

import numpy as np

from experiments.playlist_islands.analysis import analyse_tracks, track_name
from experiments.playlist_islands.config import load_config
from ingestion.feature_extractor.schema import PerBarFeatures

SR = 48000
BAR_S = 0.5  # short bars keep the fake stems small


def _features(n_bars=60):
    bars = [
        PerBarFeatures(i, i * BAR_S, (i + 1) * BAR_S, 0.0, 0.0, 0.0, 0.0, 0.0, [])
        for i in range(n_bars)
    ]
    return SimpleNamespace(
        per_bar_features=bars,
        downbeat_times=[i * BAR_S for i in range(n_bars + 1)],
        bpm=480.0,
        key="8A",
        key_confidence=0.9,
        lufs_integrated=-10.0,
        energy_curve=[-10.0] * n_bars,
        duration=n_bars * BAR_S,
    )


def _stem(quiet_bars: set[int], n_bars=60):
    """Sung (0.1) everywhere except the 1-based `quiet_bars`."""
    n = int(BAR_S * SR)
    stem = np.full((n_bars * n, 2), 0.1, dtype=np.float32)
    for bar in quiet_bars:
        stem[(bar - 1) * n : bar * n] = 0.0
    return stem


def test_failing_track_excluded_rest_analysed(tmp_path):
    cfg = load_config()
    cfg.separator.cache_dir = str(tmp_path / "cache")
    paths = []
    names = ["Good One [aaaaaaaaaaa].mp3", "Broken [bbbbbbbbbbb].mp3", "Plain [ccccccccccc].mp3"]
    for name in names:
        p = tmp_path / name
        p.write_bytes(name.encode())  # distinct content -> distinct stem cache keys
        paths.append(str(p))

    stems = {
        paths[0]: _stem(set(range(1, 9)) | set(range(40, 44))),  # entry 1-8, exit 40-43
        paths[2]: _stem(set()),  # sings throughout: no entry, no exit
    }

    def load_features(path):
        if "Broken" in path:
            raise ValueError("cannot decode")
        return _features()

    tracks, failures = analyse_tracks(
        paths, cfg, tmp_path / "charts", load_features, lambda p: stems[p], step=lambda s: None
    )

    assert [t.id for t in tracks] == ["aaaaaaaaaaa", "ccccccccccc"]
    assert [t.index for t in tracks] == [0, 1]
    assert len(failures) == 1 and "cannot decode" in failures[0].reason
    good, plain = tracks
    assert (good.entry_bar, good.entry_window.length, good.exit_bar) == (1, 8, 40)
    assert (plain.entry_window, plain.exit_window) == (None, None)
    assert good.name == "Good One"
    assert len(list((tmp_path / "charts").glob("*_vocal_lane.png"))) == 2


def test_track_name_strips_id():
    assert track_name("music/x/Zingaat Song ｜ Sairat [5AeX7Ddq4ts].mp3") == "Zingaat Song | Sairat"
