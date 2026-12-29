"""Best chain with a cut limit, over a whole island or each of its tempo ranges.

Pure: works only on the pair matrix and BPMs. Islands themselves are playlist_islands'.
"""

from experiments.playlist_fallback.schema import CUT, FallbackPair
from experiments.playlist_islands.islands import NO_VALID_PAIR, TOO_LARGE, Island
from experiments.playlist_islands.pairs import stretch

ISLAND = "island"
TEMPO_RANGES = "tempo_ranges"

Pairs = dict[tuple[str, str], FallbackPair]


def best_chain(
    ids: list[str],
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    max_cuts: int | None = None,
) -> tuple[list[str], float] | None:
    """The ordering of distinct tracks where every neighbouring pair is valid, the chain's
    slowest and fastest tracks fit within `max_stretch` and its cuts fit within `max_cuts`,
    using the most tracks, then the lowest summed score, then the earliest in `ids` order.

    Dynamic program over reachable (subset, last, cuts), one chain length at a time. Every
    extension of a state adds the same suffix and spends the same cuts, so keeping one best
    (score, path) per state is exact. With no limit, cuts aren't counted.
    """
    k = len(ids)
    edge = {
        (i, j): pairs[(ids[i], ids[j])]
        for i in range(k)
        for j in range(k)
        if i != j and pairs[(ids[i], ids[j])].valid
    }
    layer: dict[tuple[int, int, int], tuple[float, tuple[int, ...]]] = {
        (1 << i, i, 0): (0.0, (i,)) for i in range(k)
    }
    span = {1 << i: (bpms[ids[i]],) * 2 for i in range(k)}
    best: tuple[int, float, tuple[int, ...]] | None = None

    while layer:
        following: dict[tuple[int, int, int], tuple[float, tuple[int, ...]]] = {}
        for (mask, last, cuts), (score, path) in layer.items():
            lo, hi = span[mask]
            for nxt in range(k):
                pair = edge.get((last, nxt))
                if pair is None or mask & (1 << nxt):
                    continue
                new_cuts = cuts
                if max_cuts is not None and pair.transition == CUT:
                    new_cuts += 1
                    if new_cuts > max_cuts:
                        continue
                bpm = bpms[ids[nxt]]
                new_lo, new_hi = min(lo, bpm), max(hi, bpm)
                if stretch(new_lo, new_hi) > max_stretch:
                    continue
                new_mask = mask | (1 << nxt)
                span[new_mask] = (new_lo, new_hi)
                key = (new_mask, nxt, new_cuts)
                candidate = (round(score + pair.score, 9), path + (nxt,))
                if key not in following or candidate < following[key]:
                    following[key] = candidate
        for score, path in following.values():
            option = (-len(path), score, path)
            if best is None or option < best:
                best = option
        layer = following

    if best is None:
        return None
    _, score, path = best
    return [ids[i] for i in path], score


def tempo_ranges(ids: list[str], bpms: dict[str, float], max_stretch: float) -> list[list[str]]:
    """Every maximal group whose slowest and fastest tracks fit within `max_stretch`, slowest
    group first, each in `ids` order. Any chain lies inside one of them."""
    ordered = sorted(ids, key=lambda t: bpms[t])
    groups: list[set[str]] = []
    for i, lo in enumerate(ordered):
        group = {t for t in ordered[i:] if stretch(bpms[lo], bpms[t]) <= max_stretch}
        if not any(group <= other for other in groups):
            groups.append(group)
    return [[t for t in ids if t in group] for group in groups]


def _searchable(group: list[str], pairs: Pairs) -> list[str]:
    """The tracks of `group` with a valid pair inside it."""
    linked = {t for a in group for b in group if a != b and pairs[(a, b)].valid for t in (a, b)}
    return [t for t in group if t in linked]


def _best_in_ranges(
    island: Island,
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    max_tracks: int,
    max_cuts: int | None,
) -> tuple[tuple[list[str], float] | None, list[str]]:
    """The best chain across the island's tempo ranges, and why any range was skipped."""
    position = {t: n for n, t in enumerate(island.tracks)}
    best, best_key, skipped = None, None, []
    for group in tempo_ranges(island.tracks, bpms, max_stretch):
        ids = _searchable(group, pairs)
        if len(ids) > max_tracks:
            lo, hi = min(bpms[t] for t in ids), max(bpms[t] for t in ids)
            skipped.append(
                f"tempo range {lo:.1f}–{hi:.1f} BPM {TOO_LARGE} ({len(ids)} tracks > {max_tracks})"
            )
            continue
        found = best_chain(ids, pairs, bpms, max_stretch, max_cuts) if len(ids) >= 2 else None
        if found is None:
            continue
        chain, score = found
        key = (-len(chain), score, [position[t] for t in chain])
        if best_key is None or key < best_key:
            best, best_key = found, key
    return best, skipped


def chain_islands(
    islands: list[Island],
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    max_tracks: int,
    scope: str = ISLAND,
    max_cuts: int | None = None,
) -> list[Island]:
    """Fills each multi-track island's chain. `reason` says why there is no chain, or which
    tempo ranges were skipped when there is one."""
    for island in islands:
        if island.singleton:
            continue
        if scope == TEMPO_RANGES:
            found, skipped = _best_in_ranges(island, pairs, bpms, max_stretch, max_tracks, max_cuts)
            island.reason = "; ".join(skipped) or None
        elif len(island.tracks) > max_tracks:
            island.reason = f"{TOO_LARGE} ({len(island.tracks)} tracks > {max_tracks})"
            continue
        else:
            found = best_chain(island.tracks, pairs, bpms, max_stretch, max_cuts)
        if found is None:
            island.reason = island.reason or NO_VALID_PAIR
            continue
        island.chain, island.chain_score = found
        island.left_out = [t for t in island.tracks if t not in island.chain]
    return islands
