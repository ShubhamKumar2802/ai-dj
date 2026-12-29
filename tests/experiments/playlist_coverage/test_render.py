import numpy as np
import pytest

from experiments.playlist_coverage.render import plan_mix, render_plan
from experiments.playlist_coverage.schema import OUTRO, from_analysis
from experiments.playlist_coverage.search import Chain
from experiments.playlist_fallback.chain_render import render_mix
from experiments.playlist_fallback.config import BridgeConfig
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, FallbackPair
from experiments.vocal_free_windows.mix import to_sample
from tests.experiments.playlist_fallback.test_chain_render import _identity, _tones, _track

BRIDGE_CFG = BridgeConfig(type="echo_out", fade_bars=4, tail_bars=2, feedback=0.5)


def _cov(index, n_bars, entry, exit, duration, bpm=480):
    return from_analysis(_track(index, n_bars, entry, exit, duration, bpm=bpm))


def _pairs(*links):
    return {
        (a.id, b.id): FallbackPair(a.id, b.id, 0.0, swap_bars=4, transition=BASS_SWAP)
        for a, b in links
    }


def _render(audio):
    def render(tracks, tempos, plans, crossover, peak, bridge):
        return render_mix(
            tracks,
            tempos,
            plans,
            crossover,
            peak,
            bridge,
            load=lambda p: audio[p],
            stretch=_identity,
        )

    return render


def _audio(*tracks):
    return {t.path: _tones(t.duration, 300 + 100 * t.index) for t in tracks}


def _one_chain():
    a = _cov(0, 24, None, (21, 24), 12.0)  # exits 10.0 s
    b = _cov(1, 200, (5, 8), None, 100.0)  # enters at its 2.0 s, no exit
    return a, b, [Chain(1, 1, [a.id, b.id], 0.1, 480.0, False)]


def test_no_target_is_fallbacks_render():
    a, b, chains = _one_chain()
    audio = _audio(a, b)
    plan = plan_mix(chains, {a.id: a, b.id: b}, _pairs((a, b)), None)
    assert plan.outro_bar is None and plan.stopped == {}
    mine = render_plan(plan, 200.0, -1.0, BRIDGE_CFG, _render(audio))
    theirs = render_mix(
        [a, b],
        [480.0, 480.0],
        plan.plans,
        200.0,
        -1.0,
        BRIDGE_CFG,
        load=lambda p: audio[p],
        stretch=_identity,
    )
    assert np.array_equal(mine.audio.samples, theirs.audio.samples) and mine.outro is None


def test_final_track_echoes_out_at_the_target():
    a, b, chains = _one_chain()
    plan = plan_mix(chains, {a.id: a, b.id: b}, _pairs((a, b)), 30.0)
    assert plan.outro_bar == 65  # 32.0 s, 30.0 s after its entry at 2.0 s
    mix = render_plan(plan, 200.0, -1.0, BRIDGE_CFG, _render(_audio(a, b)))
    # b's 32.0 s lands at 40.0 s; 4 fade bars of 0.5 s, then 2 tail bars of 4 x 0.125 s beats
    assert mix.audio.samples.shape[0] == to_sample(40.0) + to_sample(2.0) + to_sample(1.0)
    assert mix.outro.transition == OUTRO
    assert (mix.outro.mix_start_s, mix.outro.mix_end_s) == pytest.approx((40.0, 43.0))
    assert mix.placements[-1].mix_end_s == pytest.approx(43.0)
    assert np.max(np.abs(mix.audio.samples)) == pytest.approx(10 ** (-1 / 20), abs=1e-4)
    assert np.max(np.abs(mix.audio.samples[-100:])) < 1e-3  # silent by the end of the tail


def test_whole_final_track_within_target_plays_to_its_end():
    a, b, chains = _one_chain()
    plan = plan_mix(chains, {a.id: a, b.id: b}, _pairs((a, b)), 500.0)
    assert plan.outro_bar is None


def _two_chains(c_exit):
    a = _cov(0, 24, None, (21, 24), 12.0)
    b = _cov(1, 200, (5, 8), (41, 48), 100.0)
    c = _cov(2, 200, (1, 8), c_exit, 100.0, bpm=480)
    d = _cov(3, 200, (5, 8), None, 100.0, bpm=480)
    chains = [
        Chain(1, 1, [a.id, c.id], 0.1, 480.0, False),
        Chain(1, 2, [b.id, d.id], 0.1, 480.0, False),
    ]
    by_id = {t.id: t for t in (a, b, c, d)}
    return chains, by_id, _pairs((a, c), (b, d))


def test_chain_end_with_an_early_exit_keeps_it():
    chains, by_id, pairs = _two_chains((40, 47))  # 19.5 s into its play
    plan = plan_mix(chains, by_id, pairs, 30.0)
    assert plan.stopped == {} and plan.tracks[1].exit_bar == 40
    assert plan.plans[1].transition == BRIDGE


def test_chain_end_with_a_late_exit_stops_at_the_target():
    chains, by_id, pairs = _two_chains((150, 157))
    plan = plan_mix(chains, by_id, pairs, 30.0)
    # c enters at bar 1 of its entry window, so 30.0 s later is bar 61
    assert plan.stopped == {"t2": 61} and plan.tracks[1].exit_bar == 61
    assert by_id["t2"].exit_bar == 150  # the original record is unchanged


def test_chain_end_with_no_exit_stops_at_the_target():
    chains, by_id, pairs = _two_chains(None)
    plan = plan_mix(chains, by_id, pairs, 30.0)
    assert plan.stopped == {"t2": 61}
    mix = render_plan(plan, 200.0, -1.0, BRIDGE_CFG, _render(_audio(*by_id.values())))
    bridge = mix.junctions[1]
    c = next(p for p in mix.placements if p.id == "t2")
    # the bridge starts 30.0 s after c's entry downbeat, in mix time
    assert bridge.mix_start_s == pytest.approx(c.mix_start_s + 30.0)
