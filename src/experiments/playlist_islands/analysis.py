"""Per-track analysis: cached features + cached vocal stem -> TrackAnalysis + vocal chart PNG.

The only module (besides chain_mix) that touches audio. Everything downstream works on the
TrackAnalysis records it returns. Stems are shared with vocal_free_windows through its cache.
"""

import re
import unicodedata
from collections.abc import Callable
from pathlib import Path

from experiments.playlist_islands.config import ExperimentConfig
from experiments.playlist_islands.schema import TrackAnalysis, TrackFailure
from experiments.playlist_islands.track_rules import entry_window, exit_window, grid_lock_bar
from experiments.vocal_free_windows.config import TrackConfig
from experiments.vocal_free_windows.levels import bar_levels
from experiments.vocal_free_windows.plot import draw_vocal_lane
from experiments.vocal_free_windows.stem_cache import STEM_SAMPLE_RATE, get_or_separate
from experiments.vocal_free_windows.windows import find_windows, threshold

_ID_SUFFIX = re.compile(r"\s*\[[^\]]+\]$")


def track_name(path: str) -> str:
    """The filename without its `[youtube id]` suffix, NFKC-normalised so YouTube's
    full-width punctuation (＂, ｜) renders in the chart fonts."""
    return unicodedata.normalize("NFKC", _ID_SUFFIX.sub("", Path(path).stem)).strip()


def _default_separate(cfg: ExperimentConfig) -> Callable[[str], object]:
    def separate(path: str):
        # Imported lazily: torch/demucs load only on a stem cache miss.
        from experiments.vocal_free_windows.separation import separate_file

        print(f"  [separating vocals: {track_name(path)}]", flush=True)
        return separate_file(path, cfg.separator)

    return separate


def _default_features(path: str):
    from ingestion.feature_extractor.cache import get_or_extract_features
    from ingestion.feature_extractor.config import FeatureExtractorConfig

    return get_or_extract_features(path, FeatureExtractorConfig())


def analyse_track(
    index: int,
    path: str,
    cfg: ExperimentConfig,
    charts_dir: Path,
    load_features: Callable,
    separate: Callable[[str], object],
) -> TrackAnalysis:
    raw = load_features(path)
    sep, w = cfg.separator, cfg.windows
    stem = get_or_separate(path, sep.separator_version, sep.cache_dir, separate)

    levels = bar_levels(stem, STEM_SAMPLE_RATE, raw.per_bar_features)
    bar_times = [(bar.start_time, bar.end_time) for bar in raw.per_bar_features]
    cutoff = threshold(levels, w.threshold_db, w.floor_dbfs).cutoff_db
    windows = find_windows(levels, bar_times, w.threshold_db, w.floor_dbfs, w.min_bars)
    lock = grid_lock_bar(raw.downbeat_times, raw.bpm, cfg.grid.lock_bars, cfg.grid.tolerance)
    entry = entry_window(windows, cfg.exit_after_bar, cfg.min_swap_bars, lock)
    exit_ = exit_window(
        windows, raw.downbeat_times, cfg.exit_after_bar, cfg.min_swap_bars, entry, lock
    )

    track_id = TrackConfig(name="", path=path).track_id
    name = track_name(path)
    chart = draw_vocal_lane(
        charts_dir / f"{track_id}_vocal_lane.png", f"{name} — vocal stem per bar",
        levels, bar_times, cutoff, windows, cfg.exit_after_bar,
        exit_.first_bar if exit_ else None,
    )
    return TrackAnalysis(
        index=index,
        id=track_id,
        name=name,
        path=path,
        duration=raw.duration,
        bpm=raw.bpm,
        downbeats=list(raw.downbeat_times),
        key=raw.key,
        key_confidence=raw.key_confidence,
        lufs=raw.lufs_integrated,
        energy=list(raw.energy_curve),
        windows=windows,
        cutoff_db=cutoff,
        grid_lock_bar=lock,
        entry_window=entry,
        exit_window=exit_,
        chart_path=str(chart),
    )


def analyse_tracks(
    paths: list[str],
    cfg: ExperimentConfig,
    charts_dir: Path,
    load_features: Callable | None = None,
    separate: Callable[[str], object] | None = None,
    step: Callable[[str], None] = print,
) -> tuple[list[TrackAnalysis], list[TrackFailure]]:
    """Analyses every path; a track that raises is excluded with its reason. `index` is the
    track's position among the tracks that succeeded, so ties follow input order."""
    load_features = load_features or _default_features
    separate = separate or _default_separate(cfg)
    tracks, failures = [], []
    for path in paths:
        step(f"analysing {track_name(path)}")
        try:
            tracks.append(
                analyse_track(len(tracks), path, cfg, charts_dir, load_features, separate)
            )
        except Exception as exc:  # one bad file must not stop the run
            failures.append(TrackFailure(path=path, reason=f"{type(exc).__name__}: {exc}"))
    return tracks, failures
