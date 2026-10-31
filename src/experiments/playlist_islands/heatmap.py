"""Matrix PNG: rows A, columns B, ordered by island then BPM, so islands sit on the diagonal.

Valid cells are coloured by score (darker = better) with the score and swap bars printed;
invalid cells are grey with reason letters (t = tempo too far, e = A has no exit, n = B has no
entry, g = grid drift); `~` marks a near-miss; the diagonal is blank; island blocks are outlined.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from experiments.playlist_islands.islands import Island  # noqa: E402
from experiments.playlist_islands.schema import (  # noqa: E402
    GRID_DRIFT,
    NO_ENTRY,
    NO_EXIT,
    TEMPO,
    PairResult,
    TrackAnalysis,
)

NAME_CHARS = 24


def reason_letters(pair: PairResult) -> str:
    letters = "".join(
        letter
        for reason, letter in ((TEMPO, "t"), (NO_EXIT, "e"), (NO_ENTRY, "n"), (GRID_DRIFT, "g"))
        if reason in pair.reasons
    )
    return letters + ("~" if pair.near_miss else "")


def matrix_order(tracks: list[TrackAnalysis], islands: list[Island]) -> list[TrackAnalysis]:
    by_id = {t.id: t for t in tracks}
    return [
        by_id[tid]
        for island in islands
        for tid in sorted(island.tracks, key=lambda i: (by_id[i].bpm, by_id[i].index))
    ]


def draw_matrix(
    path: Path,
    title: str,
    tracks: list[TrackAnalysis],
    islands: list[Island],
    pairs: dict[tuple[str, str], PairResult],
) -> Path:
    ordered = matrix_order(tracks, islands)
    n = len(ordered)
    scores = np.full((n, n), np.nan)
    for i, a in enumerate(ordered):
        for j, b in enumerate(ordered):
            if i != j and pairs[(a.id, b.id)].valid:
                scores[i, j] = pairs[(a.id, b.id)].score

    size = max(6.0, 0.55 * n + 3.5)
    fig, ax = plt.subplots(figsize=(size + 1.5, size), dpi=110)
    ax.set_facecolor("#e6e6e6")
    image = ax.imshow(np.ma.masked_invalid(scores), cmap="viridis", vmin=0, vmax=1)

    for i, a in enumerate(ordered):
        for j, b in enumerate(ordered):
            if i == j:
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color="white"))
                continue
            pair = pairs[(a.id, b.id)]
            if pair.valid:
                ax.text(j, i, f"{pair.score:.2f}\n{pair.swap_bars}b", ha="center", va="center",
                        fontsize=6,
                        color="white" if pair.score < 0.55 else "black")
            else:
                ax.text(j, i, reason_letters(pair), ha="center", va="center", fontsize=7,
                        color="#555555")

    start = 0
    for island in islands:  # outline each island's block
        size_i = len(island.tracks)
        ax.add_patch(Rectangle((start - 0.5, start - 0.5), size_i, size_i, fill=False,
                               edgecolor="#d62728", linewidth=1.5))
        start += size_i

    labels = [f"{t.name[:NAME_CHARS]} ({t.bpm:.1f})" for t in ordered]
    ax.set_xticks(range(n), labels, rotation=60, ha="right", fontsize=7)
    ax.set_yticks(range(n), labels, fontsize=7)
    ax.set_xlabel("B (enters at its vocal-free entry window)")
    ax.set_ylabel("A (leaves at its vocal-free exit)")
    ax.set_title(
        f"{title}\nscore (0 = best) and swap bars · t = tempo · e = A no exit · "
        "n = B no entry · g = grid drift · ~ = near-miss",
        fontsize=9,
    )
    fig.colorbar(image, ax=ax, fraction=0.04, label="rank score (lower = better)")
    fig.tight_layout()

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path
