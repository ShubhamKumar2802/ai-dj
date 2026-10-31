# Proposal

## Why

`vocal_free_windows` showed how to join one pair: leave A at a vocal-free window and bass-swap into B. The user judged the bass swap the best of three styles. That experiment assumed someone hands it a pair at about the same BPM. Nothing yet picks those pairs from a pile of tracks. This sandbox experiment does that job, sitting in front of the transition: given n tracks, find which A → B pairs a bass swap can join cleanly, rank them, and render the groups of tracks that fit together as continuous mixes, so the result can be judged by ear.

Listening to the first version (fixed 16-bar swap, B entered at bar 1, no tempo matching) gave three corrections:

1. **B's opening isn't always safe.** Some songs sing over their intro. B must be entered inside a vocal-free window.
2. **A's exit must stay vocal-free until the transition finishes.** In the first version A's vocal could come back mid-swap, so a window that ends before the swap does is not a valid exit.
3. **Real DJs beat-sync before a transition.** They move one track's tempo to match the other's and line up the bars, which removes the drift artifacts. The experiment should do the same instead of filtering on drift.

Production's `edge_builder` + `path_search` also score pairs and order tracks, but for a different transition and objective. Here the transition is fixed (a bass swap that has to fit inside both tracks' vocal-free windows), and vocal-free windows are the evidence for where a pair can join.

## What Changes

- New sandbox experiment `src/experiments/playlist_islands/`, with its own `config.yaml` and a CLI runner, laid out like the other experiments. Nothing in production imports it.
- **Input:** n tracks, given as a folder or an explicit list in config (default `music/gold-set/`, 15 tracks).
- **Per track (cached):**
  - features from the existing feature extractor, plus a vocal stem, per-bar vocal level, vocal-free windows and a vocal chart PNG, reusing `vocal_free_windows` (stem cache, separation, levels, windows, plot)
  - an **entry window**: the earliest vocal-free window of at least the shortest swap length (4 bars) that starts by bar 32
  - an **exit window**: the earliest such window that starts after bar 32 and after the entry window
- **Directed pair matrix:** every ordered pair A → B (n × (n − 1) cells, empty diagonal), each judged in two stages.
  - **Filters**, which make a pair invalid:
    1. **Tempo:** the two tracks can't meet at a shared tempo with each one stretched by no more than the run's maximum stretch.
    2. **A has no exit window** (or not enough bars left after it for the swap).
    3. **B has no entry window.**
  - **Swap length:** the longest of a configured list (16, 8, 4 bars) that fits inside both A's exit window and B's entry window, so both tracks are vocal-free for the whole transition.
  - **Ranking score** for pairs that pass: a weighted sum of terms scaled to 0–1, with key weighted most heavily:
    - Camelot key distance
    - swap length (longer = better)
    - energy match across the swap
- **Near-misses are reported, not hidden:** pairs needing at most twice the stretch limit, and pairs whose BPMs are about ½× or 2× apart (a likely tempo-estimate error).
- **Islands:** groups of tracks linked by the tempo filter. Each island with two or more tracks is rendered as its **best chain**:
  - the ordering that uses the most tracks, where every neighbouring pair passes all filters and the whole chain's BPM spread fits within the stretch limit; ties are broken by the lowest total rank score
  - **beat-synced:** the chain plays at one tempo, the midpoint of its slowest and fastest BPM. Every track is time-stretched to it with pitch kept (Rubber Band), so bars line up at every junction.
  - each junction is a bass swap of that pair's swap length, starting at A's exit downbeat, with B entering at its entry window's first downbeat
  - the first track plays from its start, and the last track plays to its end
  - single tracks with no partner are listed only
- **Two runs:** the experiment runs once per configured maximum stretch, 3% and 6% by default (the project's `edge_builder` uses the same two ratios). Each run's outputs go in their own folder, so the two can be compared side by side.
- **Outputs per run:**
  - a matrix heatmap PNG
  - `pairs.csv` (every directed pair with its stretch, swap length, terms, score, and why it was filtered)
  - `summary.md` (islands, chains with chain tempo and per-junction remaining drift, near-misses, filter counts)
  - one mix WAV per island
- **Loudness:** every track in a mix is turned down to the quietest track's integrated LUFS, then the whole mix is peak-normalised to −1 dBFS. This avoids the clipping that boosting quiet tracks caused in `vocal_free_windows`.

## Capabilities

### New Capabilities

- `playlist-island-experiment`: a sandbox experiment that, for n tracks, finds each track's vocal-free entry and exit windows, builds a directed pair matrix (tempo within a stretch limit, a vocal-free exit in A and entry in B, and a swap length that fits both), ranks valid pairs (key, swap length, energy), groups tracks into islands, and renders each island's best chain as a beat-synced, continuous bass-swap mix. Results are informative only and never feed the production pipeline.

### Modified Capabilities

None. `vocal-free-transition-experiment`'s code is reused as a library and its requirements are unchanged. `feature_extractor` and `edge_builder` (whose Camelot `key_cost` is reused) are untouched.

## Impact

- **New code:** `src/experiments/playlist_islands/` and `tests/experiments/playlist_islands/`.
- **Dependencies:**
  - `pyrubberband` in the `experiments` group
  - the `rubberband` command-line tool, a system install (`brew install rubberband` on macOS) that `pyrubberband` calls
  - `demucs`, `torch`, `matplotlib` and `scipy` are already in the environment
- **Runtime:**
  - vocal separation is a one-off per track (about 13 s each on MPS), cached under `.cache/vocal_free_windows/`
  - the matrix, islands and chains take seconds
  - rendering adds a Rubber Band stretch per track per mix, a few seconds each
- **Disk:** about 50 MB of cached stem per track, plus one mix WAV per island per run under the git-ignored `outputs/`.
- **Existing code read, not changed:** `experiments.vocal_free_windows` (stem cache, separation, levels, windows, plot, bass swap band split and gain curves), `ingestion.feature_extractor.cache`/`loader`, `processing.edge_builder.cost.key_cost`, `render.playlist_renderer.writer`.
