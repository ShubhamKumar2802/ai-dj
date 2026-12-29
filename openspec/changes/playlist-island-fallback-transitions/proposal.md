# Proposal

## Why

Strict vocal-free entry windows leave many tracks unable to enter a chain: 28 no-entry cases across the three test sets, and only 4-track chains on `music/party-gold/`. The 16-track search guard also gives large islands no chain at all, even though a chain can only use one tempo range of an island. Looser rules need trying by ear without any risk to `playlist_islands`, whose results are still being judged.

## What Changes

- Add a sister experiment, `src/experiments/playlist_fallback/`, with its own config, tests and outputs. `playlist_islands` and its outputs are not edited.
- It reuses `playlist_islands` one way, by import: track analysis, tempo maths, islands, scoring helpers, the bass swap and the heatmap.
- Its config has independent switches. With all of them off, it reproduces `playlist_islands` exactly.
- **Trim to grid lock:** a vocal-free window that starts before the grid locks can still be an entry, from the lock bar onward.
- **Short intro entry:** a track with no full entry window can enter on a shorter vocal-free window of at least half the shortest swap, using the shortest swap. B must be clean through the swap's midpoint rather than the whole swap.
- **Cut on the downbeat:** a new transition for pairs where no bass swap is possible, when B has no entry window (B starts at bar 1), and separately when a swap fails the grid drift filter.
- **Cuts cost something:** a score penalty and a per-chain limit, both configured.
- **Tempo-range chain search:** search each range of tracks that fit the stretch limit instead of the whole island, with the size guard applied per range.

Not changing: exit windows beyond the check that an incoming swap has finished, the tempo filter (it still applies to cuts), and one tempo per chain.

## Capabilities

### New Capabilities

- `playlist-fallback-experiment`: a sandbox experiment that extends the playlist island experiment with switchable entry rules, a cut transition and a tempo-range chain search.

### Modified Capabilities

None. `playlist-island-pairing` keeps its own spec and can be archived before or after this change.

## Impact

- **New code:** `src/experiments/playlist_fallback/` and `tests/experiments/playlist_fallback/`.
- **Unchanged:** `src/experiments/playlist_islands/`, its tests, config and outputs. A later edit there could affect this sister, because it imports from there; the reverse can't happen.
- **Dependencies:** none new. It needs the same `pyrubberband` and `rubberband` as `playlist_islands`.
