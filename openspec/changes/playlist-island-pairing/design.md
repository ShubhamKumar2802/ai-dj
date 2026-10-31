# Design

## Context

See proposal.md (Why). The current state that shapes the approach:

- **`experiments/vocal_free_windows`** (archived, spec `vocal-free-transition-experiment`) already has, as plain functions:
  - `stem_cache.get_or_separate` (stems cached by `(content_hash, separator_version)` under `.cache/vocal_free_windows/`) and `separation.separate_file`
  - `levels.bar_levels`, `windows.find_windows` / `threshold`, `plot.draw_vocal_lane`
  - `mix.transition_span` / `bars_left` / `segment`, and `bass_swap.split_low` / `gain_curves`
- **`processing/edge_builder/cost.py`** has `key_cost(key_a, key_b, conf_a, conf_b)`: the Camelot distance scaled to 0–1 (0 same key, 0.25 neighbour or relative, up to 1), blended towards 0.5 as key confidence drops. `EdgeBuilderConfig` has `energy_full_cost_delta = 6.0` dB and the tempo ratios `tier2_max_bpm_ratio = 0.03` / `tempo_full_cost_ratio = 0.06`, the source of this experiment's 3% / 6% stretch limits.
- **`RawFeatures.energy_curve`** is per-bar LUFS, aligned with `per_bar_features`.
- **Vocal-free window lengths on the gold set** (measured from the cached stems, default thresholds):
  - no track has a 16-bar window after bar 32; the longest is 15 (Koi Kahe)
  - 5 of 15 have one of 8 bars or more
  - about 10 have one of 4 bars or more

  So a fixed long swap would leave almost no valid pairs, and the swap length has to fit the windows.
- **First version's listening findings** (proposal.md Why):
  - B's opening can be sung
  - A's vocal came back mid-swap
  - drift, not tempo, was the limiting artifact

  This revision makes both windows cover the whole swap and beat-syncs every chain.
- **Rubber Band** isn't installed. `pyrubberband` is a thin wrapper that calls the `rubberband` command-line tool.

## Goals / Non-Goals

**Goals:**
- One invocation: analyse n tracks once, then produce a complete, comparable output set per stretch limit.
- No vocal from either track under any part of any transition, as far as the stem shows.
- Beat-synced mixes: one tempo per chain, bars aligned at every junction.
- Pair scoring that can be tested from small hand-built track records, with no audio. Only analysis and rendering touch audio.

**Non-Goals:**
- Tempo ramps between junctions, or keeping each track at its own tempo. A chain holds one tempo.
- Rendering the remaining drift away. It is reported. Correcting tempo wobble inside a track would need beat-by-beat warping.
- An energy arc, track-count or duration targets, or familiarity. Those are production `path_search` concerns.
- Changing `vocal_free_windows`, `edge_builder` or `render/`.

## Decisions

### Module layout

`src/experiments/playlist_islands/`:

| File | Role |
|---|---|
| `config.yaml` / `config.py` | tracks (`tracks_dir` xor `tracks`), separator and windows (the `vocal_free_windows` section models, reused), `grid` (`lock_bars`, `tolerance`, `max_drift_ms`), `exit_after_bar`, `swap_bars_options` (descending, even), `crossover_hz`, `max_stretches`, `score` weights and scales, `max_island_tracks`, `peak_dbfs`, outputs. Every field required, unknown keys are errors |
| `schema.py` | the plain `TrackAnalysis` / `PairResult` / `TrackFailure` records and reason strings shared by the pure modules |
| `track_rules.py` | grid lock bar, entry and exit windows from windows and downbeats (pure) |
| `analysis.py` | per track: cached features, cached stem, levels, windows, entry and exit windows, vocal chart PNG. Returns `TrackAnalysis` |
| `pairs.py` | stretch, the three filters, swap length, the three terms, score, near-miss flags (pure) |
| `islands.py` | tempo links, connected components, best chain search with the spread limit (pure) |
| `tempo.py` | chain tempo, per-track time scale, remaining drift (pure) |
| `chain_mix.py` | renders a chain: Rubber Band stretch per track, the junction loop, loudness gains, peak scaling |
| `heatmap.py` | matrix PNG |
| `report.py` | `pairs.csv` and `summary.md` |
| `run_experiment.py` | CLI: `[--config PATH]`; analysis once, then one run per stretch limit |

### Grid lock (per track, computed once)

