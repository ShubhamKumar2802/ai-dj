import numpy as np
import pytest

from experiments.playlist_fallback.chain_render import Junction, TrackPlacement
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT
from experiments.playlist_fallback.transition_map import (
    NAME_CHARS,
    clock,
    draw_transition_map,
    map_layout,
)
from tests.experiments.playlist_islands.fixtures import make_track, window


def _placement(index, start, end, own_start=0.0, scale=1.0, tempo=130.0, name=None):
    return TrackPlacement(
        f"t{index}",
        name or f"Track {index}",
        start,
        end,
        own_start,
        scale,
        tempo,
        np.linspace(0.1, 0.9, 50, dtype=np.float32),
    )


def _mix():
    tracks = [make_track(i) for i in range(3)]
    placements = [
        _placement(0, 0.0, 192.0),
        _placement(1, 185.0, 400.0, own_start=2.0),
        _placement(2, 400.0, 600.0, tempo=111.5),
    ]
    junctions = [
        Junction("t0", "t1", BASS_SWAP, 4, 5.0, 192.0 - 7.0, 192.0),
        Junction("t1", "t2", BRIDGE, 0, None, 396.0, 403.0),
    ]
    return placements, junctions, tracks


def test_row_per_track_in_play_order():
    rows, _ = map_layout(*_mix())
    assert [r.name.split(" ·")[0] for r in rows] == ["Track 0", "Track 1", "Track 2"]
    assert (rows[1].start_s, rows[1].end_s) == (185.0, 400.0)


def test_transition_regions_match_recorded_times():
    _, regions = map_layout(*_mix())
    assert (regions[0].start_s, regions[0].end_s) == (185.0, 192.0)
    assert (regions[0].first_row, regions[1].first_row) == (0, 1)


def test_times_are_in_the_labels():
    _, regions = map_layout(*_mix())
    assert regions[0].label == "3:05–3:12 · 4-bar swap"


def test_bridge_shows_both_tempos():
    _, regions = map_layout(*_mix())
    assert regions[1].transition == BRIDGE
    assert regions[1].label == "6:36–6:43 · bridge 130.0 → 111.5 BPM"


def test_cut_label():
    placements, _, tracks = _mix()
    junctions = [
        Junction("t0", "t1", CUT, 0, None, 100.0, 100.0),
        Junction("t1", "t2", CUT, 0, None, 400.0, 400.0),
    ]
    _, regions = map_layout(placements, junctions, tracks)
    assert regions[0].label == "1:40–1:40 · cut"


def test_tempo_is_on_each_row():
    rows, _ = map_layout(*_mix())
    assert rows[2].name.endswith("· 111.5 BPM")


def test_windows_are_on_the_mix_timeline_and_clipped():
    track = make_track(0)
    track.windows = [window(1, 2, 10.0), window(5, 6, 10.0), window(50, 60, 10.0)]  # 0–20, 40–60 s
    placement = _placement(0, 100.0, 140.0, own_start=10.0, scale=2.0)
    rows, _ = map_layout([placement], [], [track])
    # own 0–20 s lands on 80–120 s and clips at the start; own 40–60 s lands on 160+, past the end
    assert rows[0].windows == [pytest.approx((100.0, 120.0))]


def test_long_names_are_truncated():
    placements, junctions, tracks = _mix()
    placements[0] = _placement(0, 0.0, 192.0, name="x" * 200)
    rows, _ = map_layout(placements, junctions, tracks)
    assert rows[0].name.split(" ·")[0] == "x" * (NAME_CHARS - 1) + "…"


def test_late_label_goes_before_its_region():
    placements, _, tracks = _mix()
    junctions = [
        Junction("t0", "t1", BASS_SWAP, 4, 0.0, 100.0, 107.0),
        Junction("t1", "t2", BASS_SWAP, 4, 0.0, 590.0, 597.0),
    ]
    _, regions = map_layout(placements, junctions, tracks)
    assert regions[0].label_after and not regions[1].label_after


def test_clock():
    assert clock(0) == "0:00" and clock(192.4) == "3:12" and clock(3600) == "60:00"


def test_draws_a_png(tmp_path):
    placements, junctions, tracks = _mix()
    path = draw_transition_map(
        tmp_path / "sub" / "mix_map.png", "mix", placements, junctions, tracks
    )
    assert path.read_bytes()[:4] == b"\x89PNG"


def test_draws_one_track(tmp_path):
    placements, _, tracks = _mix()
    path = draw_transition_map(tmp_path / "m.png", "mix", placements[:1], [], tracks)
    assert path.exists()
