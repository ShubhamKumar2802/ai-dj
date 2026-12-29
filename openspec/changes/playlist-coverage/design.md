# Design

## Context

See proposal.md (Why) for the measurements. The current code that shapes the approach:

- **Search:** `playlist_fallback.search.chain_islands` keeps one chain per island. In `tempo_ranges` mode it takes the best chain across the island's overlapping tempo ranges, and skips any range over `max_island_tracks` (16). `best_chain` is an exact dynamic program over (subset, last track, cuts).
- **Windows:** `TrackAnalysis` holds windows at one threshold, plus the entry and exit picked from them by `entry_rules.apply_rules`. Per-bar vocal levels are not stored. They come from the cached stem through `vocal_free_windows.levels.bar_levels`, which is cheap.
- **Rendering:** `chain_render.render_mix` takes tracks, tempos and junction plans. A bridge starts at `bridge_start_bar(a)`, which is A's exit window if it has one, otherwise just before its end. The last track always plays to its end. Gains and peak scaling are computed once over the whole mix.
- **Map:** `transition_map.draw_transition_map` draws rows from placements and junctions, with windows taken from the tracks.

## Goals / Non-Goals

**Goals:**
- **Fallback untouched:** no edit to `playlist_fallback`, `playlist_islands` or `vocal_free_windows`. The new package only imports from them.
- **All-off parity:** each switch is independent, and with all of them off the mixes match `playlist_fallback` sample for sample.
- **Pure planning:** every planning step stays pure and testable without audio. Only analysis and rendering touch audio.

**Non-Goals:**
- **Optimal coverage:** removing the best chain and searching again is greedy. A set of chains with more tracks overall can exist.
- **Changing chains for the bridge:** chain order and the choice of closers still ignore the bridge, as in `playlist_fallback`.
- **New transition types.**

## Decisions

### Package layout

`src/experiments/playlist_coverage/`:

| Module | Role | Audio? |
|---|---|---|
| `config.py` | `CoverageConfig(FallbackConfig)` plus a `coverage` section | no |
| `ladder.py` | Entry and exit per track down the threshold ladder, with each side's ladder step | no (takes levels) |
| `play_target.py` | Play time, retrying a late exit, where a chain end stops | no |
| `half_time.py` | Half-time view of a track's bars, downbeats, energy and levels | no |
| `analysis.py` | `playlist_islands` analysis, plus levels from the stem cache, the ladder and half-time | yes |
| `pairs.py` | `playlist_fallback.evaluate_pair` plus the vocal term | no |
| `search.py` | Repeated chain search and the beam search | no |
| `render.py` | Calls `playlist_fallback.render_mix`, then applies the final echo-out | yes |
| `transition_map.py` | Reuses `playlist_fallback.map_layout`, plus the relaxed shade, the outro marker and sparser ticks | no |
| `report.py` | Summary with settings, chains, relaxed windows, flags and dropped tracks, plus `pairs.csv` with the extra columns | no |
| `run_experiment.py` | Same command-line interface as `playlist_fallback` | — |

### Config

```yaml
coverage:
  threshold_ladder_db: [12, 10, 8]  # first must equal windows.threshold_db; strictly decreasing
  vocal_weight: 0.3
  chains:
    further: true
    min_tracks: 3
  search:
    beam_width: 5000               # null: skip large ranges, as before
                                   # (the exact limit stays max_island_tracks, 16)
  play_target_s: 120               # null: no target
  half_time_above_bpm: null        # e.g. 160
```

The all-off config is `[12]`, `further: false`, `beam_width: null`, `play_target_s: null` and `half_time_above_bpm: null`. The config file names the all-off values in a comment. Validation: the ladder's first step must equal `windows.threshold_db`, `min_tracks` must be at least 2, and the beam width must be at least 1.

### Threshold ladder

`ladder.py` takes a track's per-bar levels and bar times, its downbeats and its grid lock bar.
- **Entry:** for each threshold in turn, find windows with `vocal_free_windows.find_windows` and the entry with `playlist_fallback.entry_rules.entry_window`, under the same switches. Take the first threshold that gives one.
- **Exit:** found the same way with `exit_window`, given the chosen entry. Each side records its ladder index (0 is the first threshold).
- **Late exit retry (play target set):** if the exit's play time is over the target, try each threshold for an exit within the target, and take the first. If none fits, keep the original exit and mark the track as over the target.
- **Map windows:** the track's `windows` become the first threshold's windows plus any relaxed window actually used, so the map can tell them apart.

