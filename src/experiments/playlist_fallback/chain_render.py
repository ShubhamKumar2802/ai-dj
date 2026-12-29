"""Renders tracks as one continuous beat-synced mix, each junction a bass swap, cut or bridge.

Follows playlist_islands.chain_mix, whose blend, stretch and gains it reuses. Every track is
stretched to its own tempo (one per chain), every track is turned down to the quietest track's
LUFS in the whole mix, and the mix is scaled to `peak_dbfs`. A cut ends the outgoing track at
its exit downbeat and starts the incoming one on the next sample. A bridge joins two tempos.
Records where everything landed in mix time. At most two stretched tracks are held in memory.
"""

from dataclasses import dataclass

import numpy as np

from experiments.playlist_fallback.bridges import BRIDGES
from experiments.playlist_fallback.config import BridgeConfig
from experiments.playlist_fallback.schema import BASS_SWAP, BRIDGE, CUT, FallbackPair
from experiments.playlist_islands.chain_mix import (
    Load,
    Stretch,
    bass_swap_blend,
    rubberband_stretch,
    turn_down_gains_db,
)
from experiments.playlist_islands.schema import TrackAnalysis
from experiments.playlist_islands.tempo import chain_tempo, rate, remaining_drift_ms, time_scale
from experiments.vocal_free_windows.mix import SAMPLE_RATE, segment, to_sample
from render.transition_renderer import StereoPCM

ENVELOPE_POINTS_PER_S = 10


@dataclass
class JunctionPlan:
    transition: str
    swap_bars: int  # 0 on a cut or bridge
    entry_bar: int  # where the incoming track starts


@dataclass
class Junction:
    a: str
    b: str
    transition: str
    swap_bars: int
    drift_ms: float | None  # remaining after beat-sync; None without a beat-synced overlap
    mix_start_s: float = 0.0
    mix_end_s: float = 0.0


@dataclass
class TrackPlacement:
    id: str
    name: str
    mix_start_s: float
    mix_end_s: float
    own_start_s: float  # the track's own time that plays at mix_start_s
    time_scale: float  # own seconds to mix seconds
    tempo: float
    envelope: np.ndarray  # peak per 1 / ENVELOPE_POINTS_PER_S seconds from mix_start_s


@dataclass
class RenderedMix:
    audio: StereoPCM
    gains_db: list[float]  # per track, before the final peak scaling
    peak_scale_db: float  # the final scaling applied to reach peak_dbfs
    junctions: list[Junction]
    placements: list[TrackPlacement]


def to_mix_time(placement: TrackPlacement, own_seconds: float) -> float:
    """Where a time in the track's own timeline lands on the mix timeline."""
    return placement.mix_start_s + (own_seconds - placement.own_start_s) * placement.time_scale


def plan_junction(pair: FallbackPair, b: TrackAnalysis) -> JunctionPlan:
    entry_bar = pair.cut_entry_bar if pair.transition == CUT else b.entry_bar
    return JunctionPlan(pair.transition, pair.swap_bars, entry_bar)


def plan_bridge(b: TrackAnalysis) -> JunctionPlan:
    return JunctionPlan(BRIDGE, 0, b.entry_bar or 1)


def bridge_start_bar(a: TrackAnalysis, fade_bars: int) -> int:
    """A's exit window if it has one, else `fade_bars` before its last downbeat."""
    return a.exit_bar or max(1, len(a.downbeats) - fade_bars)


def _default_load(path: str) -> np.ndarray:
    from ingestion.feature_extractor.loader import load_canonical

    return load_canonical(path, SAMPLE_RATE).samples


def _span(downbeats: list[float], first_bar: int, n_bars: int, bpm: float) -> float:
    """Seconds from `first_bar`'s downbeat to `n_bars` bars later, in the track's own time;
    past the last downbeat, bars of 4 beats at `bpm`."""
    end = first_bar - 1 + n_bars
    if end < len(downbeats):
        return downbeats[end] - downbeats[first_bar - 1]
    return n_bars * 240.0 / bpm


def _envelope(samples: np.ndarray) -> np.ndarray:
    block = SAMPLE_RATE // ENVELOPE_POINTS_PER_S
    usable = len(samples) - len(samples) % block
    if usable == 0:
        return np.zeros(0, dtype=np.float32)
    return np.abs(samples[:usable]).max(axis=1).reshape(-1, block).max(axis=1)


