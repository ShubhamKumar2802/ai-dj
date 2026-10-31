import csv

from experiments.playlist_islands.chain_mix import Junction
from experiments.playlist_islands.config import ScoreConfig
from experiments.playlist_islands.islands import chain_islands, find_islands
from experiments.playlist_islands.pairs import evaluate_all
from experiments.playlist_islands.report import (
    CSV_COLUMNS,
    MixInfo,
    RunReport,
    render_summary,
    write_pairs_csv,
)
from experiments.playlist_islands.schema import TrackFailure
from tests.experiments.playlist_islands.fixtures import OPTIONS, SCORE, make_track

SC = ScoreConfig(**SCORE)


def _report(tracks, failures=(), **kw):
    pairs = evaluate_all(tracks, 0.03, OPTIONS, SC)
    bpms = {t.id: t.bpm for t in tracks}
    islands = chain_islands(find_islands(tracks, pairs), pairs, bpms, 0.03, 12)
    return RunReport(
        max_stretch=0.03, tracks=tracks, failures=list(failures), pairs=pairs, islands=islands,
        **kw,
    )


def test_csv_has_one_row_per_directed_pair(tmp_path):
    tracks = [make_track(i, bpm=120 + 3 * i) for i in range(15)]
    path = write_pairs_csv(tmp_path / "pairs.csv", _report(tracks))
    with path.open() as f:
        rows = list(csv.reader(f))
    assert rows[0] == CSV_COLUMNS
    assert len(rows) - 1 == 210


def test_summary_sections():
    tracks = [
        make_track(0, bpm=137.0),  # island 1 with t1, t2, t3
        make_track(1, bpm=137.1),
        make_track(2, bpm=137.2, exit=None),
        make_track(3, bpm=137.3, exit=None),  # second exit-less track: left out
        make_track(4, bpm=100.0),  # singleton
        make_track(5, bpm=60.0),  # half of t6's 120 BPM -> tempo-error near-miss
        make_track(6, bpm=120.0),
    ]
    report = _report(tracks, failures=[TrackFailure("bad.mp3", "ValueError: cannot decode")])
    chain = report.islands[0].chain
    report.mixes[1] = MixInfo(
        "out/island_1.wav", 137.15, [0.0] * len(chain), 3.2, 245.0,
        [Junction(a, b, 16, 12.0) for a, b in zip(chain, chain[1:])],
    )
    text = render_summary(report)
    assert "max stretch 3%" in text
    assert "### Island 1 (4 tracks)" in text
    assert "Chain at 137.15 BPM" in text
    assert "16-bar swap" in text and "remaining drift 12 ms" in text
    assert "stretched" in text
    assert "Left out" in text
    assert "out/island_1.wav" in text and "4:05" in text
    assert "## Singletons" in text and "Track 4 (100.0 BPM" in text
    assert "half/double-tempo" in text
    assert "bad.mp3" in text


def test_invalid_pair_row_shows_grid_drift(tmp_path):
    a = make_track(0, bpm=131.0)
    b = make_track(1, bpm=131.0, entry=(1, 8))
    b.downbeats = [i * 1.45 for i in range(8)] + [7 * 1.45 + i * 240 / 131 for i in range(1, 94)]
    pairs = evaluate_all([a, b], 0.03, OPTIONS, SC, max_grid_drift_ms=50)
    report = RunReport(0.03, [a, b], [], pairs, [])
    with write_pairs_csv(tmp_path / "pairs.csv", report).open() as f:
        rows = {(r["a_id"], r["b_id"]): r for r in csv.DictReader(f)}
    row = rows[("t0", "t1")]
    assert float(row["grid_drift_ms"]) > 50
    assert row["valid"] == "no" and "grid drift" in row["reasons"]
