"""Plans and renders the joined mix: playlist_fallback's renderer, plus the play target at chain
ends and a final echo-out.

A chain's last track (other than the mix's last) stops at the target by handing
`playlist_fallback.render_mix` a copy whose exit window starts at the target downbeat, which is
where its bridge then starts. The mix's last track echoes out after rendering, and the mix is
peak-scaled again. With no target, the render is exactly playlist_fallback's.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from experiments.playlist_coverage.play_target import stop_bar
from experiments.playlist_coverage.schema import OUTRO, CoverageTrack
from experiments.playlist_coverage.search import Chain
from experiments.playlist_fallback.bridges import BRIDGES
from experiments.playlist_fallback.chain_render import (
    ENVELOPE_POINTS_PER_S,
    Junction,
    JunctionPlan,
    RenderedMix,
    _span,
    plan_bridge,
    plan_junction,
    render_mix,
    to_mix_time,
)
from experiments.playlist_fallback.config import BridgeConfig
from experiments.playlist_fallback.schema import BRIDGE
from experiments.vocal_free_windows.mix import SAMPLE_RATE, segment, to_sample
from experiments.vocal_free_windows.windows import Window
from render.transition_renderer import StereoPCM


@dataclass
class MixPlan:
    tracks: list[CoverageTrack]  # chain ends already stopped at the target
    tempos: list[float]
    plans: list[JunctionPlan]
    outro_bar: int | None  # where the mix's last track echoes out; None: plays to its end
    stopped: dict[str, int]  # chain-end track id -> the bar its bridge starts at


@dataclass
class CoverageMix(RenderedMix):
    outro: Junction | None = None


def _stopped(track: CoverageTrack, bar: int) -> CoverageTrack:
    start = track.downbeats[bar - 1]
    return replace(track, exit_window=Window(bar, bar, start, start))


def plan_mix(
    chains: list[Chain],
    by_id: dict[str, CoverageTrack],
    pairs: dict,
    target_s: float | None,
) -> MixPlan:
    """The chains in the given order, a bridge before each but the first, and each chain's last
    track stopped at the target."""
    tracks, tempos, plans = [], [], []
    for chain in chains:
        members = [by_id[t] for t in chain.tracks]
        if tracks:
            plans.append(plan_bridge(members[0]))
        plans += [plan_junction(pairs[(a.id, b.id)], b) for a, b in zip(members, members[1:])]
        tracks += members
        tempos += [chain.tempo] * len(members)

    outro, stopped = None, {}
    if target_s is not None:
        ends = {len([t for c in chains[: n + 1] for t in c.tracks]) - 1 for n in range(len(chains))}
        for i in sorted(ends):
            t = tracks[i]
            incoming = plans[i - 1] if i else None
            entry = incoming.entry_bar if incoming else 1
            min_bar = entry + (incoming.swap_bars if incoming else 0)
            bar = stop_bar(t.downbeats, entry, target_s, t.exit_bar, min_bar)
            if i == len(tracks) - 1:
                outro = bar
            elif bar is not None and bar != t.exit_bar:
                tracks[i] = _stopped(t, bar)
                stopped[t.id] = bar
    return MixPlan(tracks, tempos, plans, outro, stopped)


def echo_out_ending(
    mix: RenderedMix,
    last: CoverageTrack,
    outro_bar: int,
    bridge: BridgeConfig,
    peak_dbfs: float,
) -> CoverageMix:
    """The mix with its last track echoing out from `outro_bar` and nothing after the tail,
    scaled again to `peak_dbfs`."""
    p = mix.placements[-1]
    samples = mix.audio.samples
    cut = to_sample(to_mix_time(p, last.downbeats[outro_bar - 1]))
    span = to_sample(_span(last.downbeats, outro_bar, bridge.fade_bars, last.bpm) * p.time_scale)
    beat = round(60.0 / p.tempo * SAMPLE_RATE)
    faded, tail = BRIDGES[bridge.type](
        segment(samples, cut, span), beat, 4 * beat * bridge.tail_bars, bridge
    )
    out = np.concatenate([samples[:cut], faded, tail], axis=0)
    scale = 10 ** (peak_dbfs / 20) / (float(np.max(np.abs(out))) or 1.0)

    placements = [replace(q, envelope=q.envelope * scale) for q in mix.placements]
    end_s = len(out) / SAMPLE_RATE
    keep = int((end_s - p.mix_start_s) * ENVELOPE_POINTS_PER_S) + 1
    placements[-1] = replace(
        placements[-1], mix_end_s=end_s, envelope=placements[-1].envelope[:keep]
    )
    outro = Junction(last.id, "", OUTRO, bridge.fade_bars, None, cut / SAMPLE_RATE, end_s)
    return CoverageMix(
        audio=StereoPCM(samples=(out * scale).astype(np.float32), sample_rate=SAMPLE_RATE),
        gains_db=mix.gains_db,
        peak_scale_db=mix.peak_scale_db + float(20 * np.log10(scale)),
        junctions=mix.junctions,
        placements=placements,
        outro=outro,
    )


def render_plan(
    plan: MixPlan,
    crossover_hz: float,
    peak_dbfs: float,
    bridge: BridgeConfig,
    render: Callable = render_mix,
) -> CoverageMix:
    mix = render(plan.tracks, plan.tempos, plan.plans, crossover_hz, peak_dbfs, bridge)
    if plan.outro_bar is None:
        return CoverageMix(
            mix.audio, mix.gains_db, mix.peak_scale_db, mix.junctions, mix.placements
        )
    return echo_out_ending(mix, plan.tracks[-1], plan.outro_bar, bridge, peak_dbfs)


def bridges_in(mix: RenderedMix) -> int:
    return sum(j.transition == BRIDGE for j in mix.junctions)
