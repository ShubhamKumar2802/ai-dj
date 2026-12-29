import numpy as np
import pytest

from experiments.playlist_fallback.chain_render import (
    JunctionPlan,
    TrackPlacement,
    bridge_start_bar,
    plan_bridge,
    plan_junction,
    render_chain,
    render_mix,
    to_mix_time,
)
from experiments.playlist_fallback.config import BridgeConfig
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT, FallbackPair
from experiments.playlist_islands.chain_mix import render_chain as strict_render_chain
from experiments.vocal_free_windows.mix import SAMPLE_RATE, to_sample
from tests.experiments.playlist_islands.fixtures import make_track, window

SR = SAMPLE_RATE


def _track(index, n_bars, entry, exit, duration, bpm=480, lufs=-10.0):
    bar_s = 240.0 / bpm
    t = make_track(index, bpm=bpm, n_bars=n_bars, lufs=lufs, entry=None, exit=None)
    t.entry_window = window(*entry, bar_s) if entry else None
    t.exit_window = window(*exit, bar_s) if exit else None
    t.duration = duration
    return t


def _ramp(duration, start):
    """A distinct, known value per sample, so a test can see exactly which sample played."""
    mono = (start + np.arange(round(duration * SR)) * 1e-6).astype(np.float32)
    return np.stack([mono, mono], axis=1)


