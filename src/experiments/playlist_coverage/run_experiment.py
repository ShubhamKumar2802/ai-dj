"""CLI for the playlist_coverage experiment (openspec change: playlist-coverage).

    uv run --group experiments python src/experiments/playlist_coverage/run_experiment.py \\
        [--config PATH]

Sister of playlist_fallback: the same analysis, pairs and joined mix, with a threshold ladder,
several chains per island, beam search for large tempo ranges, a play target and half-time
analysis that config.yaml can each switch off. Writes outputs/tracks/<id>_vocal_lane.png once,
and per limit outputs/stretch_<n>pct/ with mix.wav, mix_map.png, matrix.png, pairs.csv and
summary.md. An outputs folder belongs to one set of tracks: a run for another set refuses it.
"""

import argparse
import hashlib
import os
import sys
from collections.abc import Callable
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2]
_REPO_ROOT = _SRC.parent
# Replace the script's own directory (sys.path[0]) with src/: this folder holds modules
# named config.py / schema.py that must never shadow anything as top-level imports.
sys.path[0] = str(_SRC)

from experiments.playlist_coverage.analysis import analyse_tracks  # noqa: E402
from experiments.playlist_coverage.config import (  # noqa: E402
    DEFAULT_CONFIG_PATH,
    CoverageConfig,
    load_config,
)
from experiments.playlist_coverage.pairs import evaluate_all  # noqa: E402
from experiments.playlist_coverage.render import plan_mix, render_plan  # noqa: E402
from experiments.playlist_coverage.report import (  # noqa: E402
    CoverageMixInfo,
    CoverageReport,
    write_pairs_csv,
    write_summary,
)
from experiments.playlist_coverage.schema import CoverageTrack  # noqa: E402
from experiments.playlist_coverage.search import all_chains  # noqa: E402
from experiments.playlist_coverage.transition_map import draw_transition_map  # noqa: E402
from experiments.playlist_fallback.chain_render import render_mix  # noqa: E402
from experiments.playlist_islands.heatmap import draw_matrix  # noqa: E402
from experiments.playlist_islands.islands import find_islands  # noqa: E402
from experiments.playlist_islands.report import pct  # noqa: E402
from experiments.playlist_islands.schema import TrackFailure  # noqa: E402
from render.playlist_renderer.writer import write_wav  # noqa: E402

SOURCE_FILE = "source.txt"


def run_dir_name(max_stretch: float) -> str:
    return f"stretch_{100 * max_stretch:g}pct"


def track_source(cfg: CoverageConfig) -> str:
    """What the outputs folder was made from: the tracks folder, or a digest of the list."""
    if cfg.tracks_dir is not None:
        return f"tracks_dir: {cfg.tracks_dir}"
    digest = hashlib.sha256("\n".join(cfg.tracks).encode()).hexdigest()[:16]
    return f"tracks: {len(cfg.tracks)} paths, sha256 {digest}"


def claim_outputs(out_root: Path, source: str) -> None:
    """Marks `out_root` as this set's, or refuses it if another set's run wrote there."""
    marker = out_root / SOURCE_FILE
    if marker.exists():
        found = marker.read_text().strip()
        if found != source:
            raise ValueError(
                f"{out_root} holds outputs for another set ({found}); "
                f"set outputs_dir to a folder of its own for {source}"
            )
        return
    out_root.mkdir(parents=True, exist_ok=True)
    marker.write_text(source + "\n")


