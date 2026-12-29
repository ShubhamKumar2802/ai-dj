from types import SimpleNamespace

import numpy as np
import pytest

from experiments.playlist_coverage.analysis import analyse_tracks
from experiments.playlist_coverage.config import load_config
from experiments.playlist_fallback.entry_rules import apply_rules
from experiments.playlist_islands.analysis import analyse_tracks as islands_analyse
from ingestion.feature_extractor.schema import PerBarFeatures

SR = 48000
BAR_S = 0.5  # 480 BPM keeps fake stems small


def _features(n_bars=120, bpm=480.0):
    bar_s = 240.0 / bpm
    bars = [
        PerBarFeatures(i, i * bar_s, (i + 1) * bar_s, 0.0, 0.0, 0.0, 0.0, 0.0, [])
        for i in range(n_bars)
    ]
    return SimpleNamespace(
        per_bar_features=bars,
        downbeat_times=[i * bar_s for i in range(n_bars + 1)],
        bpm=bpm,
        key="8A",
        key_confidence=0.9,
        lufs_integrated=-10.0,
        energy_curve=[-10.0] * n_bars,
        duration=n_bars * bar_s,
    )


def _stem(quiet, n_bars=120, bar_s=BAR_S):
    """Sung (0.1) everywhere except `quiet`: {(first, last): dB below the singing}."""
    n = int(bar_s * SR)
    stem = np.full((n_bars * n, 2), 0.1, dtype=np.float32)
    for (first, last), db in quiet.items():
        stem[(first - 1) * n : last * n] = 0.1 * 10 ** (-db / 20)
    return stem


def _cfg(tmp_path, **coverage):
    cfg = load_config()
    cfg.separator.cache_dir = str(tmp_path / "cache")
    cfg.coverage.play_target_s = None
    for key, value in coverage.items():
        setattr(cfg.coverage, key, value)
    return cfg


def _paths(tmp_path, names):
    paths = []
    for name in names:
        p = tmp_path / name
        p.write_bytes(name.encode())  # distinct content -> distinct stem cache keys
        paths.append(str(p))
    return paths


def _analyse(tmp_path, cfg, stems, features=_features):
    separated = []

    def separate(p):
        separated.append(p)
        return stems[p]

    tracks, failures = analyse_tracks(
        list(stems),
        cfg,
        tmp_path / "charts",
        lambda p: features(),
        separate,
        step=lambda s: None,
    )
    return tracks, failures, separated


def test_relaxed_exit(tmp_path):
    cfg = _cfg(tmp_path)
    [path] = _paths(tmp_path, ["Song [aaaaaaaaaaa].mp3"])
    stems = {path: _stem({(1, 8): 30, (50, 57): 9})}  # the exit only opens at 8 dB
    [t], failures, separated = _analyse(tmp_path, cfg, stems)
    assert failures == [] and separated == [path]  # separated once, then the cache
    assert (t.entry_bar, t.entry_step) == (1, 0)
    assert (t.exit_bar, t.exit_step) == (50, 2)
    assert t.relaxed_windows == [t.exit_window] and t.exit_window in t.windows


def test_one_step_ladder_matches_fallback_analysis(tmp_path):
    cfg = _cfg(tmp_path, threshold_ladder_db=[12])
    [path] = _paths(tmp_path, ["Song [aaaaaaaaaaa].mp3"])
    stems = {path: _stem({(1, 8): 30, (50, 57): 20, (70, 75): 9})}
    [t], _, _ = _analyse(tmp_path, cfg, stems)
    base, _ = islands_analyse(
        list(stems),
        cfg,
        tmp_path / "c2",
        lambda p: _features(),
        lambda p: stems[p],
        step=lambda s: None,
    )
    expected = apply_rules(base[0], cfg.exit_after_bar, cfg.min_swap_bars, cfg.transitions)
    assert (t.windows, t.entry_window, t.exit_window, t.cutoff_db) == (
        expected.windows,
        expected.entry_window,
        expected.exit_window,
        expected.cutoff_db,
    )
    assert t.relaxed_windows == [] and not t.half_time


def test_half_time_track(tmp_path):
    cfg = _cfg(tmp_path, half_time_above_bpm=160)
    [path] = _paths(tmp_path, ["Fast [aaaaaaaaaaa].mp3"])
    bar_s = 240.0 / 172.0
    # quiet over detected bars 1-16 and 101-116 = half-time bars 1-8 and 51-58
    stems = {path: _stem({(1, 16): 30, (101, 116): 30}, n_bars=180, bar_s=bar_s)}
    [t], _, _ = _analyse(tmp_path, cfg, stems, features=lambda: _features(180, 172.0))
    assert t.half_time and t.detected_bpm == 172.0 and t.bpm == pytest.approx(86.0)
    assert len(t.downbeats) == 91 and len(t.bar_times) == len(t.levels) == 90
    assert (t.entry_bar, t.exit_bar) == (1, 51)


def test_failing_track_excluded(tmp_path):
    cfg = _cfg(tmp_path)
    paths = _paths(tmp_path, ["Good [aaaaaaaaaaa].mp3", "Bad [bbbbbbbbbbb].mp3"])
    stems = {paths[0]: _stem({(1, 8): 30, (50, 57): 30})}

    def separate(p):
        if p not in stems:
            raise ValueError("cannot decode")
        return stems[p]

    tracks, failures = analyse_tracks(
        paths, cfg, tmp_path / "charts", lambda p: _features(), separate, step=lambda s: None
    )
    assert [t.id for t in tracks] == ["aaaaaaaaaaa"]
    assert len(failures) == 1 and "cannot decode" in failures[0].reason
