import numpy as np

from experiments.playlist_fallback.chain_render import Junction, RenderedMix, TrackPlacement
from experiments.playlist_fallback.config import load_config
from experiments.playlist_fallback.run_experiment import execute
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT
from render.transition_renderer import StereoPCM
from tests.experiments.playlist_islands.fixtures import make_track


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
                10.0,
                12.0,
            )
            for a, b, p in zip(chain, chain[1:], plans)
        ]
        placements = [
            TrackPlacement(t.id, t.name, 0.0, 20.0, 0.0, 1.0, tempo, np.zeros(0))
            for t, tempo in zip(chain, tempos)
        ]
        return RenderedMix(silence, [0.0] * len(chain), 0.0, junctions, placements)

    return render


def _run(tmp_path, tracks, cfg=None):
    cfg = cfg or load_config()
    cfg.outputs_dir = str(tmp_path / "out")
    analysed, renders, written = [], [], []

    def analyse(paths, cfg_, charts_dir, step):
        analysed.append(paths)
        return tracks, []

    reports = execute(
        cfg,
        analyse=analyse,
        render=_render(renders),
        write=lambda audio, path: written.append(path),
        step=lambda s: None,
    )
    return reports, analysed, renders, written


def _names(written):
    return [p.rsplit("/", 2)[-2:] for p in written]


def _cfg(join=True, cuts=False):
    cfg = load_config()
    cfg.mix.join_islands = join
    cfg.transitions.cut.when_no_entry = cuts
    return cfg


def test_two_limits_two_folders_analysis_once(tmp_path):
    # 130 / 140 needs ~3.7%: a chain (and a mix) only at the 6% limit
    tracks = [make_track(0, bpm=130.0), make_track(1, bpm=140.0), make_track(2, bpm=100.0)]
    reports, analysed, _, written = _run(tmp_path, tracks)
    assert len(analysed) == 1
    assert [r.max_stretch for r in reports] == [0.03, 0.06]
    for folder_name in ("stretch_3pct", "stretch_6pct"):
        folder = tmp_path / "out" / folder_name
        assert (folder / "matrix.png").exists()
        assert (folder / "pairs.csv").exists()
        assert (folder / "summary.md").exists()
    assert _names(written) == [["stretch_6pct", "mix.wav"]]
    assert (tmp_path / "out" / "stretch_6pct" / "mix_map.png").exists()
    assert not (tmp_path / "out" / "stretch_3pct" / "mix_map.png").exists()


def test_two_chains_join_slowest_first_through_a_bridge(tmp_path):
    tracks = [
        make_track(0, bpm=130.0),
        make_track(1, bpm=130.0),
        make_track(2, bpm=100.0),
        make_track(3, bpm=100.0),
    ]
    reports, _, renders, written = _run(tmp_path, tracks)
    ids, tempos, transitions = renders[0]
    assert ids == ["t2", "t3", "t0", "t1"]
    assert tempos == [100.0, 100.0, 130.0, 130.0]
    assert transitions == [BASS_SWAP, BRIDGE, BASS_SWAP]
    assert _names(written)[0] == ["stretch_3pct", "mix.wav"]
    assert len(written) == 2  # one mix per limit, none per island
    assert reports[0].joined is not None
    summary = (tmp_path / "out" / "stretch_3pct" / "summary.md").read_text()
    assert " bridge: " in summary and "## Joined mix" in summary


def test_one_chain_has_no_bridge(tmp_path):
    tracks = [make_track(0), make_track(1)]
    _, _, renders, written = _run(tmp_path, tracks)
    assert [r[2] for r in renders] == [[BASS_SWAP], [BASS_SWAP]]
    assert _names(written)[0] == ["stretch_3pct", "mix.wav"]


def test_no_chains_writes_no_mix(tmp_path):
    tracks = [make_track(0, bpm=130.0), make_track(1, bpm=80.0)]
    reports, _, renders, written = _run(tmp_path, tracks)
    assert renders == [] and written == []
    assert reports[0].joined is None
    summary = (tmp_path / "out" / "stretch_3pct" / "summary.md").read_text()
    assert "No mix: no island has a chain." in summary


def test_joining_off_writes_one_mix_per_island(tmp_path):
    tracks = [
        make_track(0, bpm=130.0),
        make_track(1, bpm=130.0),
        make_track(2, bpm=100.0),
        make_track(3, bpm=100.0),
    ]
    _, _, renders, written = _run(tmp_path, tracks, _cfg(join=False))
    assert [n[1] for n in _names(written)] == ["island_1.wav", "island_2.wav"] * 2
    assert [r[2] for r in renders] == [[BASS_SWAP]] * 4
    folder = tmp_path / "out" / "stretch_3pct"
    assert (folder / "island_1_map.png").exists() and not (folder / "mix.wav").exists()


def test_cut_junction_reaches_the_render_and_summary(tmp_path):
    # the second track has no vocal-free window at all, so it can only come in by a cut
    tracks = [make_track(0), make_track(1, entry=None, exit=None)]
    _, _, renders, _ = _run(tmp_path, tracks, _cfg(cuts=True))
    assert [r[2] for r in renders] == [[CUT], [CUT]]
    summary = (tmp_path / "out" / "stretch_3pct" / "summary.md").read_text()
    assert "→ cut" in summary and "cuts in at bar 1" in summary


def test_shipped_config_has_no_cuts(tmp_path):
    tracks = [make_track(0), make_track(1, entry=None, exit=None)]
    _, _, renders, _ = _run(tmp_path, tracks)
    assert renders == []


def test_rules_are_applied_to_the_analysed_tracks(tmp_path):
    # a 3-bar intro only qualifies through short_intro_entry; a swap, not a cut
    tracks = [make_track(0), make_track(1, entry=(1, 3), exit=None)]
    _, _, renders, _ = _run(tmp_path, tracks)
    assert [r[2] for r in renders] == [[BASS_SWAP], [BASS_SWAP]]


def test_everything_off_matches_strict_rules(tmp_path):
    cfg = _cfg(join=False)
    t = cfg.transitions
    t.trim_entry_to_grid_lock = t.short_intro_entry = False
    t.cut.when_no_entry = t.cut.when_grid_drift = False
    cfg.chain_search = "island"
    tracks = [make_track(0), make_track(1, entry=(1, 3), exit=None)]
    reports, _, renders, _ = _run(tmp_path, tracks, cfg)
    assert renders == []
    assert all(not p.valid for p in reports[0].pairs.values())