The levels are computed once per track, about 0.3 s each with cached stems.

*Alternative considered:* lowering the global threshold. Rejected because it moves windows in tracks that already work. In simulation, gold drops from 14 to 13 tracks between 12 and 9 dB.

### Vocal term

`vocal_term = max(exit_step(A), entry_step(B)) / (len(ladder) - 1)`. It is 0 when the ladder has one step. A valid pair's score becomes `fallback_score + vocal_weight * vocal_term`, and `pairs.csv` gets `vocal_term`, `a_exit_db` and `b_entry_db` columns.

Because the term is added after `weighted_score`, `playlist_islands`' check that the key weight is the largest stays as it is. The term can't push a pair from valid to invalid, so it's a soft cost, in line with the project rule that these scores are never hard gates.

### Several chains per island

`search.py`:

```
chains = []
remaining = island.tracks
loop:
  found = best over tempo ranges of `remaining` (exact, or beam over the limit)
  if found is None: stop
  if chains and len(found) < min_tracks: stop
  chains.append(found); remaining -= found
```

- **Each chain records:** its island number, the order it was found in, its tempo, score and tracks, and whether the beam search found it.
- **Mix order:** sort by `(tempo, island number, order found)`.
- **Off:** with `further: false` the loop stops after the first chain, which is exactly `playlist_fallback`'s `_best_in_ranges`. With `beam_width: null`, ranges over the limit are skipped with the same reason text.
- **Searching again on the remaining tracks** works because islands are only a grouping. The remaining tracks of an island are searched as a smaller group, and tempo ranges are worked out again from them.

*Alternative considered:* taking one chain per tempo range. Rejected because the ranges overlap, so a track would land in several chains.

### Beam search

The same layered search as `best_chain`: by chain length, with the same validity, stretch-span and cut checks. After each layer it keeps the `beam_width` best states, ordered by `(score, path)`. The final pick is the same: the longest chain, then the lowest score, then the earliest in input order. When every layer fits within the width, the result equals the exact search; a test checks that on small groups.

*Alternatives considered:* raising the exact limit to about 20 tracks (around 20 million states in Python, minutes per range and still capped), and an integer-programming solver (a new dependency).

### Play target

`play_target.py`, all pure and in each track's own time:

- **`play_s(track, entry_bar, exit_bar)`:** `downbeats[exit - 1] - downbeats[entry - 1]`, where entry is bar 1 if the track opens the mix or a chain.
- **Chain end:** for the last track of every chain except the mix's last, the target downbeat is the last downbeat that keeps `play_s` within the target. If the track's exit window starts later than that, or it has none, the run gives `render_mix` a copy of the track whose `exit_window` starts at the target downbeat. `bridge_start_bar` then picks it up, with no change to the renderer.
- **Mix's last track:** `render.py` calls `render_mix` as usual, then finds where the final track crosses its target downbeat in the mix from its placement. It runs `playlist_fallback.bridges.echo_out` from there with the configured fade and tail, drops everything after, and peak-scales the mix again. The final placement's end moves, and an outro junction is added for the map and summary.

With no target, none of this runs, which keeps parity.

*Alternative considered:* an outro hook inside `render_mix`. Rejected because it would mean editing `playlist_fallback`.

### Half-time

For a track above the limit:
- **Tempo and downbeats:** BPM halves, and downbeats become `downbeats[0::2]`.
- **Bars:** each merged bar spans two original bars. Its level comes from `bar_levels` over the merged bar times, and its energy is the power mean of the two bars' LUFS.
- **Analysis on the merged bars:** grid lock comes from `grid_lock_bar` on the new downbeats at the new BPM, then the ladder runs as usual.

Rendering needs nothing new, because `render_mix` stretches by `rate(track.bpm, tempo)` and cuts on the downbeats.

### Dropped-track reasons

These are checked in the spec's order, from the final windows and pairs:
- **No windows:** no entry and no exit.
- **One side only:** an entry or an exit, but not both.
- **Tempo too far:** every pair failed on tempo.
- **No valid pair:** some pairs pass on tempo, but none is valid.
- **Pairs but no chain:** none of the above, but the track isn't in a kept chain.