def run_limit(
    max_stretch: float,
    cfg: CoverageConfig,
    tracks: list[CoverageTrack],
    failures: list[TrackFailure],
    out_dir: Path,
    render: Callable = render_mix,
    write: Callable = write_wav,
    step: Callable[[str], None] = print,
) -> CoverageReport:
    """Everything for one stretch limit, into `out_dir`."""
    c = cfg.coverage
    pairs = evaluate_all(
        tracks,
        max_stretch,
        cfg.swap_bars_options,
        cfg.score,
        len(c.threshold_ladder_db),
        c.vocal_weight,
        cfg.grid.max_drift_ms,
        cfg.transitions,
    )
    bpms = {t.id: t.bpm for t in tracks}
    islands = find_islands(tracks, pairs)
    chains = all_chains(
        islands,
        pairs,
        bpms,
        max_stretch,
        cfg.max_island_tracks,
        cfg.chain_search,
        cfg.transitions.cut.max_per_chain,
        c.chains.further,
        c.chains.min_tracks,
        c.search.beam_width,
    )
    report = CoverageReport(
        max_stretch,
        tracks,
        failures,
        pairs,
        islands,
        transitions=cfg.transitions,
        chain_search=cfg.chain_search,
        min_swap=cfg.min_swap_bars,
        threshold_db=cfg.windows.threshold_db,
        mix=cfg.mix,
        coverage=c,
        chains=chains,
    )

    if chains:
        plan = plan_mix(chains, {t.id: t for t in tracks}, pairs, c.play_target_s)
        step(f"rendering mix ({len(plan.tracks)} tracks, {len(chains)} chains)")
        mix = render_plan(plan, cfg.crossover_hz, cfg.peak_dbfs, cfg.mix.bridge, render)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / "mix.wav"
        write(mix.audio, str(path))
        map_path = draw_transition_map(
            out_dir / "mix_map.png",
            f"mix — max stretch {pct(max_stretch)}",
            mix.placements,
            mix.junctions,
            tracks,
            mix.outro,
        )
        report.joined = CoverageMixInfo(
            str(path),
            str(map_path),
            mix.gains_db,
            mix.peak_scale_db,
            mix.audio.samples.shape[0] / mix.audio.sample_rate,
            mix.junctions,
            mix.placements,
            outro=mix.outro,
            stopped=plan.stopped,
        )

    title = f"playlist_coverage — max stretch {pct(max_stretch)}"
    report.matrix_path = str(draw_matrix(out_dir / "matrix.png", title, tracks, islands, pairs))
    write_pairs_csv(out_dir / "pairs.csv", report)
    write_summary(out_dir / "summary.md", report)
    return report


def execute(
    cfg: CoverageConfig,
    analyse: Callable = analyse_tracks,
    render: Callable = render_mix,
    write: Callable = write_wav,
    step: Callable[[str], None] = print,
) -> list[CoverageReport]:
    """Analyses every track once, then one full run per stretch limit."""
    out_root = Path(cfg.outputs_dir)
    claim_outputs(out_root, track_source(cfg))
    tracks, failures = analyse(cfg.track_paths(), cfg, out_root / "tracks", step=step)
    reports = []
    for limit in cfg.max_stretches:
        step(f"=== max stretch {pct(limit)}")
        reports.append(
            run_limit(
                limit,
                cfg,
                tracks,
                failures,
                out_root / run_dir_name(limit),
                render=render,
                write=write,
                step=step,
            )
        )
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="config.yaml path")
    args = parser.parse_args(argv)

    config_path = Path(args.config).resolve()
    os.chdir(_REPO_ROOT)  # every relative path in config.yaml is repo-root-relative
    cfg = load_config(config_path)

    reports = execute(cfg, step=lambda s: print(f"  [{s}]", flush=True))
    for r in reports:
        in_mix = sum(len(ch.tracks) for ch in r.chains)
        length = f", {r.joined.duration_s / 60:.1f} min" if r.joined else ""
        print(
            f"max stretch {pct(r.max_stretch)}: {in_mix} of {len(r.tracks)} tracks in "
            f"{len(r.chains)} chain(s){length}"
        )
        print(f"  summary: {Path(cfg.outputs_dir) / run_dir_name(r.max_stretch) / 'summary.md'}")
    if reports and reports[0].failures:
        print(f"{len(reports[0].failures)} track(s) failed — see summary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
