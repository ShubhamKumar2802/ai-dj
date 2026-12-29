import csv

import numpy as np
import pytest

from experiments.playlist_fallback.chain_render import Junction, TrackPlacement
from experiments.playlist_fallback.config import (
    BridgeConfig,
    CutConfig,
    MixConfig,
    TransitionsConfig,
)
from experiments.playlist_fallback.report import (
    COLUMNS,
    FallbackReport,
    MixInfo,
    render_summary,
    write_pairs_csv,
)
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT, FallbackPair
from experiments.playlist_islands.islands import Island
from experiments.playlist_islands.report import CSV_COLUMNS
from tests.experiments.playlist_islands.fixtures import make_track


def _placement(track_id, tempo):
    return TrackPlacement(track_id, track_id, 0.0, 10.0, 0.0, 1.0, tempo, np.zeros(0))


def _report(join=False):
    a = make_track(0, entry=(1, 16))
    b = make_track(1, entry=None)
    c = make_track(2, entry=(1, 3))
    d = make_track(3, bpm=100.0)
    done = dict(key_term=0.1, swap_term=1.0, energy_term=0.2)
    pairs = {
        ("t0", "t1"): FallbackPair(
            "t0", "t1", 0.0, swap_bars=0, transition=CUT, cut_entry_bar=1, score=0.6, **done
        ),
        ("t1", "t2"): FallbackPair(
            "t1", "t2", 0.0, swap_bars=4, transition=BASS_SWAP, score=0.4, grid_drift_ms=3.0, **done
        ),
    }
    island = Island(
        number=1,
        tracks=["t0", "t1", "t2"],
        chain=["t0", "t1", "t2"],
        chain_score=1.0,
        reason="tempo range 100.0–100.0 BPM too large to search",
    )
    singleton = Island(number=2, tracks=["t3"])
    mix = MixInfo(
        "mix.wav",
        "mix_map.png",
        [0.0, 0.0, 0.0],
        -1.0,
        300.0,
        [
            Junction("t0", "t1", CUT, 0, None, 60.0, 60.0),
            Junction("t1", "t2", BASS_SWAP, 4, 3.0, 192.0, 199.0),
            Junction("t2", "t3", BRIDGE, 0, None, 250.0, 257.0),
        ],
        [
            _placement("t0", 130.0),
            _placement("t1", 130.0),
            _placement("t2", 130.0),
            _placement("t3", 100.0),
        ],
    )
    transitions = TransitionsConfig(
        trim_entry_to_grid_lock=True,
        short_intro_entry=False,
        cut=CutConfig(when_no_entry=True, when_grid_drift=False, penalty=0.25, max_per_chain=None),
    )
    mix_config = MixConfig(
        join_islands=join,
        bridge=BridgeConfig(type="echo_out", fade_bars=4, tail_bars=2, feedback=0.5),
    )
    return FallbackReport(
        0.03,
        [a, b, c, d],
        [],
        pairs,
        [island, singleton],
        {1: mix},
        "m.png",
        transitions=transitions,
        chain_search="tempo_ranges",
        min_swap=4,
        threshold_db=12.0,
        mix=mix_config,
        joined=mix if join else None,
    )


def test_columns_are_playlist_islands_plus_transition():
    assert [c for c in COLUMNS if c != "transition"] == CSV_COLUMNS
    assert COLUMNS.index("transition") == COLUMNS.index("swap_bars") - 1


def test_cut_pair_row(tmp_path):
    path = write_pairs_csv(tmp_path / "pairs.csv", _report())
    rows = {(r["a_id"], r["b_id"]): r for r in csv.DictReader(path.open())}
    cut = rows[("t0", "t1")]
    assert (cut["transition"], cut["swap_bars"], cut["valid"]) == ("cut", "0", "yes")
    assert rows[("t1", "t2")]["transition"] == "bass swap"


def test_settings_on_record():
    text = render_summary(_report())
    assert "**Trim entry to grid lock:** on" in text
    assert "**Short intro entry:** off" in text
    assert "**Cut when B has no entry:** on" in text
    assert "**Cut on grid drift:** off" in text
    assert "**Cut penalty:** 0.25" in text
    assert "**Maximum cuts per chain:** unlimited" in text
    assert "**Chain search:** tempo_ranges" in text
    assert "**Window threshold:** 12 dB below loud singing" in text
    assert "**Join islands:** off" in text
    assert "**Bridge:** echo_out, 4 fade bars, 2 tail bars, feedback 0.5" in text


def test_cut_junction_has_no_drift():
    lines = render_summary(_report()).splitlines()
    cut = next(line for line in lines if "→ cut" in line)
    assert "drift" not in cut
    assert next(line for line in lines if "4-bar swap" in line).endswith("remaining drift 3 ms")


def test_track_entered_by_cut_says_so():
    assert "cuts in at bar 1" in render_summary(_report())


def test_entry_types_in_table():
    text = render_summary(_report())
    assert "| bars 1–16 | window |" in text
    assert "| none | none |" in text
    assert "| bars 1–3 | short intro |" in text


def test_skipped_range_is_reported():
    assert "Not searched: tempo range 100.0–100.0 BPM too large" in render_summary(_report())


def test_cut_cell_is_explained():
    assert "a cut cell reads `0b`" in render_summary(_report())


@pytest.mark.parametrize("join", [False, True])
def test_transition_times_in_the_summary(join):
    text = render_summary(_report(join))
    assert "→ cut at 1:00–1:00" in text
    assert "4-bar swap at 3:12–3:19" in text


def test_per_island_mix_and_map_when_not_joining():
    text = render_summary(_report(join=False))
    assert "## Joined mix" not in text
    assert "**Mix:** `mix.wav`" in text and "**Map:** `mix_map.png`" in text


def test_joined_section():
    text = render_summary(_report(join=True))
    assert "## Joined mix" in text
    assert text.count("**Mix:** `mix.wav`") == 1 and "**Map:** `mix_map.png`" in text
    assert "- 3:12–3:19 4-bar swap: Track 1 → Track 2" in text


def test_bridge_in_the_summary():
    text = render_summary(_report(join=True))
    line = next(line for line in text.splitlines() if " bridge: " in line)
    assert line == "- 4:10–4:17 bridge: Track 2 (130.0 BPM) → Track 3 (100.0 BPM)"


def test_no_chains_says_so():
    report = _report(join=True)
    report.joined = None
    assert "No mix: no island has a chain." in render_summary(report)


def test_singletons_are_listed():
    summary = render_summary(_report(join=True))
    assert "- Track 3 (100.0 BPM, 8A)" in summary.split("## Singletons")[1]
