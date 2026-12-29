# Design

## Context

See proposal.md (Why). The current state that shapes the approach:

- **`playlist_islands` is committed and still being judged.** Its pure modules hard-code the strict rules: `analysis.analyse_track` calls `track_rules.entry_window` directly, `pairs.swap_bars` returns `None` for a short entry, and `chain_mix.render_chain` always bass-swaps.
- **Why tracks have no entry today** (28 cases across gold, remix and party sets, from cached stems):
  - 7 have a clean intro but lock late
  - 7 have only 2–3 clean bars
  - 14 have vocals in their first bars
- **Search:** `islands.best_chain` builds a list of all `2^k` subsets before looking at any edge, so 28 tracks needs about 10 GB for that list alone.
- **Simulation** (cached analysis, nothing rendered): longest chain goes from 8/8, 8/9 and 4/4 tracks (gold, remix and party at 3%/6%) to 8/10, 10/11 and 4/6. It allowed every drift failure and had no cut limit, so the shipped limit will give shorter chains. The largest tempo range is 15 tracks.

## Goals / Non-Goals

**Goals:**
- Not one edit under `src/experiments/playlist_islands/` or `tests/experiments/playlist_islands/`.
- Every new behaviour can be switched off on its own, in config.
- With everything off, output audio matches `playlist_islands` sample for sample, and that's checked rather than assumed.
- Cuts stay a cost inside pair scoring, following the project's rule that a transition tier is a cost.

