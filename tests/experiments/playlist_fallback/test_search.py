import random

import pytest

from experiments.playlist_fallback.schema import BASS_SWAP, CUT, FallbackPair
from experiments.playlist_fallback.search import (
    ISLAND,
    TEMPO_RANGES,
    best_chain,
    chain_islands,
    tempo_ranges,
)
from experiments.playlist_islands.islands import TOO_LARGE, Island, find_islands
from experiments.playlist_islands.islands import best_chain as strict_best_chain
from experiments.playlist_islands.pairs import stretch
from experiments.playlist_islands.schema import TEMPO
from tests.experiments.playlist_islands.fixtures import make_track


def _matrix(ids, bpms, limit, edges):
    """`edges`: {(a, b): (score, transition)}; everything else is invalid."""
    pairs = {}
    for a in ids:
        for b in ids:
            if a == b:
                continue
            needed = stretch(bpms[a], bpms[b])
            p = FallbackPair(a=a, b=b, stretch=needed)
            if needed > limit:
                p.reasons.append(TEMPO)
            if (a, b) in edges and needed <= limit:
                p.score, p.transition = edges[(a, b)]
            else:
                p.reasons.append("no")
            pairs[(a, b)] = p
    return pairs


def _line(n, cuts_at=(), score=0.1):
    """t0 -> t1 -> ... -> t(n-1) at one tempo, cuts at the given edge positions."""
    ids = [f"t{i}" for i in range(n)]
    bpms = {t: 130.0 for t in ids}
    edges = {
        (ids[i], ids[i + 1]): (score, CUT if i in cuts_at else BASS_SWAP) for i in range(n - 1)
    }
    return ids, bpms, edges


def test_limit_reached_gives_the_shorter_chain():
    ids, bpms, edges = _line(8, cuts_at={0, 3, 6})  # 8 tracks need 3 cuts
    pairs = _matrix(ids, bpms, 0.03, edges)
    chain, _ = best_chain(ids, pairs, bpms, 0.03, max_cuts=2)
    assert len(chain) == 7 and chain == ids[:7]


def test_no_limit_gives_the_longest():
    ids, bpms, edges = _line(8, cuts_at={0, 3, 6})
    chain, _ = best_chain(ids, _matrix(ids, bpms, 0.03, edges), bpms, 0.03, max_cuts=None)
    assert chain == ids


def test_zero_cuts():
    ids, bpms, edges = _line(5, cuts_at={1})
    chain, _ = best_chain(ids, _matrix(ids, bpms, 0.03, edges), bpms, 0.03, max_cuts=0)
    assert chain == ids[2:]


def test_cheap_path_over_budget_does_not_hide_a_dearer_one():
    # the cheapest way to reach {t0, t1, t3} spends the only cut, leaving t2 -> t4 out of
    # reach; the dearer no-cut way to the same tracks is the one that reaches all five
    ids = ["t0", "t1", "t2", "t3", "t4"]
    bpms = {t: 130.0 for t in ids}
    edges = {
        ("t0", "t1"): (0.1, CUT),
        ("t1", "t3"): (0.1, BASS_SWAP),
        ("t3", "t2"): (0.1, BASS_SWAP),
        ("t0", "t3"): (0.5, BASS_SWAP),
        ("t3", "t1"): (0.5, BASS_SWAP),
        ("t1", "t2"): (0.5, BASS_SWAP),
        ("t2", "t4"): (0.1, CUT),
    }
    chain, _ = best_chain(ids, _matrix(ids, bpms, 0.03, edges), bpms, 0.03, max_cuts=1)
    assert chain == ["t0", "t3", "t1", "t2", "t4"]


def _random_matrix(rng, n, limit, cuts=False):
    ids = [f"t{i}" for i in range(n)]
    bpms = {t: rng.uniform(120.0, 140.0) for t in ids}
    edges = {
        (a, b): (round(rng.random(), 3), CUT if cuts and rng.random() < 0.4 else BASS_SWAP)
        for a in ids
        for b in ids
        if a != b and rng.random() < 0.4
    }
    return ids, bpms, _matrix(ids, bpms, limit, edges)


