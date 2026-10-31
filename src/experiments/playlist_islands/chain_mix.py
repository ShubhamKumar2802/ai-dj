"""Renders a chain t1 -> t2 -> ... -> tk as one beat-synced, continuous bass-swap mix.

Every track is time-stretched (pitch kept) to the chain tempo, so all of its times scale by
`bpm / chain tempo` and bars line up at every junction. The first track plays from its start;
each junction is vocal_free_windows' bass swap of that pair's swap length, starting at the
outgoing track's exit downbeat, with the incoming track entering at its entry downbeat; the
last track plays to its end. Every track is turned down to the quietest track's integrated
LUFS (never up), then the whole mix is scaled to `peak_dbfs`. At most two stretched tracks
are held in memory at once.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from experiments.playlist_islands.schema import TrackAnalysis
from experiments.playlist_islands.tempo import chain_tempo, rate, remaining_drift_ms, time_scale
from experiments.vocal_free_windows.bass_swap import gain_curves, split_low
from experiments.vocal_free_windows.mix import SAMPLE_RATE, segment, to_sample
from render.transition_renderer import StereoPCM

# (path) -> (n_samples, 2) float32 at SAMPLE_RATE
Load = Callable[[str], np.ndarray]
# (samples, sample_rate, rate) -> stretched samples; rate > 1 plays faster
Stretch = Callable[[np.ndarray, int, float], np.ndarray]


@dataclass
class Junction:
    a: str
    b: str
    swap_bars: int
    drift_ms: float  # remaining after beat-sync


@dataclass
class ChainMix:
    audio: StereoPCM
    tempo: float
    gains_db: list[float]  # per track, before the final peak scaling
    peak_scale_db: float  # the final scaling applied to reach peak_dbfs
    junctions: list[Junction]


def turn_down_gains_db(lufs: list[float]) -> list[float]:
    quietest = min(lufs)
    return [quietest - value for value in lufs]


def bass_swap_blend(
    a_span: np.ndarray, b_span: np.ndarray, swap: int, crossover_hz: float
) -> np.ndarray:
    """vocal_free_windows' four-band bass-swap blend over two equal-length spans."""
    a_low, a_rest = split_low(a_span, crossover_hz)
    b_low, b_rest = split_low(b_span, crossover_hz)
    g = {k: v[:, None] for k, v in gain_curves(len(a_span), swap).items()}
    blend = a_low * g["a_low"] + a_rest * g["a_rest"] + b_low * g["b_low"] + b_rest * g["b_rest"]
    return blend.astype(np.float32)


def _default_load(path: str) -> np.ndarray:
    from ingestion.feature_extractor.loader import load_canonical

    return load_canonical(path, SAMPLE_RATE).samples


def rubberband_stretch(samples: np.ndarray, sample_rate: int, ratio: float) -> np.ndarray:
    """Pitch-preserving time stretch via the `rubberband` command-line tool."""
    if abs(ratio - 1.0) < 1e-9:
        return samples
    import pyrubberband

    return np.asarray(pyrubberband.time_stretch(samples, sample_rate, ratio), dtype=np.float32)


def _span(downbeats: list[float], first_bar: int, n_bars: int, bpm: float) -> float:
    """Seconds from `first_bar`'s downbeat to `n_bars` bars later, in the track's own time;
    past the last downbeat, bars of 4 beats at `bpm`."""
    end = first_bar - 1 + n_bars
    if end < len(downbeats):
        return downbeats[end] - downbeats[first_bar - 1]
    return n_bars * 240.0 / bpm


def render_chain(
    chain: list[TrackAnalysis],
    swap_bars: list[int],
    crossover_hz: float,
    peak_dbfs: float,
    load: Load = _default_load,
    stretch: Stretch = rubberband_stretch,
) -> ChainMix:
    """`swap_bars[i]` is the junction length between `chain[i]` and `chain[i + 1]`."""
    tempo = chain_tempo([t.bpm for t in chain])
    gains_db = turn_down_gains_db([t.lufs for t in chain])
    scales = [time_scale(t.bpm, tempo) for t in chain]

    def loaded(i: int) -> np.ndarray:
        audio = load(chain[i].path) * 10 ** (gains_db[i] / 20)
        return stretch(audio.astype(np.float32), SAMPLE_RATE, rate(chain[i].bpm, tempo))

    def at(i: int, seconds: float) -> int:
        """Sample index in chain[i]'s stretched audio of a time in its own timeline."""
        return to_sample(seconds * scales[i])

    parts, junctions = [], []
    current, start = loaded(0), 0  # `start`: first not-yet-played sample of `current`
    for i in range(len(chain) - 1):
        a, b, bars = chain[i], chain[i + 1], swap_bars[i]
        exit_i = at(i, a.downbeats[a.exit_bar - 1])
        if exit_i < start:
            raise ValueError(f"{a.name}: exit comes before its incoming bass swap has finished")
        parts.append(current[start:exit_i])

        span = at(i, _span(a.downbeats, a.exit_bar, bars, a.bpm))
        half = at(i, _span(a.downbeats, a.exit_bar, bars // 2, a.bpm))
        incoming = loaded(i + 1)
        entry = at(i + 1, b.downbeats[b.entry_bar - 1])
        parts.append(
            bass_swap_blend(
                segment(current, exit_i, span), segment(incoming, entry, span), half, crossover_hz
            )
        )
        junctions.append(
            Junction(a.id, b.id, bars, remaining_drift_ms(
                a.downbeats, a.exit_bar, scales[i], b.downbeats, b.entry_bar, scales[i + 1], bars
            ))
        )
        current, start = incoming, entry + span
    parts.append(current[start:])

    samples = np.concatenate(parts, axis=0)
    peak = float(np.max(np.abs(samples))) or 1.0
    scale = 10 ** (peak_dbfs / 20) / peak
    return ChainMix(
        audio=StereoPCM(samples=(samples * scale).astype(np.float32), sample_rate=SAMPLE_RATE),
        tempo=tempo,
        gains_db=gains_db,
        peak_scale_db=float(20 * np.log10(scale)),
        junctions=junctions,
    )
