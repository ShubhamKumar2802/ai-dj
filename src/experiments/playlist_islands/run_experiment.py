"""CLI for the playlist_islands experiment (openspec change: playlist-island-pairing).

    uv run --group experiments python src/experiments/playlist_islands/run_experiment.py \\
        [--config PATH]

n tracks (default: music/gold-set/) -> per-track analysis once (cached features + cached
vocal stems shared with vocal_free_windows, entry/exit windows, vocal chart PNGs) -> then, for
each max stretch in config.yaml: directed pair matrix (tempo + window filters, fitted swap
length, key/swap/energy score) -> islands -> best chain per island -> one beat-synced
bass-swap mix per chain (Rubber Band time-stretch; needs the `rubberband` command-line tool).

Writes outputs/tracks/<id>_vocal_lane.png once, and per limit
outputs/stretch_<n>pct/{matrix.png, pairs.csv, summary.md, island_<n>.wav}.
"""

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2]
_REPO_ROOT = _SRC.parent
# Replace the script's own directory (sys.path[0]) with src/: this folder holds modules
# named config.py / schema.py that must never shadow anything as top-level imports.
sys.path[0] = str(_SRC)

from experiments.playlist_islands.analysis import analyse_tracks  # noqa: E402
from experiments.playlist_islands.chain_mix import render_chain  # noqa: E402
from experiments.playlist_islands.config import (  # noqa: E402
    DEFAULT_CONFIG_PATH,
    ExperimentConfig,
    load_config,
)
from experiments.playlist_islands.heatmap import draw_matrix  # noqa: E402
from experiments.playlist_islands.islands import chain_islands, find_islands  # noqa: E402
from experiments.playlist_islands.pairs import evaluate_all  # noqa: E402
from experiments.playlist_islands.report import (  # noqa: E402
    MixInfo,
    RunReport,
    pct,  # noqa: E402
    write_pairs_csv,
    write_summary,
)
from experiments.playlist_islands.schema import TrackAnalysis, TrackFailure  # noqa: E402
from render.playlist_renderer.writer import write_wav  # noqa: E402


def run_dir_name(max_stretch: float) -> str:
    return f"stretch_{100 * max_stretch:g}pct"


def run_limit(
    max_stretch: float,
    cfg: ExperimentConfig,
    tracks: list[TrackAnalysis],
    failures: list[TrackFailure],
    out_dir: Path,
    render: Callable = render_chain,
    write: Callable = write_wav,
    step: Callable[[str], None] = print,
) -> RunReport:
    """Everything for one stretch limit, into `out_dir`."""
    pairs = evaluate_all(
        tracks, max_stretch, cfg.swap_bars_options, cfg.score, cfg.grid.max_drift_ms
    )
    bpms = {t.id: t.bpm for t in tracks}
    islands = chain_islands(
        find_islands(tracks, pairs), pairs, bpms, max_stretch, cfg.max_island_tracks
    )
    report = RunReport(max_stretch, tracks, failures, pairs, islands)

    by_id = {t.id: t for t in tracks}
    for island in islands:
        if not island.chain:
            continue
        step(f"rendering island {island.number} ({len(island.chain)} tracks)")
        chain = island.chain
        swap_bars = [pairs[(a, b)].swap_bars for a, b in zip(chain, chain[1:])]
        mix = render([by_id[t] for t in chain], swap_bars, cfg.crossover_hz, cfg.peak_dbfs)
        path = out_dir / f"island_{island.number}.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        write(mix.audio, str(path))
        report.mixes[island.number] = MixInfo(
            str(path), mix.tempo, mix.gains_db, mix.peak_scale_db,
            mix.audio.samples.shape[0] / mix.audio.sample_rate, mix.junctions,
        )

    title = f"playlist_islands — max stretch {pct(max_stretch)}"
    report.matrix_path = str(draw_matrix(out_dir / "matrix.png", title, tracks, islands, pairs))
    write_pairs_csv(out_dir / "pairs.csv", report)
    write_summary(out_dir / "summary.md", report)
    return report


def execute(
    cfg: ExperimentConfig,
    analyse: Callable = analyse_tracks,
    render: Callable = render_chain,
    write: Callable = write_wav,
    step: Callable[[str], None] = print,
) -> list[RunReport]:
    """Analyses every track once, then one full run per stretch limit."""
    out_root = Path(cfg.outputs_dir)
    tracks, failures = analyse(cfg.track_paths(), cfg, out_root / "tracks", step=step)
    reports = []
    for limit in cfg.max_stretches:
        step(f"=== max stretch {pct(limit)}")
        reports.append(
            run_limit(limit, cfg, tracks, failures, out_root / run_dir_name(limit),
                      render=render, write=write, step=step)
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
        chains = [i for i in r.islands if i.chain]
        print(f"max stretch {pct(r.max_stretch)}: {sum(p.valid for p in r.pairs.values())} "
              f"valid pairs, {len(chains)} island mix(es)")
        print(f"  summary: {Path(cfg.outputs_dir) / run_dir_name(r.max_stretch) / 'summary.md'}")
    if reports and reports[0].failures:
        print(f"{len(reports[0].failures)} track(s) failed — see summary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
