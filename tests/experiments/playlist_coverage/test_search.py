import copy
import random

import pytest

from experiments.playlist_coverage.search import all_chains, beam_chain, island_chains
from experiments.playlist_fallback.schema import BASS_SWAP
from experiments.playlist_fallback.search import (
    ISLAND,
    TEMPO_RANGES,
    best_chain,
    chain_islands,
)
from experiments.playlist_islands.islands import TOO_LARGE, Island
from tests.experiments.playlist_fallback.test_search import _matrix, _random_matrix


@pytest.mark.parametrize("seed", range(20))
def test_wide_beam_equals_exact_search(seed):
    rng = random.Random(seed)
    ids, bpms, pairs = _random_matrix(rng, 7, 0.04, cuts=seed % 2 == 0)
    cuts = 1 if seed % 2 == 0 else None
    assert beam_chain(ids, pairs, bpms, 0.04, 10**6, cuts) == best_chain(
        ids, pairs, bpms, 0.04, cuts
    )


@pytest.mark.parametrize("seed", range(10))
def test_narrow_beam_still_gives_a_valid_chain(seed):
    ids, bpms, pairs = _random_matrix(random.Random(seed), 8, 0.04)
    found = beam_chain(ids, pairs, bpms, 0.04, 1)
    if best_chain(ids, pairs, bpms, 0.04) is None:
        assert found is None
        return
    chain, score = found
    assert len(set(chain)) == len(chain) >= 2
    assert all(pairs[(a, b)].valid for a, b in zip(chain, chain[1:]))
    assert score == pytest.approx(sum(pairs[(a, b)].score for a, b in zip(chain, chain[1:])))


def _two_groups():
    """13 tracks chained at ~133.6 BPM and 4 at ~140-144 BPM in one island, with no valid
    link between the groups."""
    slow = [f"s{i}" for i in range(13)]
    fast = [f"f{i}" for i in range(4)]
    ids = slow + fast
    bpms = {
        **{t: 132.0 + 0.25 * i for i, t in enumerate(slow)},
        **{t: 140.0 + i for i, t in enumerate(fast)},
    }
    edges = {(a, b): (0.1, BASS_SWAP) for g in (slow, fast) for a, b in zip(g, g[1:])}
    return ids, bpms, edges, slow, fast


def _search(ids, bpms, edges, limit=0.03, max_tracks=16, scope=TEMPO_RANGES, **kw):
    pairs = _matrix(ids, bpms, limit, edges)
    island = Island(number=1, tracks=list(ids))
    return island_chains(island, pairs, bpms, limit, max_tracks, scope, **kw), island, pairs


def test_second_chain_in_another_tempo_range():
    ids, bpms, edges, slow, fast = _two_groups()
    chains, island, _ = _search(ids, bpms, edges, further=True, min_tracks=3)
    assert [c.tracks for c in chains] == [slow, fast]
    assert [c.order for c in chains] == [1, 2]
    assert island.left_out == [] and island.chain == slow


def test_short_further_chain_not_kept():
    ids, bpms, edges, slow, fast = _two_groups()
    ids = slow + fast[:2]
    chains, island, _ = _search(ids, bpms, edges, further=True, min_tracks=3)
    assert [c.tracks for c in chains] == [slow]
    assert island.left_out == fast[:2]


def test_first_chain_kept_even_below_the_minimum():
    ids = ["a", "b"]
    bpms = {"a": 130.0, "b": 130.0}
    chains, _, _ = _search(ids, bpms, {("a", "b"): (0.1, BASS_SWAP)}, further=True, min_tracks=3)
    assert [c.tracks for c in chains] == [["a", "b"]]


@pytest.mark.parametrize("scope", [ISLAND, TEMPO_RANGES])
@pytest.mark.parametrize("seed", range(12))
def test_further_off_matches_fallback(scope, seed):
    rng = random.Random(seed)
    ids, bpms, pairs = _random_matrix(rng, 9, 0.03)
    max_tracks = 6 if seed % 3 == 0 else 16
    theirs = chain_islands([Island(1, list(ids))], pairs, bpms, 0.03, max_tracks, scope, 2)[0]
    mine = Island(1, list(ids))
    chains = island_chains(mine, pairs, bpms, 0.03, max_tracks, scope, 2)
    assert (mine.chain, mine.chain_score, mine.reason, mine.left_out) == (
        theirs.chain,
        theirs.chain_score,
        theirs.reason,
        theirs.left_out,
    )
    assert len(chains) == (1 if theirs.chain else 0)


def _big_range():
    ids = [f"t{i}" for i in range(19)]
    bpms = {t: 130.0 + 0.1 * i for i, t in enumerate(ids)}
    edges = {(a, b): (0.1, BASS_SWAP) for a, b in zip(ids, ids[1:])}
    return ids, bpms, edges


def test_range_over_the_limit_searched_by_beam():
    ids, bpms, edges = _big_range()
    chains, island, _ = _search(ids, bpms, edges, beam_width=50)
    assert chains[0].tracks == ids and chains[0].beam
    assert island.reason is None


def test_beam_off_skips_with_fallbacks_reason():
    ids, bpms, edges = _big_range()
    chains, island, _ = _search(ids, bpms, edges, beam_width=None)
    assert chains == []
    assert island.reason == f"tempo range 130.0–131.8 BPM {TOO_LARGE} (19 tracks > 16)"


def test_mix_order_by_tempo_island_then_order():
    ids, bpms, edges, slow, fast = _two_groups()
    slower = [f"x{i}" for i in range(3)]
    bpms2 = {**bpms, **{t: 111.5 for t in slower}}
    edges2 = {**edges, **{(a, b): (0.1, BASS_SWAP) for a, b in zip(slower, slower[1:])}}
    all_ids = ids + slower
    pairs = _matrix(all_ids, bpms2, 0.03, edges2)
    islands = [Island(1, list(ids)), Island(2, list(slower))]
    chains = all_chains(islands, pairs, bpms2, 0.03, 16, TEMPO_RANGES, further=True, min_tracks=3)
    assert [c.tracks for c in chains] == [slower, slow, fast]
    assert [c.tempo for c in chains] == sorted(c.tempo for c in chains)


def test_singletons_ignored():
    pairs = _matrix(["a"], {"a": 130.0}, 0.03, {})
    island = Island(1, ["a"])
    assert all_chains([copy.copy(island)], pairs, {"a": 130.0}, 0.03, 16, TEMPO_RANGES) == []