def render_mix(
    tracks: list[TrackAnalysis],
    tempos: list[float],
    plans: list[JunctionPlan],
    crossover_hz: float,
    peak_dbfs: float,
    bridge: BridgeConfig | None = None,
    load: Load = _default_load,
    stretch: Stretch = rubberband_stretch,
) -> RenderedMix:
    """`tempos[i]` is `tracks[i]`'s tempo and `plans[i]` the junction after it."""
    gains_db = turn_down_gains_db([t.lufs for t in tracks])
    scales = [time_scale(t.bpm, tempo) for t, tempo in zip(tracks, tempos)]

    def loaded(i: int) -> np.ndarray:
        audio = load(tracks[i].path) * 10 ** (gains_db[i] / 20)
        return stretch(audio.astype(np.float32), SAMPLE_RATE, rate(tracks[i].bpm, tempos[i]))

    def at(i: int, seconds: float) -> int:
        """Sample index in tracks[i]'s stretched audio of a time in its own timeline."""
        return to_sample(seconds * scales[i])

    parts, junctions, placements = [], [], []
    played = 0  # samples of the mix so far
    placed_at, entered = 0, 0  # where the current track starts in the mix and in its own audio

    def place(i: int, audio: np.ndarray, end: int, mix_end: int) -> None:
        placements.append(
            TrackPlacement(
                tracks[i].id,
                tracks[i].name,
                placed_at / SAMPLE_RATE,
                mix_end / SAMPLE_RATE,
                entered / SAMPLE_RATE / scales[i],
                scales[i],
                tempos[i],
                _envelope(audio[entered:end]),
            )
        )

    current, start = loaded(0), 0  # `start`: first not-yet-played sample of `current`
    for i, plan in enumerate(plans):
        a, b = tracks[i], tracks[i + 1]
        is_bridge = plan.transition == BRIDGE
        out_bar = bridge_start_bar(a, bridge.fade_bars) if is_bridge else a.exit_bar
        exit_i = at(i, a.downbeats[out_bar - 1])
        if exit_i < start:
            raise ValueError(f"{a.name}: exit comes before its incoming bass swap has finished")
        parts.append(current[start:exit_i])
        played += exit_i - start
        begins = played

        incoming = loaded(i + 1)
        entry = at(i + 1, b.downbeats[plan.entry_bar - 1])
        drift = None
        if plan.transition == BASS_SWAP:
            bars = plan.swap_bars
            span = at(i, _span(a.downbeats, a.exit_bar, bars, a.bpm))
            half = at(i, _span(a.downbeats, a.exit_bar, bars // 2, a.bpm))
            parts.append(
                bass_swap_blend(
                    segment(current, exit_i, span),
                    segment(incoming, entry, span),
                    half,
                    crossover_hz,
                )
            )
            drift = remaining_drift_ms(
                a.downbeats, a.exit_bar, scales[i], b.downbeats, plan.entry_bar, scales[i + 1], bars
            )
            played += span
            next_start, a_end, a_mix_end, b_placed = entry + span, exit_i + span, played, begins
        elif is_bridge:
            span = at(i, _span(a.downbeats, out_bar, bridge.fade_bars, a.bpm))
            beat = round(60.0 / tempos[i] * SAMPLE_RATE)
            faded, tail = BRIDGES[bridge.type](
                segment(current, exit_i, span), beat, 4 * beat * bridge.tail_bars, bridge
            )
            parts.append(faded)
            played += len(faded)
            a_end, a_mix_end, b_placed = exit_i + span, played, played
            head = incoming[entry : entry + len(tail)].copy()
            head += tail[: len(head)]
            parts.append(head)
            played += len(head)
            next_start = entry + len(head)
        else:  # cut
            next_start, a_end, a_mix_end, b_placed = entry, exit_i, played, played
        place(i, current, a_end, a_mix_end)
        junctions.append(
            Junction(
                a.id,
                b.id,
                plan.transition,
                plan.swap_bars,
                drift,
                begins / SAMPLE_RATE,
                played / SAMPLE_RATE,
            )
        )
        current, start, placed_at, entered = incoming, next_start, b_placed, entry
    parts.append(current[start:])
    played += max(0, len(current) - start)
    place(len(tracks) - 1, current, len(current), played)

    samples = np.concatenate(parts, axis=0)
    peak = float(np.max(np.abs(samples))) or 1.0
    scale = 10 ** (peak_dbfs / 20) / peak
    for placement in placements:
        placement.envelope = placement.envelope * scale
    return RenderedMix(
        audio=StereoPCM(samples=(samples * scale).astype(np.float32), sample_rate=SAMPLE_RATE),
        gains_db=gains_db,
        peak_scale_db=float(20 * np.log10(scale)),
        junctions=junctions,
        placements=placements,
    )


def render_chain(
    chain: list[TrackAnalysis],
    plans: list[JunctionPlan],
    crossover_hz: float,
    peak_dbfs: float,
    load: Load = _default_load,
    stretch: Stretch = rubberband_stretch,
) -> RenderedMix:
    """One chain at its one tempo."""
    tempo = chain_tempo([t.bpm for t in chain])
    return render_mix(
        chain, [tempo] * len(chain), plans, crossover_hz, peak_dbfs, load=load, stretch=stretch
    )
