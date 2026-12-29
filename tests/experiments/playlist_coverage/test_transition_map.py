import matplotlib.pyplot as plt
import numpy as np
import pytest

from experiments.playlist_coverage.schema import OUTRO
from experiments.playlist_coverage.transition_map import (
    RELAXED,
    build_figure,
    coverage_layout,
    draw_transition_map,
    tick_step,
)
from experiments.playlist_fallback.chain_render import Junction, TrackPlacement
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE
from tests.experiments.playlist_coverage.fixtures import make
from tests.experiments.playlist_islands.fixtures import window


def _placement(index, start, end, tempo=130.0):
    return TrackPlacement(
        f"t{index}",
        f"Track {index}",
        start,
        end,
        0.0,
        1.0,
        tempo,
        np.linspace(0.1, 0.9, 50, dtype=np.float32),
    )


def _mix(n=25, length=96.0):
    """`n` tracks of `length` s each, a bass swap between neighbours, and bridges before
    tracks 10 and 20 (three chains)."""
    tracks = [make(i) for i in range(n)]
    tempos = [111.5 if i < 10 else 133.6 if i < 20 else 140.9 for i in range(n)]
    placements = [_placement(i, i * length, (i + 1) * length, tempos[i]) for i in range(n)]
    junctions = [
        Junction(
            f"t{i}",
            f"t{i + 1}",
            BRIDGE if i + 1 in (10, 20) else BASS_SWAP,
            0 if i + 1 in (10, 20) else 4,
            None,
            (i + 1) * length - 7,
            (i + 1) * length,
        )
        for i in range(n - 1)
    ]
    return tracks, placements, junctions


def test_row_per_track_in_play_order():
    tracks, placements, junctions = _mix()
    layout = coverage_layout(placements, junctions, tracks)
    assert len(layout.rows) == 25
    assert [r.name.split(" ·")[0] for r in layout.rows] == [f"Track {i}" for i in range(25)]


def test_times_match_the_mix():
    tracks, placements, junctions = _mix(3)
    junctions[0] = Junction("t0", "t1", BASS_SWAP, 4, 0.0, 192.0, 199.0)
    layout = coverage_layout(placements, junctions, tracks)
    region = layout.regions[0]
    assert (region.start_s, region.end_s) == (192.0, 199.0)
    assert region.label.startswith("3:12–3:19")


def test_bridges_between_several_chains():
    tracks, placements, junctions = _mix()
    layout = coverage_layout(placements, junctions, tracks)
    bridges = [r for r in layout.regions if r.transition == BRIDGE]
    assert [r.first_row for r in bridges] == [9, 19]
    assert "111.5 → 133.6 BPM" in bridges[0].label and "133.6 → 140.9 BPM" in bridges[1].label
    assert layout.rows[0].name.endswith("111.5 BPM") and layout.rows[24].name.endswith("140.9 BPM")


def test_final_echo_out_on_the_last_row():
    tracks, placements, junctions = _mix(3)
    outro = Junction("t2", "", OUTRO, 4, None, 280.0, 288.0)
    layout = coverage_layout(placements, junctions, tracks, outro)
    assert (layout.outro.start_s, layout.outro.end_s, layout.outro.row) == (280.0, 288.0, 2)
    assert layout.outro.label == "4:40–4:48 · echo-out"


def test_echo_out_shares_the_last_label_when_both_sit_on_the_last_row():
    tracks, placements, junctions = _mix(25)  # late in the mix: labels go before regions
    outro = Junction("t24", "", OUTRO, 4, None, 2390.0, 2400.0)
    layout = coverage_layout(placements, junctions, tracks, outro)
    assert not layout.regions[-1].label_after
    assert layout.regions[-1].label.endswith(", then 39:50–40:00 · echo-out")
    assert layout.outro.label == "" and layout.outro.row == 24


def test_relaxed_windows_apart_from_clean_ones():
    tracks, placements, junctions = _mix(3)
    relaxed = window(20, 23, 2.0)
    tracks[1].windows = [*tracks[1].windows, relaxed]
    tracks[1].relaxed_windows = [relaxed]
    layout = coverage_layout(placements, junctions, tracks)
    start = placements[1].mix_start_s
    assert layout.relaxed[1] == [(start + 38.0, start + 46.0)]
    assert (start + 38.0, start + 46.0) not in layout.rows[1].windows
    assert layout.relaxed[0] == layout.relaxed[2] == []
    fig = build_figure("map", layout)
    colours = {tuple(np.round(c.get_facecolor()[0][:3], 3)) for c in fig.axes[0].collections}
    plt.close(fig)
    rgb = tuple(round(int(RELAXED[i : i + 2], 16) / 255, 3) for i in (1, 3, 5))
    assert rgb in colours


@pytest.mark.parametrize("minutes", [5, 17, 37, 40, 60])
def test_axis_labels_never_overlap(minutes):
    tracks, placements, junctions = _mix(25, minutes * 60 / 25)
    fig = build_figure("map", coverage_layout(placements, junctions, tracks))
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = sorted(
        (
            label.get_window_extent(renderer)
            for label in fig.axes[0].get_xticklabels()
            if label.get_text() and label.get_visible()
        ),
        key=lambda b: b.x0,
    )
    plt.close(fig)
    assert len(boxes) >= 4
    assert all(a.x1 < b.x0 for a, b in zip(boxes, boxes[1:]))


def test_tick_step_grows_with_length():
    assert tick_step(17 * 60) == 120 and tick_step(10 * 60) == 60 and tick_step(40 * 60) == 180


def test_draw_writes_png(tmp_path):
    tracks, placements, junctions = _mix(5)
    path = draw_transition_map(
        tmp_path / "m" / "mix_map.png",
        "map",
        placements,
        junctions,
        tracks,
        Junction("t4", "", OUTRO, 4, None, 470.0, 478.0),
    )
    assert path.exists() and path.stat().st_size > 10_000
