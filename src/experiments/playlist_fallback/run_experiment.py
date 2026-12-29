"""CLI for the playlist_fallback experiment (openspec change: playlist-island-fallback-transitions).

    uv run --group experiments python src/experiments/playlist_fallback/run_experiment.py \\
        [--config PATH]

Sister of playlist_islands: the same analysis, pair matrix and mixes, with entry rules, a cut
transition, a tempo-range chain search and a joined mix that config.yaml can each switch off.
Writes outputs/tracks/<id>_vocal_lane.png once, and per limit outputs/stretch_<n>pct/ with
matrix.png, pairs.csv, summary.md, and mix.wav + mix_map.png (or island_<n>.wav + its map per
island when joining is off).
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

from experiments.playlist_fallback.chain_render import (  # noqa: E402
    plan_bridge,
    plan_junction,
    render_mix,
)
from experiments.playlist_fallback.config import (  # noqa: E402
    DEFAULT_CONFIG_PATH,
    FallbackConfig,
    load_config,
)
from experiments.playlist_fallback.entry_rules import apply_rules  # noqa: E402
from experiments.playlist_fallback.pairs import evaluate_all  # noqa: E402
from experiments.playlist_fallback.report import (  # noqa: E402
    FallbackReport,
    MixInfo,
    write_pairs_csv,
    write_summary,
)
from experiments.playlist_fallback.search import chain_islands  # noqa: E402
from experiments.playlist_fallback.transition_map import draw_transition_map  # noqa: E402
from experiments.playlist_islands.analysis import analyse_tracks  # noqa: E402
from experiments.playlist_islands.heatmap import draw_matrix  # noqa: E402
from experiments.playlist_islands.islands import Island, find_islands  # noqa: E402
from experiments.playlist_islands.report import pct  # noqa: E402
from experiments.playlist_islands.schema import TrackAnalysis, TrackFailure  # noqa: E402
from experiments.playlist_islands.tempo import chain_tempo  # noqa: E402
from render.playlist_renderer.writer import write_wav  # noqa: E402


def run_dir_name(max_stretch: float) -> str:
    return f"stretch_{100 * max_stretch:g}pct"


def _tempo(island: Island, bpms: dict[str, float]) -> float:
    return chain_tempo([bpms[t] for t in island.chain])


def run_limit(
    max_stretch: float,
    cfg: FallbackConfig,
    tracks: list[TrackAnalysis],
    failures: list[TrackFailure],
    out_dir: Path,
    render: Callable = render_mix,
    write: Callable = write_wav,
    step: Callable[[str], None] = print,
) -> FallbackReport:
    """Everything for one stretch limit, into `out_dir`."""
    pairs = evaluate_all(
        tracks,
        max_stretch,
        cfg.swap_bars_options,
        cfg.score,
        cfg.grid.max_drift_ms,
        cfg.transitions,
    )
    bpms = {t.id: t.bpm for t in tracks}
    islands = chain_islands(
        find_islands(tracks, pairs),
        pairs,
        bpms,
        max_stretch,
        cfg.max_island_tracks,
        cfg.chain_search,
        cfg.transitions.cut.max_per_chain,
    )
    report = FallbackReport(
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
    )

    by_id = {t.id: t for t in tracks}
    chained = [island for island in islands if island.chain]

    def render_and_write(name: str, group: list[Island]) -> MixInfo:
        chain, tempos, plans = [], [], []
        for island in sorted(group, key=lambda i: (_tempo(i, bpms), i.number)):
            members = [by_id[t] for t in island.chain]
            if chain:
                plans.append(plan_bridge(members[0]))
            plans += [plan_junction(pairs[(a.id, b.id)], b) for a, b in zip(members, members[1:])]
            chain += members
            tempos += [_tempo(island, bpms)] * len(members)
        step(f"rendering {name} ({len(chain)} tracks)")
        mix = render(chain, tempos, plans, cfg.crossover_hz, cfg.peak_dbfs, cfg.mix.bridge)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{name}.wav"
        write(mix.audio, str(path))
        map_path = draw_transition_map(
            out_dir / f"{name}_map.png",
            f"{name} — max stretch {pct(max_stretch)}",
            mix.placements,
            mix.junctions,
            tracks,
        )
        return MixInfo(
            str(path),
            str(map_path),
            mix.gains_db,
            mix.peak_scale_db,
            mix.audio.samples.shape[0] / mix.audio.sample_rate,
            mix.junctions,
            mix.placements,
        )

    if cfg.mix.join_islands:
        if chained:
            report.joined = render_and_write("mix", chained)
            report.mixes = {island.number: report.joined for island in chained}
    else:
        for island in chained:
            report.mixes[island.number] = render_and_write(f"island_{island.number}", [island])

    title = f"playlist_fallback — max stretch {pct(max_stretch)}"
    report.matrix_path = str(draw_matrix(out_dir / "matrix.png", title, tracks, islands, pairs))
    write_pairs_csv(out_dir / "pairs.csv", report)
    write_summary(out_dir / "summary.md", report)
    return report


def execute(
    cfg: FallbackConfig,
    analyse: Callable = analyse_tracks,
    render: Callable = render_mix,
    write: Callable = write_wav,
    step: Callable[[str], None] = print,
) -> list[FallbackReport]:
    """Analyses every track once, then one full run per stretch limit."""
    out_root = Path(cfg.outputs_dir)
    analysed, failures = analyse(cfg.track_paths(), cfg, out_root / "tracks", step=step)
    tracks = [
        apply_rules(t, cfg.exit_after_bar, cfg.min_swap_bars, cfg.transitions) for t in analysed
    ]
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
        chains = [i for i in r.islands if i.chain]
        print(
            f"max stretch {pct(r.max_stretch)}: {sum(p.valid for p in r.pairs.values())} "
            f"valid pairs, {len(chains)} chain(s)"
        )
        print(f"  summary: {Path(cfg.outputs_dir) / run_dir_name(r.max_stretch) / 'summary.md'}")
    if reports and reports[0].failures:
        print(f"{len(reports[0].failures)} track(s) failed — see summary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
