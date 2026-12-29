"""Bridges: how one chain's last track hands over to the next chain's first, at any tempo gap.

Each bridge takes A's samples from the bridge start and returns them faded, plus a tail to add
onto B's opening. Pure, so a new type goes in `BRIDGES` and the config's list, and nothing else.
"""

from collections.abc import Callable

import numpy as np

from experiments.playlist_fallback.config import BridgeConfig


def echo_out(
    span: np.ndarray, beat_samples: int, tail_samples: int, bridge: BridgeConfig
) -> tuple[np.ndarray, np.ndarray]:
    """`span` fades to silence, with echoes one beat apart that ring on for `tail_samples`,
    reaching silence at the tail's end."""
    n = len(span)
    dry = span * np.linspace(1.0, 0.0, n, dtype=np.float32)[:, None]
    out = np.zeros((n + tail_samples, span.shape[1]), dtype=np.float32)
    out[:n] = dry

    level, delay = bridge.feedback, beat_samples
    while delay < len(out) and level > 1e-3:
        length = min(n, len(out) - delay)
        out[delay : delay + length] += dry[:length] * level
        level, delay = level * bridge.feedback, delay + beat_samples

    if tail_samples:
        out[n:] *= np.linspace(1.0, 0.0, tail_samples, dtype=np.float32)[:, None]
    return out[:n], out[n:]


BRIDGES: dict[str, Callable[..., tuple[np.ndarray, np.ndarray]]] = {"echo_out": echo_out}
