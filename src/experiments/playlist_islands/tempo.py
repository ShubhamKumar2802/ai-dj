"""Beat-sync: one tempo per chain, per-track stretch rate and time scale, remaining drift.

Pure. Every track in a chain is stretched to the chain tempo with its pitch kept; its times
(downbeats, windows, duration) then scale by `bpm / chain tempo`.
"""


def chain_tempo(bpms: list[float]) -> float:
    """2·lo·hi/(lo + hi): the slowest track speeds up by the same ratio the fastest slows
    down, so no track moves more than it has to."""
    lo, hi = min(bpms), max(bpms)
    return 2 * lo * hi / (lo + hi)


def rate(bpm: float, tempo: float) -> float:
    """Rubber Band rate: above 1 plays faster."""
    return tempo / bpm


def time_scale(bpm: float, tempo: float) -> float:
    """Multiplier from a track's own times to its times at the chain tempo."""
    return bpm / tempo


def remaining_drift_ms(
    downbeats_a: list[float],
    exit_bar: int,
    scale_a: float,
    downbeats_b: list[float],
    entry_bar: int,
    scale_b: float,
    swap_bars: int,
) -> float:
    """Largest gap over the swap's downbeats between A's and B's stretched downbeat times,
    each measured from the swap's first downbeat."""
    x, e = exit_bar - 1, entry_bar - 1
    worst = 0.0
    for k in range(swap_bars + 1):
        if x + k >= len(downbeats_a) or e + k >= len(downbeats_b):
            break
        gap = scale_a * (downbeats_a[x + k] - downbeats_a[x]) - scale_b * (
            downbeats_b[e + k] - downbeats_b[e]
        )
        worst = max(worst, abs(gap))
    return worst * 1000.0
