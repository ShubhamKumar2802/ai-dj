"""Per-track analysis: playlist_islands' analysis, then half-time, the ladder and the play target.

The only module (besides render) that touches audio: it reads per-bar vocal levels from the
cached stem. `derive` does the rest from those levels, so it is tested without audio.
"""

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

from experiments.playlist_coverage.config import CoverageConfig
from experiments.playlist_coverage.half_time import half_time, is_half_time
from experiments.playlist_coverage.ladder import Sides, ladder_sides, relaxed, windows_by_step
from experiments.playlist_coverage.play_target import retry_late_exit
from experiments.playlist_coverage.schema import CoverageTrack, from_analysis
from experiments.playlist_islands.analysis import (
    _default_features,
    _default_separate,
    analyse_track,
    track_name,
)
from experiments.playlist_islands.schema import TrackAnalysis, TrackFailure
from experiments.playlist_islands.track_rules import grid_lock_bar
from experiments.vocal_free_windows.levels import bar_levels
from experiments.vocal_free_windows.stem_cache import STEM_SAMPLE_RATE, get_or_separate
from experiments.vocal_free_windows.windows import threshold

LevelsAt = Callable[[list[tuple[float, float]]], list[float]]


def derive(
    base: TrackAnalysis,
    bar_times: list[tuple[float, float]],
    levels_at: LevelsAt,
    cfg: CoverageConfig,
) -> CoverageTrack:
    """`base` with half-time applied when set, its entry and exit down the ladder, and a late
    exit retried under the play target. `levels_at(bar_times)` gives per-bar vocal levels."""
    c, w = cfg.coverage, cfg.windows
    bpm, downbeats, energy, lock = base.bpm, base.downbeats, base.energy, base.grid_lock_bar
    half = is_half_time(base.bpm, c.half_time_above_bpm)
    if half:
        view = half_time(base.bpm, base.downbeats, base.energy, bar_times)
        bpm, downbeats, energy, bar_times = view.bpm, view.downbeats, view.energy, view.bar_times
        lock = grid_lock_bar(downbeats, bpm, cfg.grid.lock_bars, cfg.grid.tolerance)
    levels = levels_at(bar_times)

    steps = windows_by_step(levels, bar_times, c.threshold_ladder_db, w.floor_dbfs, w.min_bars)
    sides = ladder_sides(
        steps, downbeats, cfg.exit_after_bar, cfg.min_swap_bars, lock, cfg.transitions
    )
    exit_, exit_step, over = sides.exit, sides.exit_step, None
    if c.play_target_s is not None:
        exit_, exit_step, over = retry_late_exit(
            steps,
            downbeats,
            cfg.exit_after_bar,
            cfg.min_swap_bars,
            sides.entry,
            lock,
            exit_,
            exit_step,
            c.play_target_s,
        )
    used = Sides(sides.entry, sides.entry_step, exit_, exit_step)
    extra = [r for r in relaxed(used) if r not in steps[0]]

    return from_analysis(
        base,
        bpm=bpm,
        downbeats=list(downbeats),
        energy=list(energy),
        windows=sorted(steps[0] + extra, key=lambda x: x.first_bar),
        cutoff_db=threshold(levels, c.threshold_ladder_db[0], w.floor_dbfs).cutoff_db,
        grid_lock_bar=lock,
        entry_window=used.entry,
        exit_window=used.exit,
        levels=levels,
        bar_times=list(bar_times),
        entry_step=used.entry_step,
        exit_step=used.exit_step,
        relaxed_windows=extra,
        over_target_s=over,
        half_time=half,
        detected_bpm=base.bpm if half else None,
    )


def analyse_tracks(
    paths: list[str],
    cfg: CoverageConfig,
    charts_dir: Path,
    load_features: Callable | None = None,
    separate: Callable[[str], object] | None = None,
    step: Callable[[str], None] = print,
) -> tuple[list[CoverageTrack], list[TrackFailure]]:
    """Analyses every path; a track that raises is excluded with its reason. A stem cache miss
    separates, as in playlist_islands, and says so through `step`."""
    load_features = load_features or _default_features
    separate = separate or _default_separate(cfg)
    sep = cfg.separator
    tracks, failures = [], []
    for path in paths:
        step(f"analysing {track_name(path)}")
        try:
            base = analyse_track(len(tracks), path, cfg, charts_dir, load_features, separate)
            raw = load_features(path)
            stem = get_or_separate(path, sep.separator_version, sep.cache_dir, separate)

            def levels_at(times, stem=stem):
                bars = [SimpleNamespace(start_time=a, end_time=b) for a, b in times]
                return bar_levels(stem, STEM_SAMPLE_RATE, bars)

            times = [(bar.start_time, bar.end_time) for bar in raw.per_bar_features]
            tracks.append(derive(base, times, levels_at, cfg))
        except Exception as exc:  # one bad file must not stop the run
            failures.append(TrackFailure(path=path, reason=f"{type(exc).__name__}: {exc}"))
    return tracks, failures
