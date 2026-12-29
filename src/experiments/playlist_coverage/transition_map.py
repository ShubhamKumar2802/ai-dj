"""Transition map PNG: playlist_fallback's map, plus relaxed windows, the final echo-out and a
time axis that thins its labels on long mixes.

`coverage_layout` builds on playlist_fallback's `map_layout` with no plotting, so it is tested
directly; `build_figure` draws it, and `draw_transition_map` saves it.
"""

from dataclasses import dataclass, replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter, MultipleLocator  # noqa: E402

from experiments.playlist_coverage.schema import CoverageTrack  # noqa: E402
from experiments.playlist_fallback.chain_render import (  # noqa: E402
    ENVELOPE_POINTS_PER_S,
    Junction,
    TrackPlacement,
    to_mix_time,
)
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT  # noqa: E402
from experiments.playlist_fallback.transition_map import (  # noqa: E402
    GRID,
    INK,
    INK_SECONDARY,
    LABEL_SIDE_LIMIT,
    SURFACE,
    TRANSITION_COLOURS,
    WAVEFORM,
    WINDOW,
    Region,
    Row,
    clock,
    map_layout,
)

RELAXED = "#eda100"  # the yellow categorical slot; a strip, since swaps cover these windows
OUTRO_COLOUR = "#e87ba4"
TICK_STEPS_S = [60, 120, 180, 300, 600, 900]
MAX_TICKS = 16  # at the map's 14-inch width and 8 pt labels, this many never overlap


@dataclass
class Outro:
    start_s: float
    end_s: float
    row: int
    label: str
    label_after: bool


@dataclass
class Layout:
    rows: list[Row]
    regions: list[Region]
    relaxed: list[list[tuple[float, float]]]  # per row, in mix time
    outro: Outro | None


def tick_step(total_s: float) -> int:
    return next((s for s in TICK_STEPS_S if total_s / s <= MAX_TICKS), TICK_STEPS_S[-1])


def _clipped(p: TrackPlacement, windows) -> list[tuple[float, float]]:
    spans = [(to_mix_time(p, w.start_s), to_mix_time(p, w.end_s)) for w in windows]
    return [
        (max(a, p.mix_start_s), min(b, p.mix_end_s))
        for a, b in spans
        if b > p.mix_start_s and a < p.mix_end_s
    ]


def coverage_layout(
    placements: list[TrackPlacement],
    junctions: list[Junction],
    tracks: list[CoverageTrack],
    outro: Junction | None = None,
) -> Layout:
    """Rows and regions as playlist_fallback lays them out, with relaxed windows apart from the
    clean ones and the echo-out on the last row."""
    by_id = {t.id: t for t in tracks}
    clean = [
        replace(t, windows=[w for w in t.windows if w not in t.relaxed_windows]) for t in tracks
    ]
    rows, regions = map_layout(placements, junctions, clean)
    relaxed = [_clipped(p, by_id[p.id].relaxed_windows) for p in placements]
    marked = None
    if outro is not None:
        total = max((p.mix_end_s for p in placements), default=0.0)
        label = f"{clock(outro.mix_start_s)}–{clock(outro.mix_end_s)} · echo-out"
        last_row = len(placements) - 1
        marked = Outro(
            outro.mix_start_s,
            outro.mix_end_s,
            last_row,
            label,
            total == 0 or outro.mix_end_s / total <= LABEL_SIDE_LIMIT,
        )
        last = regions[-1] if regions else None
        if last and not last.label_after and last.first_row + 1 == last_row:
            # the last transition's label already sits on this row: one label for both
            regions[-1] = replace(last, label=f"{last.label}, then {label}")
            marked = replace(marked, label="")
    return Layout(rows, regions, relaxed, marked)