def _tones(duration, hz):
    t = np.arange(round(duration * SR)) / SR
    mono = (0.3 * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    return np.stack([mono, mono], axis=1)


def _identity(samples, sr, ratio):
    return samples


def _render(chain, plans, audio, peak=-1.0):
    return render_chain(chain, plans, 200.0, peak, load=lambda p: audio[p], stretch=_identity)


def test_cut_mix_length():
    # spec "Cut mix length", scaled down 10x: A exits at 10.0 s, B enters at 0.0 s, 20.0 s long
    a = _track(0, 24, None, (21, 24), 12.0)
    b = _track(1, 40, None, None, 20.0)
    audio = {a.path: _tones(12.0, 300), b.path: _tones(20.0, 500)}
    mix = _render([a, b], [JunctionPlan(CUT, 0, 1)], audio)
    assert mix.audio.samples.shape[0] == to_sample(10.0) + to_sample(20.0)
    assert mix.junctions[0].transition == CUT and mix.junctions[0].drift_ms is None


def test_cut_joins_on_one_sample():
    a = _track(0, 24, None, (21, 24), 12.0)
    b = _track(1, 40, None, None, 20.0)
    a_audio, b_audio = _ramp(12.0, 0.1), _ramp(20.0, 0.5)
    mix = render_chain(
        [a, b],
        [JunctionPlan(CUT, 0, 1)],
        200.0,
        0.0,
        load=lambda p: {a.path: a_audio, b.path: b_audio}[p],
        stretch=_identity,
    )
    scale = 1.0 / max(a_audio.max(), b_audio.max())
    join = to_sample(10.0)
    samples = mix.audio.samples
    assert samples[join - 1, 0] == pytest.approx(a_audio[join - 1, 0] * scale, abs=1e-5)
    assert samples[join, 0] == pytest.approx(b_audio[0, 0] * scale, abs=1e-5)


def test_cut_at_a_later_entry_bar():
    a = _track(0, 24, None, (21, 24), 12.0)
    b = _track(1, 40, (5, 10), None, 20.0)
    audio = {a.path: _tones(12.0, 300), b.path: _tones(20.0, 500)}
    mix = _render([a, b], [JunctionPlan(CUT, 0, 5)], audio)
    assert mix.audio.samples.shape[0] == to_sample(10.0) + to_sample(18.0)


def test_chain_mixing_cuts_and_swaps():
    a = _track(0, 24, None, (21, 24), 12.0)  # exit at 10.0 s
    b = _track(1, 24, (5, 8), (19, 22), 12.0)  # enters 2.0 s by swap, exits 9.0 s
    c = _track(2, 40, None, None, 20.0)  # cuts in at 0.0 s
    audio = {t.path: _tones(t.duration, 300 + 100 * t.index) for t in (a, b, c)}
    plans = [JunctionPlan(BASS_SWAP, 4, 5), JunctionPlan(CUT, 0, 1)]
    mix = _render([a, b, c], plans, audio)
    assert mix.audio.samples.shape[0] == to_sample(10.0) + to_sample(7.0) + to_sample(20.0)
    assert [j.transition for j in mix.junctions] == [BASS_SWAP, CUT]
    assert mix.junctions[0].drift_ms == pytest.approx(0, abs=1)
    assert np.max(np.abs(mix.audio.samples)) == pytest.approx(10 ** (-1 / 20), abs=1e-3)


def test_a_cut_in_track_can_leave_by_swap():
    a = _track(0, 24, None, (21, 24), 12.0)
    b = _track(1, 24, None, (19, 22), 12.0)  # cuts in at 0.0 s, exits 9.0 s
    c = _track(2, 40, (3, 6), None, 20.0)  # enters 1.0 s
    audio = {t.path: _tones(t.duration, 300 + 100 * t.index) for t in (a, b, c)}
    plans = [JunctionPlan(CUT, 0, 1), JunctionPlan(BASS_SWAP, 4, 3)]
    mix = _render([a, b, c], plans, audio)
    assert mix.audio.samples.shape[0] == to_sample(10.0) + to_sample(9.0) + to_sample(19.0)


def test_all_swap_chain_matches_playlist_islands():
    a = _track(0, 24, None, (21, 24), 12.0, lufs=-9.0)
    b = _track(1, 24, (5, 8), (19, 22), 12.0, lufs=-12.0)
    c = _track(2, 40, (3, 6), None, 20.0)
    audio = {t.path: _tones(t.duration, 300 + 100 * t.index) for t in (a, b, c)}
    plans = [JunctionPlan(BASS_SWAP, 4, 5), JunctionPlan(BASS_SWAP, 4, 3)]
    ours = _render([a, b, c], plans, audio)
    theirs = strict_render_chain(
        [a, b, c], [4, 4], 200.0, -1.0, load=lambda p: audio[p], stretch=_identity
    )
    assert np.array_equal(ours.audio.samples, theirs.audio.samples)
    assert ours.gains_db == theirs.gains_db


def test_plan_junction():
    b = make_track(1, entry=(5, 12))
    swap = FallbackPair("a", "b", 0.0, swap_bars=8, transition=BASS_SWAP)
    assert plan_junction(swap, b) == JunctionPlan(BASS_SWAP, 8, 5)
    cut = FallbackPair("a", "b", 0.0, swap_bars=0, transition=CUT, cut_entry_bar=1)
    assert plan_junction(cut, b) == JunctionPlan(CUT, 0, 1)


BRIDGE_CFG = BridgeConfig(type="echo_out", fade_bars=4, tail_bars=2, feedback=0.5)


def _mix(tracks, tempos, plans, audio, peak=-1.0):
    return render_mix(
        tracks, tempos, plans, 200.0, peak, BRIDGE_CFG, load=lambda p: audio[p], stretch=_identity
    )


def _bridged(b_duration=20.0):
    a = _track(0, 24, None, None, 12.0)  # last downbeat is bar 25, at 12.0 s
    b = _track(1, 40, None, None, b_duration, bpm=240)
    audio = {a.path: _tones(12.0, 300), b.path: _tones(b_duration, 500)}
    return a, b, audio


def test_stretched_track_on_the_mix_timeline():
    p = TrackPlacement("t", "t", 60.0, 300.0, 0.0, 132.0 / 130.0, 130.0, np.zeros(0))
    assert to_mix_time(p, 100.0) == pytest.approx(161.54, abs=0.01)


def test_loudness_is_across_the_whole_mix():
    a = _track(0, 24, None, (21, 24), 12.0, lufs=-8.0)
    b = _track(1, 24, None, None, 12.0, lufs=-10.0)
    c = _track(2, 40, None, None, 20.0, bpm=240, lufs=-12.0)
    audio = {t.path: _tones(t.duration, 300 + 100 * t.index) for t in (a, b, c)}
    plans = [JunctionPlan(CUT, 0, 1), JunctionPlan(BRIDGE, 0, 1)]
    mix = _mix([a, b, c], [480.0, 480.0, 240.0], plans, audio)
    assert mix.gains_db == [-4.0, -2.0, 0.0]
    assert np.max(np.abs(mix.audio.samples)) == pytest.approx(10 ** (-1 / 20), abs=1e-3)


def test_recorded_swap_and_cut_times():
    a = _track(0, 24, None, (21, 24), 12.0)  # exit at 10.0 s
    b = _track(1, 24, (5, 8), (19, 22), 12.0)  # enters 2.0 s by swap, exits 9.0 s
    c = _track(2, 40, None, None, 20.0)  # cuts in at 0.0 s
    audio = {t.path: _tones(t.duration, 300 + 100 * t.index) for t in (a, b, c)}
    mix = _mix(
        [a, b, c], [480.0] * 3, [JunctionPlan(BASS_SWAP, 4, 5), JunctionPlan(CUT, 0, 1)], audio
    )
    swap, cut = mix.junctions
    assert (swap.mix_start_s, swap.mix_end_s) == pytest.approx((10.0, 12.0))
    assert (cut.mix_start_s, cut.mix_end_s) == pytest.approx((17.0, 17.0))
    placed = [(p.mix_start_s, p.mix_end_s, p.own_start_s) for p in mix.placements]
    assert placed == [
        pytest.approx((0.0, 12.0, 0.0)),
        pytest.approx((10.0, 17.0, 2.0)),
        pytest.approx((17.0, 37.0, 0.0)),
    ]
    assert to_mix_time(mix.placements[1], 2.0) == pytest.approx(10.0)
    assert to_mix_time(mix.placements[1], 9.0) == pytest.approx(17.0)


def test_envelope_covers_where_the_track_plays():
    a = _track(0, 24, None, (21, 24), 12.0)
    b = _track(1, 40, None, None, 20.0)
    audio = {a.path: _tones(12.0, 300), b.path: _tones(20.0, 500)}
    first, second = _mix([a, b], [480.0] * 2, [JunctionPlan(CUT, 0, 1)], audio).placements
    assert len(first.envelope) == 100  # 10 s at 10 points per second
    assert len(second.envelope) == 200
    assert 0 < float(first.envelope.max()) <= 1


def test_closer_with_no_exit_starts_the_bridge_before_its_last_downbeat():
    assert bridge_start_bar(make_track(0, exit=None), 4) == 97  # 100 bars: last downbeat bar 101


def test_short_closer_starts_the_bridge_at_bar_one():
    assert bridge_start_bar(make_track(0, n_bars=2, exit=None), 4) == 1


def test_closer_with_an_exit_starts_the_bridge_there():
    assert bridge_start_bar(make_track(0, exit=(57, 63)), 4) == 57


def test_opener_with_a_window_enters_there():
    assert plan_bridge(make_track(1, entry=(9, 15))) == JunctionPlan(BRIDGE, 0, 9)


def test_opener_without_a_window_enters_at_bar_one():
    assert plan_bridge(make_track(1, entry=None)) == JunctionPlan(BRIDGE, 0, 1)


def test_bridge_across_a_tempo_gap():
    a, b, audio = _bridged()
    mix = _mix([a, b], [480.0, 240.0], [JunctionPlan(BRIDGE, 0, 1)], audio)
    # A runs to 10.0 s, fades to 12.0 s; B starts there and plays its 20.0 s
    assert mix.audio.samples.shape[0] == to_sample(12.0) + to_sample(20.0)
    j = mix.junctions[0]
    assert j.transition == BRIDGE and j.drift_ms is None
    assert (j.mix_start_s, j.mix_end_s) == pytest.approx((10.0, 13.0))  # the tail is 2 of A's bars
    assert [p.tempo for p in mix.placements] == [480.0, 240.0]
    first, second = mix.placements
    assert first.mix_end_s == pytest.approx(12.0) and second.mix_start_s == pytest.approx(12.0)


def test_tail_rings_over_the_opening_of_b():
    a, b, audio = _bridged()
    mix = _mix([a, b], [480.0, 240.0], [JunctionPlan(BRIDGE, 0, 1)], audio)
    unscaled = mix.audio.samples / 10 ** (mix.peak_scale_db / 20)
    from_b = unscaled[to_sample(12.0) :] - audio[b.path]
    tail_ends = to_sample(1.0)  # 2 of A's bars
    assert np.max(np.abs(from_b[:tail_ends])) > 1e-3
    assert np.max(np.abs(from_b[tail_ends:])) < 1e-4


def test_tail_longer_than_b():
    a, b, audio = _bridged(b_duration=0.5)  # the tail is 1.0 s
    mix = _mix([a, b], [480.0, 240.0], [JunctionPlan(BRIDGE, 0, 1)], audio)
    assert mix.audio.samples.shape[0] == to_sample(12.0) + to_sample(0.5)


def test_bridge_from_an_exit_window():
    a = _track(0, 24, None, (11, 14), 12.0)  # exit at 5.0 s
    b = _track(1, 40, (3, 8), None, 20.0)  # enters at 1.0 s
    audio = {a.path: _tones(12.0, 300), b.path: _tones(20.0, 500)}
    mix = _mix([a, b], [480.0, 480.0], [JunctionPlan(BRIDGE, 0, 3)], audio)
    assert mix.junctions[0].mix_start_s == pytest.approx(5.0)
    assert mix.audio.samples.shape[0] == to_sample(7.0) + to_sample(19.0)