@pytest.mark.parametrize("seed", range(20))
def test_no_cuts_matches_playlist_islands(seed):
    ids, bpms, pairs = _random_matrix(random.Random(seed), 8, 0.04)
    assert best_chain(ids, pairs, bpms, 0.04, 2) == strict_best_chain(ids, pairs, bpms, 0.04)


def test_no_chain():
    ids, bpms, _ = _line(3)
    assert best_chain(ids, _matrix(ids, bpms, 0.03, {}), bpms, 0.03) is None


def test_tempo_ranges_are_maximal_and_in_input_order():
    bpms = {"a": 130.0, "b": 100.0, "c": 134.0, "d": 138.0, "e": 101.0}
    assert tempo_ranges(list(bpms), bpms, 0.029) == [["b", "e"], ["a", "c"], ["c", "d"]]
    assert tempo_ranges(list(bpms), bpms, 0.031) == [["b", "e"], ["a", "c", "d"]]


def _chained(ids, bpms, limit, edges, max_tracks, scope, max_cuts=None):
    pairs = _matrix(ids, bpms, limit, edges)
    island = Island(number=1, tracks=ids)
    return chain_islands([island], pairs, bpms, limit, max_tracks, scope, max_cuts)[0]


def _steps(n_tracks=28):
    """A staircase: each track links to the next, and any chain fits only one range."""
    ids = [f"t{i}" for i in range(n_tracks)]
    bpms = {t: 100.0 * 1.006**i for i, t in enumerate(ids)}
    edges = {(ids[i], ids[i + 1]): (0.1, BASS_SWAP) for i in range(n_tracks - 1)}
    return ids, bpms, edges


def test_large_island_with_small_ranges():
    ids, bpms, edges = _steps()
    island = _chained(ids, bpms, 0.03, edges, 16, TEMPO_RANGES)
    assert len(island.tracks) == 28 and island.chain and island.reason is None


def test_one_range_too_large():
    fast = [f"f{i}" for i in range(4)]
    slow = [f"s{i}" for i in range(20)]
    ids = slow + fast
    bpms = {t: 100.0 for t in slow} | {t: 130.0 for t in fast}
    edges = {
        (a, b): (0.1, BASS_SWAP) for group in (slow, fast) for a in group for b in group if a != b
    }
    island = _chained(ids, bpms, 0.03, edges, 16, TEMPO_RANGES)
    assert island.chain == fast
    assert TOO_LARGE in island.reason
    assert "100.0–100.0" in island.reason and "20 tracks" in island.reason


def test_every_range_too_large():
    ids = [f"s{i}" for i in range(20)]
    bpms = {t: 100.0 for t in ids}
    edges = {(a, b): (0.1, BASS_SWAP) for a in ids for b in ids if a != b}
    island = _chained(ids, bpms, 0.03, edges, 16, TEMPO_RANGES)
    assert island.chain is None and TOO_LARGE in island.reason


def test_tracks_with_no_pair_do_not_count_towards_the_guard():
    ids = [f"s{i}" for i in range(20)]
    bpms = {t: 100.0 for t in ids}
    island = _chained(ids, bpms, 0.03, {("s0", "s1"): (0.1, BASS_SWAP)}, 16, TEMPO_RANGES)
    assert island.chain == ["s0", "s1"] and island.reason is None


def test_island_scope_too_large():
    ids, bpms, edges = _steps()
    island = _chained(ids, bpms, 0.03, edges, 16, ISLAND)
    assert island.chain is None and island.reason == f"{TOO_LARGE} (28 tracks > 16)"


@pytest.mark.parametrize("cuts", [False, True])
@pytest.mark.parametrize("seed", range(30))
def test_both_scopes_agree(seed, cuts):
    ids, bpms, pairs = _random_matrix(random.Random(seed), 9, 0.03, cuts)
    tracks = [make_track(i, bpm=bpms[t]) for i, t in enumerate(ids)]
    for t, tid in zip(tracks, ids):
        t.id = tid
    results = {}
    for scope in (ISLAND, TEMPO_RANGES):
        islands = chain_islands(find_islands(tracks, pairs), pairs, bpms, 0.03, 16, scope, 1)
        results[scope] = {tuple(i.tracks): (i.chain, i.chain_score) for i in islands}
    assert results[ISLAND] == results[TEMPO_RANGES]