def build_figure(title: str, layout: Layout) -> Figure:
    rows, regions = layout.rows, layout.regions
    n = len(rows)
    fig, ax = plt.subplots(figsize=(14, max(3.0, 0.62 * n + 1.8)), dpi=130)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    half_height = 0.36
    total = max((r.end_s for r in rows), default=1.0) or 1.0
    gap = total * 0.006
    for y, row in enumerate(rows):
        for start, end in row.windows:
            ax.fill_between(
                [start, end], y - half_height, y + half_height, color=WINDOW, linewidth=0, zorder=1
            )
        for start, end in layout.relaxed[y]:  # over the swap's fill, along the row's foot
            ax.fill_between(
                [start, end],
                y + half_height - 0.12,
                y + half_height,
                color=RELAXED,
                linewidth=0,
                zorder=6,
            )
        if len(row.envelope):
            times = row.start_s + np.arange(len(row.envelope)) / ENVELOPE_POINTS_PER_S
            times = np.minimum(times, row.end_s)
            level = row.envelope * half_height
            ax.fill_between(times, y - level, y + level, color=WAVEFORM, linewidth=0, zorder=2)

    for region in regions:
        colour = TRANSITION_COLOURS[region.transition]
        y = region.first_row
        ax.fill_between(
            [region.start_s, region.end_s],
            y - half_height,
            y + 1 + half_height,
            color=colour,
            alpha=0.32,
            linewidth=0,
            zorder=3,
        )
        for x in (region.start_s, region.end_s):
            ax.plot(
                [x, x],
                [y - half_height, y + 1 + half_height],
                color=colour,
                linewidth=1.0,
                zorder=4,
            )
        if region.label_after:
            ax.text(
                region.end_s + gap,
                y,
                region.label,
                ha="left",
                va="center",
                fontsize=8,
                color=INK,
                zorder=5,
            )
        else:
            ax.text(
                region.start_s - gap,
                y + 1,
                region.label,
                ha="right",
                va="center",
                fontsize=8,
                color=INK,
                zorder=5,
            )

    outro = layout.outro
    if outro is not None:
        y = outro.row
        ax.fill_between(
            [outro.start_s, outro.end_s],
            y - half_height,
            y + half_height,
            color=OUTRO_COLOUR,
            alpha=0.32,
            linewidth=0,
            zorder=3,
        )
        for x in (outro.start_s, outro.end_s):
            ax.plot(
                [x, x],
                [y - half_height, y + half_height],
                color=OUTRO_COLOUR,
                linewidth=1.0,
                zorder=4,
            )
        if outro.label:
            x, ha = (
                (outro.end_s + gap, "left") if outro.label_after else (outro.start_s - gap, "right")
            )
            ax.text(x, y, outro.label, ha=ha, va="center", fontsize=8, color=INK, zorder=5)

    ax.set_xlim(0, total)
    ax.set_ylim(n - 0.5, -0.5)  # first track on top
    ax.set_yticks(range(n), [r.name for r in rows], fontsize=8, color=INK)
    ax.xaxis.set_major_locator(MultipleLocator(tick_step(total)))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: clock(x)))
    ax.tick_params(axis="x", colors=INK_SECONDARY, labelsize=8, length=0)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.set_xlabel("mix time", fontsize=8, color=INK_SECONDARY)
    ax.set_title(title, fontsize=11, color=INK, loc="left")

    used = [t for t in (BASS_SWAP, BRIDGE, CUT) if any(r.transition == t for r in regions)]
    handles = [Patch(color=WAVEFORM, label="waveform"), Patch(color=WINDOW, label="clean window")]
    if any(layout.relaxed):
        handles.append(Patch(color=RELAXED, label="relaxed window"))
    handles += [Patch(color=TRANSITION_COLOURS[t], alpha=0.5, label=t) for t in used]
    if outro is not None:
        handles.append(Patch(color=OUTRO_COLOUR, alpha=0.5, label="echo-out"))
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(handles),
        frameon=False,
        fontsize=8,
        labelcolor=INK_SECONDARY,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return fig


def draw_transition_map(
    path: Path,
    title: str,
    placements: list[TrackPlacement],
    junctions: list[Junction],
    tracks: list[CoverageTrack],
    outro: Junction | None = None,
) -> Path:
    fig = build_figure(title, coverage_layout(placements, junctions, tracks, outro))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)
    return path