The first live run showed three junctions drifting by 1.1–1.6 s over 4 bars despite beat-sync. All three entered F.A.L.T.U or Just Chill at bars 1–4, where the detected bars are about 1.4–1.5 s long against the 1.76–1.83 s their BPM implies (downbeat confidence 0.01–0.04). Stretching by a track's overall BPM can't fix a grid that is wrong where the swap happens. Two guards:

- **Grid lock bar:** the first bar k such that bars k … k+`grid.lock_bars`−1 each have a length within `grid.tolerance` of `240/bpm`. The defaults are 4 bars and 5%. Entry and exit windows can't start before it. If the grid never locks, the track has no windows. The feature extractor's `grid_start` can't serve here, because it is just the first detected downbeat.
- **Grid drift filter** (below): catches a broken grid anywhere else in the swap, whatever the cause.

### Entry and exit windows (per track, computed once)

`min_swap = min(swap_bars_options)` (4). Both windows also need `first_bar ≥ grid_lock_bar`.

- **Entry window:** the first window with `length ≥ min_swap` and `first_bar ≤ exit_after_bar`. None means the track can only open a chain.
- **Exit window:** the first window with `length ≥ min_swap`, `first_bar > exit_after_bar`, `first_bar > entry.last_bar` (when there is an entry), and `bars_left(downbeats, first_bar) ≥ min_swap`. None means the track can only close a chain. The reason is stored on the track (`no exit window`), as is `no entry window`.

Because the exit starts after the entry window ends, and an incoming swap is never longer than the entry window, a middle track's incoming swap is always finished before its outgoing swap starts. That holds by construction, with no extra config check.

### Pair terms

