import pytest

from experiments.playlist_coverage.half_time import half_time, is_half_time


def _grid(n_bars, bar_s):
    downbeats = [i * bar_s for i in range(n_bars)]
    times = [(d, d + bar_s) for d in downbeats]
    return downbeats, times


def test_track_above_the_limit():
    assert is_half_time(172.3, 160)
    downbeats, times = _grid(8, 240 / 172.3)
    view = half_time(172.3, downbeats, [-10.0] * 8, times)
    assert view.bpm == pytest.approx(86.15)
    assert view.downbeats == downbeats[0::2]
    assert view.bar_times == [(times[i][0], times[i + 1][1]) for i in range(0, 8, 2)]
    assert view.energy == pytest.approx([-10.0] * 4)


def test_at_or_below_the_limit_and_unset():
    assert not is_half_time(160.0, 160)
    assert not is_half_time(120.0, 160)
    assert not is_half_time(172.3, None)


def test_energy_is_a_power_mean():
    downbeats, times = _grid(2, 1.0)
    view = half_time(170.0, downbeats, [-10.0, -20.0], times)
    assert view.energy[0] == pytest.approx(10 * __import__("math").log10((0.1 + 0.01) / 2))


def test_odd_bar_count_keeps_the_last_bar():
    downbeats, times = _grid(5, 1.0)
    view = half_time(170.0, downbeats, [-10.0] * 5, times)
    assert len(view.downbeats) == len(view.bar_times) == len(view.energy) == 3
    assert view.bar_times[-1] == times[-1]
