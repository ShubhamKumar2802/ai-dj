"""Islands (groups linked by the tempo filter) and the best chain through each.

Pure: works only on TrackAnalysis records and the PairResult matrix.
"""

from dataclasses import dataclass, field

from experiments.playlist_islands.pairs import stretch
from experiments.playlist_islands.schema import TEMPO, PairResult, TrackAnalysis

NO_VALID_PAIR = "no pair in this island passes every filter"
TOO_LARGE = "too large to search"


@dataclass
class Island:
    number: int  # 1 = largest; ties by first track's input position
    tracks: list[str]  # ids, in input order
    chain: list[str] | None = None
    chain_score: float | None = None
    reason: str | None = None  # why there is no chain
    left_out: list[str] = field(default_factory=list)

    @property
    def singleton(self) -> bool:
        return len(self.tracks) == 1


def find_islands(
    tracks: list[TrackAnalysis], pairs: dict[tuple[str, str], PairResult]
) -> list[Island]:
    """Connected components of the tempo links, numbered by size."""
    parent = {t.id: t.id for t in tracks}

    def root(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(tracks):
        for b in tracks[i + 1 :]:
            if TEMPO not in pairs[(a.id, b.id)].reasons:  # symmetric
                parent[root(a.id)] = root(b.id)

    groups: dict[str, list[str]] = {}
    for t in tracks:  # input order within each island
        groups.setdefault(root(t.id), []).append(t.id)
    order = {t.id: t.index for t in tracks}
    ranked = sorted(groups.values(), key=lambda g: (-len(g), order[g[0]]))
    return [Island(number=n, tracks=g) for n, g in enumerate(ranked, start=1)]


def best_chain(
    ids: list[str],
    pairs: dict[tuple[str, str], PairResult],
    bpms: dict[str, float],
    max_stretch: float,
) -> tuple[list[str], float] | None:
    """The ordering of distinct tracks where every neighbouring pair is valid and the chain's
    slowest and fastest tracks fit within `max_stretch`, using the most tracks, then the
    lowest summed score, then the earliest in input order (`ids` order).

    Dynamic program over (subset, last): every extension of a state adds the same suffix, so
    keeping one best (score, path) per state is exact. A subset's BPM spread only grows as
    tracks are added, so a subset over the limit is pruned exactly. O(2^k * k^2).
    """
    k = len(ids)
    edge = {
        (i, j): pairs[(ids[i], ids[j])].score
        for i in range(k)
        for j in range(k)
        if i != j and pairs[(ids[i], ids[j])].valid
    }
    best: dict[tuple[int, int], tuple[float, tuple[int, ...]]] = {
        (1 << i, i): (0.0, (i,)) for i in range(k)
    }
    span: dict[int, tuple[float, float]] = {1 << i: (bpms[ids[i]],) * 2 for i in range(k)}

    # Masks in increasing popcount order, so every state is final before it is extended.
    for mask in sorted(range(1, 1 << k), key=int.bit_count):
        for last in range(k):
            state = best.get((mask, last))
            if state is None:
                continue
            score, path = state
            lo, hi = span[mask]
            for nxt in range(k):
                if mask & (1 << nxt) or (last, nxt) not in edge:
                    continue
                bpm = bpms[ids[nxt]]
                new_lo, new_hi = min(lo, bpm), max(hi, bpm)
                if stretch(new_lo, new_hi) > max_stretch:
                    continue
                new_mask = mask | (1 << nxt)
                span[new_mask] = (new_lo, new_hi)
                key = (new_mask, nxt)
                candidate = (round(score + edge[(last, nxt)], 9), path + (nxt,))
                if key not in best or candidate < best[key]:
                    best[key] = candidate

    chains = [(len(path), score, path) for score, path in best.values() if len(path) >= 2]
    if not chains:
        return None
    _, score, path = min(chains, key=lambda c: (-c[0], c[1], c[2]))
    return [ids[i] for i in path], score


def chain_islands(
    islands: list[Island],
    pairs: dict[tuple[str, str], PairResult],
    bpms: dict[str, float],
    max_stretch: float,
    max_tracks: int,
) -> list[Island]:
    """Fills each multi-track island's chain, or the reason it has none."""
    for island in islands:
        if island.singleton:
            continue
        if len(island.tracks) > max_tracks:
            island.reason = f"{TOO_LARGE} ({len(island.tracks)} tracks > {max_tracks})"
            continue
        found = best_chain(island.tracks, pairs, bpms, max_stretch)
        if found is None:
            island.reason = NO_VALID_PAIR
            continue
        island.chain, island.chain_score = found
        island.left_out = [t for t in island.tracks if t not in island.chain]
    return islands
