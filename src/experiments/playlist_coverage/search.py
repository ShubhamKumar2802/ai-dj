"""Several chains per island: the best chain, then the best of the tracks left, and so on.

Pure: works only on the pair matrix and BPMs. Each pass is playlist_fallback's search over the
island's remaining tracks, except that a group over the exact limit gets a beam search instead
of being skipped when a beam width is set.
"""

from dataclasses import dataclass

from experiments.playlist_fallback.schema import CUT
from experiments.playlist_fallback.search import (
    TEMPO_RANGES,
    Pairs,
    _searchable,
    best_chain,
    tempo_ranges,
)
from experiments.playlist_islands.islands import NO_VALID_PAIR, TOO_LARGE, Island
from experiments.playlist_islands.pairs import stretch
from experiments.playlist_islands.tempo import chain_tempo


@dataclass
class Chain:
    island: int
    order: int  # 1 = the island's first chain found
    tracks: list[str]
    score: float
    tempo: float
    beam: bool  # found by beam search, so possibly not the best


def beam_chain(
    ids: list[str],
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    beam_width: int,
    max_cuts: int | None = None,
) -> tuple[list[str], float] | None:
    """`best_chain`'s layered search, keeping the `beam_width` best states of each chain length
    by (score, path). Equal to `best_chain` when no layer is wider than the beam."""
    k = len(ids)
    edge = {
        (i, j): pairs[(ids[i], ids[j])]
        for i in range(k)
        for j in range(k)
        if i != j and pairs[(ids[i], ids[j])].valid
    }
    layer = {(1 << i, i, 0): (0.0, (i,)) for i in range(k)}
    span = {1 << i: (bpms[ids[i]],) * 2 for i in range(k)}
    best = None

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
        if len(following) > beam_width:
            kept = sorted(following.items(), key=lambda item: item[1])[:beam_width]
            following = dict(kept)
        for score, path in following.values():
            option = (-len(path), score, path)
            if best is None or option < best:
                best = option
        layer = following

    if best is None:
        return None
    _, score, path = best
    return [ids[i] for i in path], score


def _too_large(ids: list[str], bpms: dict[str, float], max_tracks: int, scope: str) -> str:
    if scope == TEMPO_RANGES:
        lo, hi = min(bpms[t] for t in ids), max(bpms[t] for t in ids)
        return f"tempo range {lo:.1f}–{hi:.1f} BPM {TOO_LARGE} ({len(ids)} tracks > {max_tracks})"
    return f"{TOO_LARGE} ({len(ids)} tracks > {max_tracks})"


def _best(
    remaining: list[str],
    position: dict[str, int],
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    max_tracks: int,
    scope: str,
    max_cuts: int | None,
    beam_width: int | None,
) -> tuple[tuple[list[str], float, bool] | None, list[str]]:
    """The best chain over `remaining` (whole, or across its tempo ranges), whether beam search
    found it, and why any group was skipped."""
    if scope == TEMPO_RANGES:
        groups = [_searchable(g, pairs) for g in tempo_ranges(remaining, bpms, max_stretch)]
    else:
        groups = [remaining]
    best, best_key, skipped = None, None, []
    for ids in groups:
        beam = len(ids) > max_tracks
        if beam and beam_width is None:
            skipped.append(_too_large(ids, bpms, max_tracks, scope))
            continue
        if len(ids) < 2:
            continue
        if beam:
            found = beam_chain(ids, pairs, bpms, max_stretch, beam_width, max_cuts)
        else:
            found = best_chain(ids, pairs, bpms, max_stretch, max_cuts)
        if found is None:
            continue
        chain, score = found
        key = (-len(chain), score, [position[t] for t in chain])
        if best_key is None or key < best_key:
            best, best_key = (chain, score, beam), key
    return best, skipped


def island_chains(
    island: Island,
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    max_tracks: int,
    scope: str,
    max_cuts: int | None = None,
    further: bool = False,
    min_tracks: int = 2,
    beam_width: int | None = None,
) -> list[Chain]:
    """The island's chains in the order found, and its `chain`, `chain_score`, `reason` and
    `left_out` filled as playlist_fallback fills them, from its first chain."""
    position = {t: n for n, t in enumerate(island.tracks)}
    remaining = list(island.tracks)
    chains: list[Chain] = []
    reasons: list[str] = []
    while True:
        found, skipped = _best(
            remaining,
            position,
            pairs,
            bpms,
            max_stretch,
            max_tracks,
            scope,
            max_cuts,
            beam_width,
        )
        reasons += [r for r in skipped if r not in reasons]
        if found is None:
            break
        tracks, score, beam = found
        if chains and len(tracks) < min_tracks:
            break
        chains.append(
            Chain(
                island.number,
                len(chains) + 1,
                tracks,
                score,
                chain_tempo([bpms[t] for t in tracks]),
                beam,
            )
        )
        if not further:
            break
        remaining = [t for t in remaining if t not in tracks]

    island.reason = "; ".join(reasons) or None
    if chains:
        island.chain, island.chain_score = chains[0].tracks, chains[0].score
        used = {t for c in chains for t in c.tracks}
        island.left_out = [t for t in island.tracks if t not in used]
    else:
        island.reason = island.reason or NO_VALID_PAIR
    return chains


def all_chains(
    islands: list[Island],
    pairs: Pairs,
    bpms: dict[str, float],
    max_stretch: float,
    max_tracks: int,
    scope: str,
    max_cuts: int | None = None,
    further: bool = False,
    min_tracks: int = 2,
    beam_width: int | None = None,
) -> list[Chain]:
    """Every kept chain of every multi-track island, in mix order: slowest chain tempo first,
    then island, then the order found."""
    chains = [
        c
        for island in islands
        if not island.singleton
        for c in island_chains(
            island,
            pairs,
            bpms,
            max_stretch,
            max_tracks,
            scope,
            max_cuts,
            further,
            min_tracks,
            beam_width,
        )
    ]
    return sorted(chains, key=lambda c: (c.tempo, c.island, c.order))
