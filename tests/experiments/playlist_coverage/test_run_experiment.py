import numpy as np
import pytest

from experiments.playlist_coverage.config import load_config
from experiments.playlist_coverage.run_experiment import (
    SOURCE_FILE,
    claim_outputs,
    execute,
    track_source,
)
from experiments.playlist_fallback.chain_render import Junction, RenderedMix, TrackPlacement
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE
from render.transition_renderer import StereoPCM
from tests.experiments.playlist_coverage.fixtures import make


def _render(calls):
    def render(chain, tempos, plans, crossover, peak, bridge):
        calls.append(([t.id for t in chain], tempos, [p.transition for p in plans]))
        silence = StereoPCM(np.zeros((480, 2), dtype=np.float32), 48000)
        junctions = [
            Junction(
                a.id,
                b.id,
                p.transition,
                p.swap_bars,
                0.0 if p.transition == BASS_SWAP else None,
                10.0 * n + 8,
                10.0 * n + 10,
            )
            for n, (a, b, p) in enumerate(zip(chain, chain[1:], plans), start=1)
        ]
        placements = [
            TrackPlacement(t.id, t.name, 10.0 * n, 10.0 * n + 10, 0.0, 1.0, tempo, np.zeros(0))
            for n, (t, tempo) in enumerate(zip(chain, tempos))
        ]
        return RenderedMix(silence, [0.0] * len(chain), 0.0, junctions, placements)

    return render


def _cfg(tmp_path):
    cfg = load_config()
    cfg.outputs_dir = str(tmp_path / "out")
    cfg.coverage.play_target_s = None
    return cfg


def _run(cfg, tracks):
    renders, written = [], []

    def analyse(paths, cfg_, charts_dir, step):
        return tracks, []

    reports = execute(
        cfg,
        analyse=analyse,
        render=_render(renders),
        write=lambda audio, path: written.append(path),
        step=lambda s: None,
    )
    return reports, renders, written


def _sets():
    """Two groups ~10% apart, each a 3-track line: two chains at 3%, joined by a bridge."""
    slow = [make(i, bpm=120.0) for i in range(3)]
    fast = [make(i + 3, bpm=132.0) for i in range(3)]
    return slow + fast


def test_five_files_per_stretch_folder(tmp_path):
    cfg = _cfg(tmp_path)
    reports, renders, written = _run(cfg, _sets())
    out = tmp_path / "out"
    for folder in ("stretch_3pct", "stretch_6pct"):
        for name in ("mix_map.png", "matrix.png", "pairs.csv", "summary.md"):
            assert (out / folder / name).exists(), (folder, name)
    assert [p.rsplit("/", 2)[-2:] for p in written] == [
        ["stretch_3pct", "mix.wav"],
        ["stretch_6pct", "mix.wav"],
    ]
    summary = (out / "stretch_3pct" / "summary.md").read_text()
    assert "- **Threshold ladder:** 12 → 10 → 8 dB" in summary
    assert (out / SOURCE_FILE).read_text().strip() == "tracks_dir: music/hybrid-set"


def test_two_tempo_groups_join_by_bridge(tmp_path):
    reports, renders, _ = _run(_cfg(tmp_path), _sets())
    chain_ids, tempos, transitions = renders[0]
    assert len(reports[0].chains) == 2
    assert transitions.count(BRIDGE) == 1 and len(chain_ids) == 6
    assert tempos == sorted(tempos)


def test_another_sets_folder_refused(tmp_path):
    cfg = _cfg(tmp_path)
    _run(cfg, _sets())
    other = _cfg(tmp_path)
    other.tracks_dir = "music/gold-set"
    with pytest.raises(ValueError, match="another set"):
        _run(other, _sets())


def test_same_set_may_rerun(tmp_path):
    cfg = _cfg(tmp_path)
    _run(cfg, _sets())
    _run(cfg, _sets())


def test_track_list_source_is_a_digest():
    cfg = load_config()
    cfg.tracks_dir, cfg.tracks = None, ["a.mp3", "b.mp3"]
    assert track_source(cfg).startswith("tracks: 2 paths, sha256 ")


def test_claim_writes_marker(tmp_path):
    claim_outputs(tmp_path / "o", "tracks_dir: x")
    assert (tmp_path / "o" / SOURCE_FILE).read_text() == "tracks_dir: x\n"
