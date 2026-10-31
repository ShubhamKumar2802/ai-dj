import numpy as np

from experiments.playlist_islands.chain_mix import ChainMix, Junction
from experiments.playlist_islands.config import load_config
from experiments.playlist_islands.run_experiment import execute
from render.transition_renderer import StereoPCM
from tests.experiments.playlist_islands.fixtures import make_track


def test_two_limits_two_folders_analysis_once(tmp_path):
    cfg = load_config()
    cfg.outputs_dir = str(tmp_path / "out")
    # 130 / 140 needs ~3.7%: an island (and a mix) only at the 6% limit
    tracks = [make_track(0, bpm=130.0), make_track(1, bpm=140.0), make_track(2, bpm=100.0)]
    calls = {"analyse": 0, "render": 0}

    def analyse(paths, cfg_, charts_dir, step):
        calls["analyse"] += 1
        return tracks, []

    def render(chain, bars, crossover, peak):
        calls["render"] += 1
        silence = StereoPCM(np.zeros((480, 2), dtype=np.float32), 48000)
        junctions = [Junction(a.id, b.id, n, 0.0) for a, b, n in zip(chain, chain[1:], bars)]
        return ChainMix(silence, 134.8, [0.0] * len(chain), 0.0, junctions)

    written = []
    reports = execute(cfg, analyse=analyse, render=render,
                      write=lambda audio, path: written.append(path), step=lambda s: None)

    assert calls["analyse"] == 1
    assert [r.max_stretch for r in reports] == [0.03, 0.06]
    for folder_name in ("stretch_3pct", "stretch_6pct"):
        folder = tmp_path / "out" / folder_name
        assert (folder / "matrix.png").exists()
        assert (folder / "pairs.csv").exists()
        assert (folder / "summary.md").exists()
    assert [p.rsplit("/", 2)[-2:] for p in written] == [["stretch_6pct", "island_1.wav"]]
