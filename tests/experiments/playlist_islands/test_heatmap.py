from experiments.playlist_islands.config import ScoreConfig
from experiments.playlist_islands.heatmap import draw_matrix, matrix_order, reason_letters
from experiments.playlist_islands.islands import chain_islands, find_islands
from experiments.playlist_islands.pairs import evaluate_all
from experiments.playlist_islands.schema import NO_ENTRY, NO_EXIT, TEMPO, TEMPO_ERROR, PairResult
from tests.experiments.playlist_islands.fixtures import OPTIONS, SCORE, make_track


def _run():
    tracks = [
        make_track(0, bpm=137.0), make_track(1, bpm=130.0), make_track(2, bpm=137.2),
        make_track(3, bpm=130.1, exit=None), make_track(4, bpm=100.0, entry=None),
    ]
    pairs = evaluate_all(tracks, 0.03, OPTIONS, ScoreConfig(**SCORE))
    bpms = {t.id: t.bpm for t in tracks}
    islands = chain_islands(find_islands(tracks, pairs), pairs, bpms, 0.03, 12)
    return tracks, pairs, islands


def test_draws_png(tmp_path):
    tracks, pairs, islands = _run()
    path = draw_matrix(tmp_path / "matrix.png", "test", tracks, islands, pairs)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_order_groups_islands_then_bpm():
    tracks, pairs, islands = _run()
    # 130.0/130.1/137.0/137.2 are within 3% of each other, so they form one island
    assert [t.id for t in matrix_order(tracks, islands)] == ["t1", "t3", "t0", "t2", "t4"]


def test_reason_letters():
    assert reason_letters(PairResult("a", "b", 0, reasons=[TEMPO, NO_EXIT, NO_ENTRY])) == "ten"
    assert reason_letters(PairResult("a", "b", 0, reasons=[TEMPO], near_miss=TEMPO_ERROR)) == "t~"
    assert reason_letters(PairResult("a", "b", 0, reasons=[NO_ENTRY])) == "n"
