import shutil

import numpy as np
import pytest

from experiments.playlist_islands.chain_mix import (
    render_chain,
    rubberband_stretch,
    turn_down_gains_db,
)
from experiments.vocal_free_windows.mix import SAMPLE_RATE, to_sample
from tests.experiments.playlist_islands.fixtures import make_track, window

SR = SAMPLE_RATE


def _track(index, bpm, n_bars, entry, exit, first_downbeat, duration, lufs=-10.0):
    bar_s = 240.0 / bpm
    t = make_track(index, bpm=bpm, n_bars=n_bars, lufs=lufs, entry=None, exit=None)
    t.downbeats = [first_downbeat + i * bar_s for i in range(n_bars + 1)]
    t.entry_window = window(*entry, bar_s) if entry else None
    t.exit_window = window(*exit, bar_s) if exit else None
    t.duration = duration
    return t


def _tones(duration, hz):
    t = np.arange(round(duration * SR)) / SR
    mono = (0.3 * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    return np.stack([mono, mono], axis=1)


def _identity(samples, sr, ratio):
    return samples


def _audio(*tracks):
    return {t.path: _tones(t.duration, 300 + 100 * t.index) for t in tracks}


def test_three_track_mix_length():
    # spec "Three-track mix length", scaled down 10x: 0.5 s bars (480 BPM), 4-bar swaps
    a = _track(0, 480, 24, None, (21, 24), 0.0, 12.0)  # exit at 10.0 s
    b = _track(1, 480, 24, (5, 8), (19, 22), 0.0, 12.0)  # enters 2.0 s, exits 9.0 s
    c = _track(2, 480, 40, (3, 6), None, 0.0, 20.0)  # enters 1.0 s
    mix = render_chain([a, b, c], [4, 4], 200, -1.0, _audio(a, b, c).__getitem__, _identity)
    expected = to_sample(10.0) + (to_sample(9.0) - to_sample(2.0)) + (
        to_sample(20.0) - to_sample(1.0)
    )
    assert mix.audio.samples.shape[0] == expected
    assert [j.swap_bars for j in mix.junctions] == [4, 4]
    assert all(j.drift_ms == pytest.approx(0, abs=1) for j in mix.junctions)


def test_gains_turn_down_only():
    assert turn_down_gains_db([-8.1, -10.0, -12.5]) == pytest.approx([-4.4, -2.5, 0.0])


def test_peak_is_minus_one_dbfs():
    a = _track(0, 480, 24, None, (9, 16), 0.0, 12.0, lufs=-8.1)
    b = _track(1, 480, 24, (1, 8), None, 0.0, 12.0, lufs=-12.5)
    mix = render_chain([a, b], [4], 200, -1.0, _audio(a, b).__getitem__, _identity)
    assert 20 * np.log10(np.max(np.abs(mix.audio.samples))) == pytest.approx(-1.0, abs=0.01)
    assert mix.gains_db == pytest.approx([-4.4, 0.0])


def test_incoming_swap_finishes_first():
    a = _track(0, 480, 24, None, (9, 16), 0.0, 12.0)
    b = _track(1, 480, 24, (1, 8), (3, 6), 0.0, 12.0)  # exit inside its own incoming swap
    c = _track(2, 480, 24, (1, 8), None, 0.0, 12.0)
    with pytest.raises(ValueError, match="incoming bass swap"):
        render_chain([a, b, c], [8, 4], 200, -1.0, _audio(a, b, c).__getitem__, _identity)


def test_stretch_scales_segment_lengths():
    # two tracks at 240 and 480 BPM meet at 320 BPM; a fake stretch resamples by `ratio`
    def fake(samples, sr, ratio):
        idx = np.arange(0, len(samples), ratio).astype(int)
        return samples[idx]

    a = _track(0, 240, 12, None, (9, 12), 0.0, 12.0)  # exit at 8.0 s own time
    b = _track(1, 480, 24, (1, 8), None, 0.0, 12.0)
    mix = render_chain([a, b], [4], 200, -1.0, _audio(a, b).__getitem__, fake)
    assert mix.tempo == pytest.approx(320.0)
    # A's 8.0 s plays as 8.0 * 240/320 = 6.0 s; B's 12.0 s as 12.0 * 480/320 = 18.0 s
    assert mix.audio.samples.shape[0] == pytest.approx(to_sample(6.0) + to_sample(18.0), abs=4)


@pytest.mark.skipif(shutil.which("rubberband") is None, reason="rubberband not installed")
def test_rubberband_stretch_length():
    out = rubberband_stretch(_tones(2.0, 440), SR, 1.03)
    assert out.shape[1] == 2
    assert out.shape[0] / SR == pytest.approx(2.0 / 1.03, abs=0.01)