## Risks / Trade-offs

- **[More bridges]:** the echo-out is the weakest transition, and more chains mean more of it. → The minimum chain length of 3 limits this, and the bridge count goes in the summary for the listening check.
- **[A relaxed window still has audible singing at 8 dB]:** → The vocal cost, the map shade and the threshold for each window in the summary make these easy to find.
- **[The beam search can miss the best chain in a large range]:** → It's reported for each chain, and a test checks it equals the exact search where both run.
- **[The greedy chain search can lower total coverage]:** a first chain that takes a key connecting track can break up the rest. → Acceptable for an experiment. The dropped-track report shows tracks with pairs but no chain.
- **[Half-time phase]:** `downbeats[0::2]` can choose the wrong half-bar. → The switch is off by default, the summary marks half-time tracks, and it's checked by ear.
- **[Echo-out over vocals at the target]:** a chain end can now fade out mid-vocal. → This is a common DJ move and goes in the listening check. With no target, the earlier behaviour returns.
- **[Mixes get longer as coverage grows]:** → The play target offsets this. The summary gives the mix length and the play time of each track.

## Migration Plan

1. Build `playlist_coverage` and its tests. Nothing in other experiments changes.
2. Parity: run the hybrid set with everything off, and compare with `playlist_fallback/outputs/v2/hybrid-set` sample for sample. Also compare the shared `pairs.csv` columns.
3. Run the shipped config on the hybrid set at 3% and 6% into `playlist_coverage/outputs/hybrid-set/`. Also run gold-set and party-gold, for comparison with v2.
4. Rollback is config: the all-off values above.

## Open Questions

- **Vocal weight:** whether 0.3 is right only shows up in listening. It's a config value.
- **Play target:** whether 2:00 should be shorter once the mix sounds right. It's a config value.

## Findings

Checked on 2026-11-05.

**All-off parity:** on the hybrid set at 3% and 6%, both `mix.wav` files match `playlist_fallback/outputs/v2/hybrid-set` sample for sample. All 1722 `pairs.csv` rows match on the 19 shared columns.

**Shipped config against v2**, tracks in the mix and mix length:

| Set | Stretch | v2 | playlist_coverage | Bridges |
|---|---|---|---|---|
| gold-set (15) | 3% | 11, 17:37 | **14**, 21:56 | 1 |
| gold-set | 6% | 14, 21:59 | 14, 21:49 | 0 |
| hybrid-set (42) | 3% | 17, 36:51 | **39**, 75:23 | 6 |
| hybrid-set | 6% | 15, 29:16 | **36**, 69:59 | 3 |
| party-gold (30) | 3% | 10, 27:29 | **26**, 54:00 | 5 |
| party-gold | 6% | 8, 19:29 | **25**, 54:45 | 3 |

- **Tracks that came back:** most tracks that sing throughout are now in the mix, as chain openers and closers. More chains give more such slots, and chain ends need only one window. On the hybrid set at 3%, only 3 tracks are still dropped: 2 with no windows, and 1 (Move Your Body Now) with pairs but in no kept chain.
- **The 6% party set has more tracks than 3% again:** 25 against 8 in v2, because further chains recover the tempo groups that one chain per island dropped.
- **Mix length grows with coverage:** about 1:55 per track on average, against the 2:00 target. 9–10 middle tracks per large set are still over the target and flagged. The play target shortens chain ends (6 bridges and every final track stop there on the hybrid set), but it doesn't make a hook-cut megamix. Shorter plays need a lower target or a different exit approach.
- **Beam search:** used once, for the 19-track 130–144 BPM range on the hybrid set at 6%.
- **Relaxed windows:** used as expected, by Bhagam Bhag, Heyy Babyy, Khwab Dekhe, Move Your Body Now, Race Saanson Ki, Ucha Lamba Kad, Vacancy, Wo Ajnabee and Where's the Party Tonight.
- **No re-separation:** no track was separated again, and every mix peaks at −1.00 dBFS.
- **Map fixes:** relaxed windows are drawn as a yellow strip along the row's foot, because the swap's fill covers them. When the final echo-out's label and the last swap's label would share the last row, they become one label.
