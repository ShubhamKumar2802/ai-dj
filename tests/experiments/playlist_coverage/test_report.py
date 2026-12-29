import csv

import numpy as np

from experiments.playlist_coverage.config import load_config
from experiments.playlist_coverage.pairs import CoveragePair
from experiments.playlist_coverage.report import (
    COLUMNS,
    NO_VALID_PAIR,
    NO_WINDOWS,
    NOT_CHAINED,
    ONLY_ENTRY,
    ONLY_EXIT,
    TEMPO_TOO_FAR,
    CoverageMixInfo,
    CoverageReport,
    dropped_reason,
    render_summary,
    write_pairs_csv,
)
from experiments.playlist_coverage.schema import OUTRO
from experiments.playlist_coverage.search import Chain
from experiments.playlist_fallback.chain_render import Junction, TrackPlacement
from experiments.playlist_fallback.report import COLUMNS as FALLBACK_COLUMNS
from experiments.playlist_fallback.schema import BASS_SWAP
from experiments.playlist_islands.islands import Island
from experiments.playlist_islands.schema import GRID_DRIFT, TEMPO
from tests.experiments.playlist_coverage.fixtures import make


def _pair(a, b, valid=True, reasons=(), vocal=0.0):
    p = CoveragePair(a, b, 0.01, reasons=list(reasons))
    if valid:
        p.transition, p.swap_bars, p.score = BASS_SWAP, 4, 0.4 + 0.3 * vocal
        p.key_term, p.swap_term, p.energy_term, p.grid_drift_ms = 0.1, 0.75, 0.2, 3.0
        p.vocal_term = vocal
    return p


def _report(beam=False):
    cfg = load_config()
    t = [
        make(0),
        make(1, exit_step=2),
        make(2),
        make(3, entry=None, exit=None),
        make(4, exit=None),
        make(5, entry=None),
        make(6, bpm=90.0),
        make(7),
        make(8),
    ]
    t[1].relaxed_windows = [t[1].exit_window]
    t[2].over_target_s = 205.0
    ids = [x.id for x in t]
    pairs = {}
    for a in ids:
        for b in ids:
            if a == b:
                continue
            if "t6" in (a, b):
                pairs[(a, b)] = _pair(a, b, valid=False, reasons=[TEMPO])
            elif "t7" in (a, b):
                pairs[(a, b)] = _pair(a, b, valid=False, reasons=[GRID_DRIFT])
            else:
                pairs[(a, b)] = _pair(a, b, valid=False, reasons=["x"])
    for a, b, vocal in (("t0", "t1", 0.0), ("t1", "t2", 1.0), ("t2", "t8", 0.0), ("t8", "t0", 0.0)):
        pairs[(a, b)] = _pair(a, b, vocal=vocal)
    chain = Chain(1, 1, ["t0", "t1", "t2"], 1.2, 130.0, beam)
    placements = [
        TrackPlacement(i, f"Track {i[1]}", s, e, 0.0, 1.0, 130.0, np.zeros(0))
        for i, s, e in (("t0", 0.0, 100.0), ("t1", 93.0, 200.0), ("t2", 193.0, 330.0))
    ]
    junctions = [
        Junction("t0", "t1", BASS_SWAP, 4, 2.0, 93.0, 100.0),
        Junction("t1", "t2", BASS_SWAP, 4, 2.0, 193.0, 200.0),
    ]
    mix = CoverageMixInfo(
        "out/mix.wav",
        "out/mix_map.png",
        [0.0] * 3,
        -1.0,
        330.0,
        junctions,
        placements,
        outro=Junction("t2", "", OUTRO, 4, None, 313.0, 330.0),
    )
    report = CoverageReport(
        0.03,
        t,
        [],
        pairs,
        [Island(1, ids)],
        transitions=cfg.transitions,
        chain_search=cfg.chain_search,
        min_swap=cfg.min_swap_bars,
        threshold_db=cfg.windows.threshold_db,
        mix=cfg.mix,
        joined=mix,
        coverage=cfg.coverage,
        chains=[chain],
    )
    return report


def test_every_dropped_reason():
    r = _report()
    by_id = {t.id: t for t in r.tracks}
    reasons = {
        tid: dropped_reason(by_id[tid], r.pairs) for tid in ("t3", "t4", "t5", "t6", "t7", "t8")
    }
    assert reasons == {
        "t3": NO_WINDOWS,
        "t4": ONLY_ENTRY,
        "t5": ONLY_EXIT,
        "t6": TEMPO_TOO_FAR,
        "t7": NO_VALID_PAIR,
        "t8": NOT_CHAINED,
    }
    text = render_summary(r)
    assert "## Dropped tracks (6)" in text
    assert f"Track 8 (130.0 BPM, 8A): {NOT_CHAINED}" in text
    assert "**In the mix:** 3 of 9 analysed tracks" in text


def test_beam_search_chain_is_marked():
    assert "found by beam search" not in render_summary(_report())
    assert "found by beam search, so possibly not the best" in render_summary(_report(beam=True))


def test_relaxed_windows_listed_with_their_threshold():
    text = render_summary(_report())
    assert "- Track 1: exit bars 41–56 at 8 dB" in text
    assert "vocal 1.00" in text  # the pair using it carries its vocal term


def test_over_target_flag_with_play_time():
    r = _report()
    r.chains = [Chain(1, 1, ["t0", "t2", "t1"], 1.2, 130.0, False)]  # t2 mid-chain
    r.pairs[("t0", "t2")] = _pair("t0", "t2")
    r.pairs[("t2", "t1")] = _pair("t2", "t1")
    text = render_summary(r)
    assert "- Track 2: exit bars 41–56 after 3:25 of play" in text
    r.chains = [Chain(1, 1, ["t0", "t1", "t2"], 1.2, 130.0, False)]  # t2 ends its chain
    assert "after 3:25 of play" not in render_summary(r)


def test_settings_and_mix_on_record():
    text = render_summary(_report())
    for line in (
        "- **Threshold ladder:** 12 → 10 → 8 dB",
        "- **Vocal weight:** 0.3",
        "- **Further chains:** on (minimum 3 tracks)",
        "- **Beam search:** width 5000",
        "- **Play target:** 2:00",
        "- **Half-time:** off",
        "- **Window threshold:** 12 dB below loud singing",
        "- **Bridge:** echo_out, 4 fade bars, 2 tail bars, feedback 0.5",
        "- 5:13–5:30 echo-out: Track 2 (the play target)",
        "3 tracks, 0 bridges",
    ):
        assert line in text, line
    assert "plays 1:33" in text  # t0: 0.0 s to its swap at 93.0 s


def test_pairs_csv_adds_columns_after_fallbacks(tmp_path):
    path = write_pairs_csv(tmp_path / "pairs.csv", _report())
    rows = list(csv.reader(path.open()))
    assert rows[0] == COLUMNS and COLUMNS[: len(FALLBACK_COLUMNS)] == FALLBACK_COLUMNS
    row = next(r for r in rows[1:] if r[0] == "t1" and r[2] == "t2")
    assert row[-3:] == ["1.000", "8", "12"]
