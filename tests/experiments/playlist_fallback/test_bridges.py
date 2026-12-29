import numpy as np
import pytest

from experiments.playlist_fallback.bridges import BRIDGES, echo_out
from experiments.playlist_fallback.config import BridgeConfig

CFG = BridgeConfig(type="echo_out", fade_bars=4, tail_bars=2, feedback=0.5)


def _impulse(n, at=0):
    span = np.zeros((n, 2), dtype=np.float32)
    span[at] = 1.0
    return span


def test_lengths():
    faded, tail = echo_out(np.ones((1000, 2), dtype=np.float32), 100, 400, CFG)
    assert faded.shape == (1000, 2) and tail.shape == (400, 2)


def test_echoes_are_a_beat_apart_and_decay():
    faded, _ = echo_out(_impulse(1000), 100, 0, CFG)
    assert faded[0, 0] == pytest.approx(1.0)
    assert faded[100, 0] == pytest.approx(0.5)
    assert faded[200, 0] == pytest.approx(0.25)
    assert faded[50, 0] == 0.0


def test_the_fade_reaches_silence_without_echoes():
    span = np.ones((1000, 2), dtype=np.float32)
    faded, _ = echo_out(span, 5000, 0, CFG)  # the first echo lands past the end
    assert faded[0, 0] == pytest.approx(1.0)
    assert faded[-1, 0] == pytest.approx(0.0)
    assert np.all(np.diff(faded[:, 0]) <= 0)


def test_echoes_carry_into_the_tail():
    _, tail = echo_out(_impulse(1000, at=950), 100, 400, CFG)
    assert np.max(np.abs(tail)) > 0


def test_tail_ends_in_silence():
    _, tail = echo_out(np.ones((1000, 2), dtype=np.float32), 100, 400, CFG)
    assert tail[-1, 0] == pytest.approx(0.0, abs=1e-6)


def test_no_tail():
    faded, tail = echo_out(np.ones((1000, 2), dtype=np.float32), 100, 0, CFG)
    assert len(faded) == 1000 and len(tail) == 0


def test_echo_out_is_registered():
    assert BRIDGES["echo_out"] is echo_out