- **Stretch (filter):** `(hi − lo) / (hi + lo)`. It is symmetric, and it's the distance each track moves to meet at the harmonic midpoint `2·lo·hi / (lo + hi)`, the tempo that makes the slower track speed up by the same ratio the faster one slows down. That's the precise form of "no track moves more than it has to" (the user's choice); a plain median or mean would stretch one side more.
- **Swap length:** the largest `L` in `swap_bars_options` with `L ≤ min(exit.length, entry.length, bars_left(A, exit.first_bar))`. It always exists when both windows exist, because both are at least `min_swap`.
- **Key:** `edge_builder.cost.key_cost(...)`, the production definition.
- **Swap term:** `1 − L / max(swap_bars_options)`.
- **Energy:** `rel(t, first, L) = mean(energy[first-1 : first-1+L]) − lufs(t)`, with A's bars from its exit and B's from its entry. The term is `min(1, |rel_A − rel_B| / energy_full_cost_db)`, using 6 dB.
- **Score:** `Σ wᵢ·termᵢ / Σ wᵢ`, with `{key: 0.5, swap: 0.3, energy: 0.2}`. Config requires key to be the largest weight.
- **Grid drift (filter):** `remaining_drift_ms(dbA, exit, bpm_A/T, dbB, entry, bpm_B/T, L)`, where `T = 2·lo·hi/(lo+hi)` is the pair's shared tempo. It is invalid above `grid.max_drift_ms` (50), with reason `grid drift` and heatmap letter `g`. On steady grids the stretched bar lengths are equal for any T, so the pair-level value matches the chain-level drift reported later, up to the small tempo difference.
- **Near-miss:** `limit < stretch ≤ near_miss_factor · limit` (factor 2), or `stretch(bpm_A, 2·bpm_B) ≤ limit`, or `stretch(bpm_A, bpm_B/2) ≤ limit`.
- *Alternative:* a stretch ranking term. Left out on purpose, because stretch is already capped by the filter, and a fourth weight should wait until listening shows stretch amount matters within the cap.

### Islands and best chain

- **Links:** a link exists when the stretch is within the limit. That's symmetric, so union-find over pairs gives the islands, in input order.
- **Best chain:** a dynamic program over `(subset, last track)` within one island. An edge is a valid pair. Each state keeps the best `(score, path)`; final selection is the longest path, then the lowest score, then the earliest path in input order. The **spread limit** is applied per subset: a subset whose `(hi − lo)/(hi + lo)` is over the limit is never extended. Spread can only grow as tracks are added, so pruning there is exact, and keeping one best path per state stays exact as before. Cost is `O(2^k · k²)` in the worst case, with `max_island_tracks: 16` as the guard. With beat-sync, a 3% stretch already links the whole gold set into one 15-track island, but valid pairs are sparse (many tracks lack an entry or exit window), so the search finishes in well under a second there.

### Beat-sync (`tempo.py`)

- **Chain tempo:** `T = 2·lo·hi / (lo + hi)` over the chain's BPMs.
- **Per track:** the Rubber Band rate is `T / bpm` (above 1 speeds up), and the time scale is `s = bpm / T`. Every time of the track (downbeats, windows, duration) is multiplied by `s` in the mix.
- **Alignment:** the bass swap starts with A's exit downbeat and B's entry downbeat on the same sample. Both run at T, so their bars match from there, as far as each track's own grid is steady.
- **Remaining drift:** `max over k = 0..L of |s_A·(dbA[x+k] − dbA[x]) − s_B·(dbB[e+k] − dbB[e])|` in ms, where x is the exit bar and e the entry bar (1-based, as indices into the downbeats). It's reported per junction. On evenly spaced grids it is 0.
- *Alternative:* librosa's phase vocoder. Rejected by the user in favour of Rubber Band, because it smears transients. Resampling (pitch moves) was also rejected.

### Chain mix

For chain `t1 → … → tk` at tempo T:
- each track is loaded, stretched by `pyrubberband.time_stretch(y, sr, rate=T/bpm)` and gained
- the junction loop is as before, on stretched times:

```
mix = t1[0 : x_1]
for i in 1..k-1:
    L_i   = junction swap length (bars); span from A's stretched downbeats
    mix  += bass_swap_blend(t_i[x_i : x_i+span], t_{i+1}[e_{i+1} : e_{i+1}+span], half-span)
    end   = x_{i+1} if i+1 < k else end_of(t_{i+1})
    mix  += t_{i+1}[e_{i+1}+span : end]
```

Here `x_i` is tᵢ's exit downbeat and `e_i` its entry downbeat, both after stretching. `bass_swap_blend` reuses `split_low` / `gain_curves`. At most two stretched tracks are held at once.

**Loudness:** gains turn every track down to the quietest track's LUFS, then the whole mix is scaled to `peak_dbfs: -1.0`. Stretching keeps loudness, so LUFS from the feature cache still applies.

### Runs and outputs

```
src/experiments/playlist_islands/outputs/
  tracks/<track_id>_vocal_lane.png           # once per invocation
  stretch_3pct/  matrix.png  pairs.csv  summary.md  island_<n>.wav ...
  stretch_6pct/  matrix.png  pairs.csv  summary.md  island_<n>.wav ...
```

The folder name is `stretch_{100·limit:g}pct`. The first version's `drift_*` and `swap_*` outputs are deleted at the re-run.

**Heatmap:** rows are A and columns are B, ordered by island and then BPM, with islands outlined.
- Valid cells are coloured by score (darker = better) and show the score plus the swap bars.
- Invalid cells are grey with reason letters: `t` tempo, `e` A has no exit, `n` B has no entry, `g` grid drift.
- `~` marks a near-miss, and the diagonal is blank.

## Risks / Trade-offs

- [`rubberband` is a system binary outside uv] → Task 10.1 checks it first. If it's missing, the run stops with an install hint rather than falling back to another stretch method.
- [Stretch artifacts grow with the ratio; above about 4% Rubber Band can soften transients] → That's why there's a 3% run next to the 6% run, so the two can be compared by ear.
- [Strict windows leave few valid pairs: only about 5 of 15 tracks have an 8-bar exit window, and some tracks have no entry or exit at all] → Swap length fits the room (down to 4 bars), and tracks without an entry or exit can still open or close a chain. Window thresholds stay tunable (`windows.*`).
- [Remaining drift from tempo wobble inside a track, common on older live-played material] → It's reported per junction. A large value points at a grid problem, not the stretch.
- [BPM estimates are unreliable (median `bpm_confidence` ≈ 0.41)] → ½×/2× near-misses are listed, and the two limits show how sensitive the islands are.
- [Key confidence is often low, so the key term is near 0.5] → Accepted (production definition). The CSV shows every term.
- [Loudness: turning down to the quietest track may leave a quiet mix] → Gains and peak scaling are reported.
- [An island bigger than `max_island_tracks`] → Reported, with no chain.

## Migration Plan

None. Sandbox only. To remove it, delete `src/experiments/playlist_islands/`, its tests, and the `pyrubberband` line. Cached stems are shared with `vocal_free_windows`.