**Non-Goals:**
- Loosening exit windows. Tracks with no exit still can't sit mid-chain, and this is the next limit.
- Dropping the tempo filter for cuts, or tempo changes inside a chain.
- A lead-in before bar 1 on cuts. Listening decides whether it's needed.
- Moving shared code into a common package. That would mean editing `playlist_islands`.
- Warping bars inside a swap to remove remaining drift. Drift comes from tempo changes inside a track, not from the BPM gap between tracks (it doesn't track stretch across 222 pairs), so beat-sync and closer BPMs can't remove it. Warping would be its own change.

## Decisions

### A sister that imports, rather than a fork or a change in place

`playlist_fallback` imports from `playlist_islands`, the way `playlist_islands` imports from `vocal_free_windows`. The dependency runs one way only.

*Alternatives:* changing `playlist_islands` behind switches is what the user ruled out. A full copy would let the two drift and repeat about 1,000 lines. The trade-off is that a later edit to `playlist_islands` can affect the sister, and the all-off check would catch that.

### What is reused and what is new

| Reused unchanged from `playlist_islands` | New in `playlist_fallback` |
|---|---|
| `config.ExperimentConfig` (subclassed) | `config.py`, `config.yaml`: adds `transitions`, `chain_search`; own loader |
| `analysis.analyse_tracks` | `entry_rules.py`: entry and exit windows, applied to the analysed records |
| `schema` records and reason strings | `schema.py`: `FallbackPair(PairResult)` adds `transition`, `cut_entry_bar` |
| `pairs`: `stretch`, `grid_drift_ms`, `relative_energy`, `energy_term`, `weighted_score`, `near_miss` | `pairs.py`: transition choice, swap length, score, matrix |
| `islands`: `Island`, `find_islands` | `search.py`: chain search with the cut limit and tempo ranges |
| `chain_mix`: `bass_swap_blend`, `rubberband_stretch`, `turn_down_gains_db`; `tempo` | `chain_render.py`: junction loop with `JunctionPlan` |
| `heatmap.draw_matrix` | `report.py`: CSV and summary with transitions |
| `report`: `RunReport`, `MixInfo`, `pct` | `run_experiment.py`: CLI |

Two small private helpers (`chain_mix._span`, `report._mmss`) are copied, since making them public would edit `playlist_islands`. The summary is adapted from its `render_summary` for the same reason.

The heatmap is reused as it is, so a cut cell reads `0b`. The summary explains this. A separate heatmap isn't worth about 80 copied lines.

### Config shape

```yaml
transitions:
  trim_entry_to_grid_lock: true
  short_intro_entry: true
  cut:
    when_no_entry: true
    when_grid_drift: false
    penalty: 0.25        # added to a cut's score
    max_per_chain: 2     # null = unlimited
chain_search: tempo_ranges   # or island
```

To go back to the strict rules, set the four switches to `false` and `chain_search: island`. `config.yaml` carries that as a comment. The rest of the file is the same as `playlist_islands`, except `outputs_dir: src/experiments/playlist_fallback/outputs`. `max_island_tracks` limits each range under `tempo_ranges`.

*Alternative:* a single `mode` flag can't try the rules separately, and listening needs that.

### Entry and exit (`entry_rules.py`, pure)

`analyse_tracks` runs unchanged, including its strict windows. `apply_rules(track, cfg)` then returns a copy with `entry_window` and `exit_window` recomputed from `track.windows`, `downbeats` and `grid_lock_bar`.

Entry scans in two passes, full windows first, so a short intro never replaces a real window:
1. Windows at least `min_swap` long, trimmed to the lock bar when on.
2. If none and short intro is on: windows at least `min_swap / 2` long, under the same rules.

Trimming sets `first_bar` to the lock bar and `start_s` to that downbeat. It applies only to entries, because exits start after bar 32.

The exit rule becomes `first_bar > max(entry.last_bar, entry.first_bar + min_swap - 1)`. For a full window, the first term always wins, which keeps the all-off case the same. A short entry needs it: bars 31–32 with a 4-bar swap runs through bar 34.

Short entries use exactly `min_swap`, and longer windows keep the strict fit. Applying the midpoint rule to every window would turn an 8-bar window into a 16-bar swap and change existing pairs.

### Transition choice (`pairs.py`, pure)

```
no exit in A or tempo fails       -> invalid
swap exists and drift is ok       -> bass swap
swap exists, drift over limit     -> cut if when_grid_drift, else invalid
no entry in B                     -> cut if when_no_entry, else invalid
```

Swap length: `room = min(exit.length, max(entry.length, min_swap), bars_left)`. Cut pairs store `swap_bars = 0`, which makes the swap term 1 from the existing formula. The energy term uses `min_swap` bars, so it stays comparable with a 4-bar swap.

Penalty: the swap term alone separates a cut from a 4-bar swap by only 0.075, so the search would barely prefer swaps. 0.25 is a starting value to tune by ear.

### Cut limit and tempo ranges (`search.py`, pure)

Selection still prefers the longest chain, so a penalty can't stop a cut that adds a track. `max_per_chain` is a hard cap for that reason. To stay exact, the state becomes `(subset, last, cuts)`. With no cuts in the matrix there is one cuts value, which is the same search as `playlist_islands`.

A chain's spread must fit the limit, so every chain lies inside one maximal range: sort by BPM, and from each track take all faster tracks within the limit. Ranges contained in another are dropped. Each range is reduced to tracks with a valid pair inside it, and the size guard applies to what's left. The best chain across ranges uses the same order: most tracks, lowest score, input order.

*Alternatives:* dropping tracks with no valid pairs isn't enough once cuts make pairs dense. A sparse search still explodes on dense matrices. A beam search gives up exactness, and belongs to production `path_search`.

### Rendering (`chain_render.py`)

`render_chain` takes `plans: list[JunctionPlan]` (`transition`, `swap_bars`, `entry_bar`), because the entry bar now depends on the pair. A cut appends nothing at the junction: the part up to `exit_i` ends and the next track continues from its entry sample. The bass swap goes through the reused `bass_swap_blend`, which keeps all-off audio identical. `Junction.drift_ms` is `None` for a cut.

## Risks / Trade-offs

- [A cut bluntly stops A's tail and can sound abrupt] → A stops at the start of its vocal-free window, and listening decides penalty and limit.
- [A lyric starting just before bar 1 gets clipped] → Listening check. A lead-in is a later change.
- [Cut after a drift failure lands on a badly placed downbeat, since a wrong grid also misplaces the exit] → Off in the shipped config. It has its own switch, and the junction is named in the summary.
- [A vocal entering at a swap's midpoint sounds crowded over A's fading backing] → Short intro has its own switch. A's window still rules out two vocals.
- [Vocal charts mark the strict exit, because they're drawn inside `analyse_tracks`] → This differs only when a short entry blocks that exit, and the summary table states the actual exit.
- [Shipped defaults are guesses: penalty 0.25, limit 2] → Both are config, and each run records them. An extra unlimited run lets the limit be judged by ear.
- [An edit to `playlist_islands` later changes this sister] → The all-off check in tasks catches that when re-run.
- [The sample-identical check fails from Rubber Band, not logic] → Task 7.2 first renders the same `playlist_islands` mix twice.

## Migration Plan

None. Sandbox only. To remove it, delete `src/experiments/playlist_fallback/` and its tests. Cached stems are shared with `playlist_islands` and `vocal_free_windows`.
