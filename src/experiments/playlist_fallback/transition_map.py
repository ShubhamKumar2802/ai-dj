"""Transition map PNG: one row per track on the mix timeline, in play order.

Each row shows the track's waveform at its place in the mix, with its clean windows as a light
band. Each transition is a coloured region across its two rows, labelled with its times and
type. `map_layout` works out what goes where with no plotting, so it is tested directly.
"""

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter, MultipleLocator  # noqa: E402

from experiments.playlist_fallback.chain_render import (  # noqa: E402
    ENVELOPE_POINTS_PER_S,
    Junction,
    TrackPlacement,
    to_mix_time,
)
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT  # noqa: E402
from experiments.playlist_islands.schema import TrackAnalysis  # noqa: E402

NAME_CHARS = 34
# A label goes after its region while it fits on the timeline, else before it.
LABEL_SIDE_LIMIT = 0.72

INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
GRID = "#e1e0d9"
SURFACE = "#fcfcfb"
WAVEFORM = "#898781"
WINDOW = "#dcefe4"
TRANSITION_COLOURS = {BASS_SWAP: "#2a78d6", BRIDGE: "#eb6834", CUT: "#1baf7a"}


@dataclass
class Row:
    name: str
    start_s: float
    end_s: float
    windows: list[tuple[float, float]]  # in mix time, clipped to where the track plays
    envelope: np.ndarray


@dataclass
class Region:
    transition: str
    start_s: float
    end_s: float
    first_row: int  # the outgoing track's row; the incoming track's is the next
    label: str
    label_after: bool  # the label sits after the region in A's row, else before it in B's


def clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def _short(name: str) -> str:
    return name if len(name) <= NAME_CHARS else name[: NAME_CHARS - 1].rstrip() + "…"


def _label(junction: Junction, a: TrackPlacement, b: TrackPlacement) -> str:
    times = f"{clock(junction.mix_start_s)}–{clock(junction.mix_end_s)}"
    if junction.transition == BRIDGE:
        return f"{times} · bridge {a.tempo:.1f} → {b.tempo:.1f} BPM"
    if junction.transition == CUT:
        return f"{times} · cut"
    return f"{times} · {junction.swap_bars}-bar swap"


def map_layout(
    placements: list[TrackPlacement], junctions: list[Junction], tracks: list[TrackAnalysis]
) -> tuple[list[Row], list[Region]]:
    by_id = {t.id: t for t in tracks}
    total = max((p.mix_end_s for p in placements), default=0.0)

    rows = []
    for p in placements:
        spans = [(to_mix_time(p, w.start_s), to_mix_time(p, w.end_s)) for w in by_id[p.id].windows]
        windows = [
            (max(a, p.mix_start_s), min(b, p.mix_end_s))
            for a, b in spans
            if b > p.mix_start_s and a < p.mix_end_s
        ]
        rows.append(
            Row(
                f"{_short(p.name)} · {p.tempo:.1f} BPM",
                p.mix_start_s,
                p.mix_end_s,
                windows,
                p.envelope,
            )
        )

    regions = []
    for i, j in enumerate(junctions):
        after = total == 0 or j.mix_end_s / total <= LABEL_SIDE_LIMIT
        regions.append(
            Region(
                j.transition,
                j.mix_start_s,
                j.mix_end_s,
                i,
                _label(j, placements[i], placements[i + 1]),
                after,
            )
        )
    return rows, regions


def draw_transition_map(
    path: Path,
    title: str,
    placements: list[TrackPlacement],
    junctions: list[Junction],
    tracks: list[TrackAnalysis],
) -> Path:
    rows, regions = map_layout(placements, junctions, tracks)
    n = len(rows)
    fig, ax = plt.subplots(figsize=(14, max(3.0, 0.62 * n + 1.8)), dpi=130)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    half_height = 0.36
    total = max((r.end_s for r in rows), default=1.0) or 1.0
    for y, row in enumerate(rows):
        for start, end in row.windows:
            ax.fill_between(
                [start, end], y - half_height, y + half_height, color=WINDOW, linewidth=0, zorder=1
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
        gap = total * 0.006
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

    ax.set_xlim(0, total)
    ax.set_ylim(n - 0.5, -0.5)  # first track on top
    ax.set_yticks(range(n), [r.name for r in rows], fontsize=8, color=INK)
    ax.xaxis.set_major_locator(MultipleLocator(60))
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
    handles += [Patch(color=TRANSITION_COLOURS[t], alpha=0.5, label=t) for t in used]
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(handles),
        frameon=False,
        fontsize=8,
        labelcolor=INK_SECONDARY,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)
    return path
