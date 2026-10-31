import random
from itertools import permutations

from experiments.playlist_islands.islands import (
    NO_VALID_PAIR,
    TOO_LARGE,
    Island,
    best_chain,
    chain_islands,
    find_islands,
)
from experiments.playlist_islands.pairs import stretch
from experiments.playlist_islands.schema import NO_EXIT, TEMPO, PairResult


def _pairs(ids, valid=None, scores=None, tempo_ok=None):
    """Directed pair matrix. `valid`: (a, b) passing every filter (default: all).
    `tempo_ok`: (a, b) passing the tempo filter (default: same as valid)."""
    valid = set(permutations(ids, 2)) if valid is None else set(valid)
    tempo_ok = valid if tempo_ok is None else set(tempo_ok)
    scores = scores or {}
    out = {}
    for a, b in permutations(ids, 2):
        reasons = [] if (a, b) in valid else ([NO_EXIT] if (a, b) in tempo_ok else [TEMPO])
        score = scores.get((a, b), 0.5) if not reasons else None
        out[(a, b)] = PairResult(a, b, 0.0, reasons=reasons, score=score)
    return out


def _bpms(ids, bpm=130.0):
    return {i: bpm for i in ids}


class _T:
    def __init__(self, i):
        self.id, self.index = f"t{i}", i


def test_linked_through_a_neighbour():
    ids = ["t0", "t1", "t2"]
    pairs = _pairs(ids, valid={("t0", "t1"), ("t1", "t2")})
    islands = find_islands([_T(i) for i in range(3)], pairs)
    assert [i.tracks for i in islands] == [["t0", "t1", "t2"]]


def test_every_track_in_exactly_one_island_and_singletons():
    ids = ["t0", "t1", "t2", "t3"]
    islands = find_islands([_T(i) for i in range(4)], _pairs(ids, valid={("t0", "t2")}))
    assert [i.tracks for i in islands] == [["t0", "t2"], ["t1"], ["t3"]]
    assert [i.singleton for i in islands] == [False, True, True]


def test_full_chain_exists():
    ids = ["t0", "t1", "t2"]
    pairs = _pairs(ids, valid={("t2", "t0"), ("t0", "t1")})
    chain, _ = best_chain(ids, pairs, _bpms(ids), 0.03)
    assert chain == ["t2", "t0", "t1"]


def test_lowest_score_wins_among_full_chains():
    ids = ["t0", "t1", "t2"]
    scores = {("t0", "t1"): 0.9, ("t1", "t2"): 0.9, ("t2", "t1"): 0.1, ("t1", "t0"): 0.1}
    chain, score = best_chain(ids, _pairs(ids, scores=scores), _bpms(ids), 0.03)
    assert chain == ["t2", "t1", "t0"] and round(score, 6) == 0.2


def test_only_a_sub_chain_is_valid():
    ids = ["t0", "t1", "t2", "t3"]
    pairs = _pairs(ids, valid={("t0", "t1"), ("t1", "t2")}, tempo_ok=set(permutations(ids, 2)))
    [island] = chain_islands([Island(1, ids)], pairs, _bpms(ids), 0.03, 12)
    assert island.chain == ["t0", "t1", "t2"]
    assert island.left_out == ["t3"]


def test_track_without_exit_only_last():
    ids = ["t0", "t1", "t2"]
    valid = {(a, b) for a, b in permutations(ids, 2) if a != "t1"}
    chain, _ = best_chain(ids, _pairs(ids, valid=valid), _bpms(ids), 0.03)
    assert chain[-1] == "t1"


def test_chain_spread_too_wide():
    ids = ["t0", "t1", "t2"]
    bpms = {"t0": 130.0, "t1": 134.0, "t2": 138.0}
    pairs = _pairs(ids, valid={("t0", "t1"), ("t1", "t2")})
    chain, _ = best_chain(ids, pairs, bpms, 0.029)
    assert len(chain) == 2  # all three would need ~3.0%
    full, _ = best_chain(ids, pairs, bpms, 0.031)
    assert full == ["t0", "t1", "t2"]


def test_island_too_large():
    ids = [f"t{i}" for i in range(5)]
    [island] = chain_islands([Island(1, ids)], _pairs(ids), _bpms(ids), 0.03, 4)
    assert island.chain is None and TOO_LARGE in island.reason


def test_island_with_no_valid_pair():
    ids = ["t0", "t1"]
    pairs = _pairs(ids, valid=set(), tempo_ok=set(permutations(ids, 2)))
    [island] = chain_islands([Island(1, ids)], pairs, _bpms(ids), 0.03, 12)
    assert island.chain is None and island.reason == NO_VALID_PAIR


def test_matches_brute_force_with_spread_limit():
    rng = random.Random(7)
    ids = [f"t{i}" for i in range(6)]
    bpms = {i: round(rng.uniform(128, 136), 1) for i in ids}
    limit = 0.02
    valid = {p for p in permutations(ids, 2) if rng.random() < 0.6}
    scores = {p: round(rng.random(), 3) for p in valid}
    pairs = _pairs(ids, valid=valid, scores=scores)

    def brute():
        for n in range(len(ids), 1, -1):
            best = None
            for perm in permutations(range(len(ids)), n):
                tempos = [bpms[ids[i]] for i in perm]
                if stretch(min(tempos), max(tempos)) > limit:
                    continue
                steps = list(zip(perm, perm[1:]))
                if all((ids[a], ids[b]) in valid for a, b in steps):
                    s = round(sum(scores[(ids[a], ids[b])] for a, b in steps), 9)
                    if best is None or (s, perm) < best:
                        best = (s, perm)
            if best:
                return [ids[i] for i in best[1]], best[0]
        return None

    assert best_chain(ids, pairs, bpms, limit) == brute()
