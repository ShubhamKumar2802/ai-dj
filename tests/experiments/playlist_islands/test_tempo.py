import pytest

from experiments.playlist_islands.tempo import chain_tempo, rate, remaining_drift_ms, time_scale


def test_chain_tempo_equalises_the_stretch():
    t = chain_tempo([130.0, 135.0, 140.0])
    assert t / 130.0 - 1 == pytest.approx(1 - t / 140.0)


def test_stretched_times():
    # 132 BPM in a 130 BPM chain: exit at 100.0 s comes at 101.54 s
    assert 100.0 * time_scale(132.0, 130.0) == pytest.approx(101.54, abs=0.01)
    assert rate(132.0, 130.0) < 1  # slowed down


def test_already_at_tempo():
    assert chain_tempo([128.0, 128.0]) == 128.0
    assert time_scale(128.0, 128.0) == 1.0


def test_steady_grids_have_no_drift():
    a = [i * 240 / 132 for i in range(80)]
    b = [0.3 + i * 240 / 130 for i in range(80)]
    t = chain_tempo([132.0, 130.0])
    drift = remaining_drift_ms(a, 41, time_scale(132, t), b, 5, time_scale(130, t), 16)
    assert drift == pytest.approx(0.0, abs=1.0)


def test_jittered_grid_drift():
    a = [i * 2.0 for i in range(40)]
    b = [i * 2.0 for i in range(40)]
    b[7] += 0.025  # one downbeat 25 ms late, 4 bars into a swap from bar 4
    assert remaining_drift_ms(a, 4, 1.0, b, 4, 1.0, 8) == pytest.approx(25.0)
