# Tasks

## 1. Setup

- [x] 1.1 Create `src/experiments/playlist_islands/` (with `__init__.py`) and `tests/experiments/playlist_islands/` (with `__init__.py` and a `conftest.py` that skips the folder when `matplotlib` is missing, as in `vocal_free_windows`). Verify `uv run --group experiments pytest tests/experiments/playlist_islands` collects with no errors

## 2. Config

- [x] 2.1 Write `config.yaml`:
  - `tracks_dir: music/gold-set` (with `tracks` as the alternative)
  - `separator` and `windows` with the same values as `vocal_free_windows`, so stems are shared
  - `exit_after_bar: 32`, `bass_swap_bars: 16`, `crossover_hz: 200`
  - `drift_limits_ms: [150, 300]`
  - `score`: weights key 0.5 / intro 0.3 / energy 0.2, `intro_target_bars: 8`, `energy_full_cost_db: 6.0`, `near_miss_factor: 2`
  - `max_island_tracks: 12`, `peak_dbfs: -1.0`, `outputs_dir`

  Implement `config.py`, reusing `vocal_free_windows`' `SeparatorConfig` / `WindowsConfig`, with every field required and unknown keys rejected. Verify with tests:
  - the committed config loads
  - an unknown key raises
  - both `tracks_dir` and `tracks`, or neither, raises naming both (spec "Both or neither given")
  - an odd `bass_swap_bars` raises
  - `exit_after_bar < bass_swap_bars` raises
  - a key weight that isn't the largest raises
  - track discovery lists every audio file in a folder in sorted order

## 3. Pair scoring (pure)

- [x] 3.1 Implement the `TrackAnalysis` record and `pairs.py`: drift, the drift and exit filters with all reasons recorded, the intro term from intro bars, the energy term from relative energy, the key term through `edge_builder.cost.key_cost`, the weighted score, and near-miss flags. Verify with tests on hand-built records (no audio) for the spec scenarios:
  - "Pair count" (210 for 15 tracks, no self pairs)
  - "Liked pair across two limits" (~287 ms: invalid at 150, valid at 300)
  - "No exit window"
  - "Exit too close to the end"
  - "Fails both"
  - "Perfect pair" (score 0)
  - "Key outweighs intro"
  - "Just over"
  - "Half tempo"
- [x] 3.2 Implement the per-track exit and intro rules as pure functions over windows and downbeats (used by analysis). Verify with tests for spec "Sung opening" (intro 0), "Instrumental intro" (intro 8), the exit picked as the first window starting after bar 32, and the "bass swap does not fit" reason

## 4. Islands and best chain (pure)

- [x] 4.1 Implement `islands.py`: undirected links (drift filter passes in either direction), connected components in input order, and singletons. Verify with tests for spec "Linked through a neighbour", and that every track lands in exactly one island
- [x] 4.2 Implement the best-chain DP over `(subset, last)` with the `(length, −score, input-order path)` preference and the `max_island_tracks` guard. Verify with tests for spec scenarios:
  - "Full chain exists"
  - "Only a sub-chain is valid" (reports the left-out track)
  - "Track without an exit window" (only ever last)
  - "Island too large"
  - an island with no valid pair (no chain, with a reason)
  - a brute-force cross-check over all permutations on a random 6-track island giving the same chain

## 5. Analysis (audio, cached)

- [x] 5.1 Implement `analysis.py`: cached features → `TrackAnalysis` (BPM, downbeats, key and confidence, LUFS, relative energy, duration), the cached stem via `vocal_free_windows.stem_cache` + `separation`, levels, windows, exit and intro via 3.2, and the vocal chart PNG via `vocal_free_windows.plot`. A track that raises is excluded with its reason. Verify with a test that injects a fake feature loader and a fake separator (no audio, no demucs): one failing track is excluded with its reason and the rest are analysed (spec "One track fails"), and with a real-track check that Subha Hone Na De reuses its cached stem with no separation (spec "Stem already cached")

## 6. Chain mix

- [x] 6.1 Implement `chain_mix.py`: the loop from design.md using `split_low` / `gain_curves` from `vocal_free_windows.bass_swap`, per-track turn-down gains to the quietest LUFS, and final peak scaling to `peak_dbfs`. Verify with tests on synthetic PCM:
  - the spec "Three-track mix length" arithmetic (scaled down)
  - spec "Gains" (−4.4 / −2.5 / 0.0 dB)
  - spec "Peak" (−1 dBFS within 0.01 dB)
  - in a 3-track chain, the middle track's incoming swap ends before its outgoing swap starts (spec "Swap ends before the next exit")
  - a 2-track chain gives the same length as `vocal_free_windows`' bass-swap output for the same exit and entry

## 7. Heatmap and report

- [x] 7.1 Implement `heatmap.py` as design.md describes: island-then-BPM ordering, score colours, `d`/`e`/`de` reason letters, `~` near-misses, blank diagonal. Verify with a smoke test that a synthetic 5-track run writes a PNG, and by viewing a real one by eye
- [x] 7.2 Implement `report.py`: `pairs.csv` with the columns in the spec, and `summary.md` with filter counts, islands, each chain in order with pair scores, left-out tracks and the mix path, singletons, too-large islands, near-misses, and the per-track gains and final peak scaling. Verify with tests: a 15-track synthetic run gives 210 CSV rows (spec "CSV rows"), and the summary renders a chain, a singleton, a sub-chain with a left-out track, and a near-miss

## 8. Runner and live run

- [x] 8.1 Implement `run_experiment.py` following the existing experiments' CLI pattern (`sys.path[0]` set to `src/`, change directory to the repo root, `--config`): analyse once, then for each drift limit: pairs → islands → chains → mixes → heatmap → CSV → summary, into `drift_<limit>ms/`. Document the run command in the module docstring. Verify `--help` works without separation running, and with a test using fakes that two limits write two run folders and analysis runs once (spec "Two limits")
- [x] 8.2 Live run on `music/gold-set/`: `uv run --group experiments python src/experiments/playlist_islands/run_experiment.py`. Verify:
  - `outputs/tracks/` has 15 vocal charts
  - `drift_150ms/` and `drift_300ms/` each have `matrix.png`, `pairs.csv` (210 rows), `summary.md` and one `island_<n>.wav` per island with a chain
  - the 300 ms run puts Subha Hone Na De and Lat Lag Gayee on one island
  - a re-run separates nothing

  View both heatmaps by eye
- [x] 8.3 Check sandbox isolation: verify `grep -rn "playlist_islands" src --include='*.py'` finds nothing outside the experiment itself, then run `uv run ruff check .` and `uv run --group experiments pytest tests/experiments/playlist_islands tests/experiments/vocal_free_windows` and verify both pass

## 9. First-version listening (superseded)

- First version: fixed 16-bar swap, B entered at bar 1, drift filter at 150 / 300 ms, plus 8- and 12-bar variant runs. The user's notes on it (B's opening can be sung; A's vocal came back mid-swap; real DJs beat-sync) drove the revision in groups 10–11. They are recorded in design.md's Context.

## 10. Revision: vocal-safe windows, fitted swap, beat-sync

- [x] 10.1 Add `pyrubberband` to the `experiments` group with `uv add --group experiments pyrubberband`. Check the `rubberband` command-line tool is installed (`brew install rubberband` is a step the user runs). Verify `uv run --group experiments python -c "import pyrubberband"` succeeds and `rubberband --version` prints a version
- [x] 10.2 Update `config.yaml` / `config.py`:
  - `swap_bars_options: [16, 8, 4]` (non-empty, descending, even), replacing `bass_swap_bars`
  - `max_stretches: [0.03, 0.06]` (each between 0 and 1), replacing `drift_limits_ms`
  - score weights `{key: 0.5, swap: 0.3, energy: 0.2}`, with `intro_target_bars` removed
  - drop the `exit_after_bar ≥ bass_swap_bars` check (now guaranteed by the window rules)

  Verify with config tests: the committed config loads; an unsorted, odd or empty option list is rejected; a stretch outside (0, 1) is rejected; the key-largest and tracks-xor checks still hold
- [x] 10.3 Rewrite `track_rules.py` for entry and exit windows as design.md describes, and store entry/exit windows and reasons on `TrackAnalysis`. Verify with tests for spec scenarios "Sung opening", "Instrumental intro", "No early window", "Short gap skipped" and "No exit window", plus an exit that must start after the entry window ends
- [x] 10.4 Rewrite `pairs.py`: stretch, the tempo filter, the window filters, swap length, the swap term in place of intro, energy over the swap, and near-misses on stretch. Verify with tests for spec scenarios "Close tempos", "Across two limits", "B sings from its first bar to bar 40", "Fails three", "Short entry window", "Room for the longest", "Perfect pair", "Key outweighs swap length", "Louder exit than entry", "Just over", "Half tempo" and "Pair count"
- [x] 10.5 Update `islands.py`: tempo links, and the spread limit applied per subset in the chain search. Verify with tests for spec "Linked through a neighbour", "Full chain exists", "Only a sub-chain is valid", "Chain spread too wide" and "Island too large", plus the brute-force cross-check extended with the spread limit
- [x] 10.6 Add `tempo.py`: chain tempo, per-track rate and time scale, and remaining drift. Verify with tests for spec "Stretched times" (132 → 130 gives 101.54 s), "Already at tempo", "Steady grids" (0 ms), and a jittered grid giving a known drift
- [x] 10.7 Update `chain_mix.py`: stretch each track with an injectable stretch function (`pyrubberband.time_stretch` by default), scale its downbeats and duration, enter at the entry window, use per-junction swap lengths, and keep loudness and peak scaling. Verify with tests using an identity or synthetic stretch:
  - spec "Three-track mix length" (scaled down)
  - spec "Gains" and "Peak"
  - spec "Incoming swap finishes first"
  - a 2× synthetic stretch halves the stretched segment lengths

  Also a test, skipped when `rubberband` is missing, that `pyrubberband` on 2 s of synthetic audio at rate 1.03 returns about 2/1.03 s
- [x] 10.8 Update `analysis.py`, `report.py`, `heatmap.py` and `run_experiment.py`:
  - analysis stores entry and exit windows
  - CSV columns follow the spec
  - the summary shows chain tempo, per-junction swap bars, score and remaining drift
  - heatmap letters are `t` / `e` / `n`, and valid cells show swap bars
  - runs go per stretch limit into `stretch_<n>pct/`

  Verify with the updated report, heatmap and runner tests: 210 CSV rows; a summary with chain tempo and drift; a runner using fakes that writes `stretch_3pct/` and `stretch_6pct/` and analyses once (spec "Two limits")

## 11. Re-run

- [x] 11.1 Delete the first version's `outputs/drift_*/` and `outputs/swap_*/`, then run on `music/gold-set/`. Verify:
  - `outputs/tracks/` has 15 charts
  - `stretch_3pct/` and `stretch_6pct/` each have `matrix.png`, `pairs.csv` (210 rows), `summary.md`, and one mix per chain
  - every mix peaks at −1 dBFS
  - in each chain, every junction's swap lies inside both tracks' windows (checked from `pairs.csv` and the vocal charts)
  - a re-run separates nothing

  Then view both heatmaps by eye, and run `uv run ruff check .` and both experiments' tests
## 12. Grid guards (after the first beat-synced run)

- [x] 12.1 Add the `grid` config section (`lock_bars: 4`, `tolerance: 0.05`, `max_drift_ms: 50`) and the grid lock bar in `track_rules.py`. Apply it to entry and exit windows, and store `grid_lock_bar` on `TrackAnalysis`. Verify with tests for spec "Short opening bars" (lock at bar 5), "Steady from the start", "Window before the grid locks", and a never-locking grid giving no windows
- [x] 12.2 Add the grid drift filter to `pairs.py` (reason `grid drift`), a `grid_drift_ms` CSV column, a heatmap letter `g`, and the grid lock bar in the summary's track table. Verify with tests for spec "Broken grid at the entry", "Steady grids pass" and "Invalid pair row"
- [x] 12.3 Re-run on `music/gold-set/` and verify that every junction in both mixes reports at most 50 ms of remaining drift, both mixes peak at −1 dBFS, and the CSVs have 210 rows. View both heatmaps, and run `uv run ruff check .` and both experiments' tests

## 13. Listening check

- [ ] 13.1 Listen to the island mixes from both runs. Note whether vocals ever overlap or get cut, whether the beat-sync sounds locked (no flam), whether 6% stretch sounds worse than 3%, and whether short (4-bar) swaps sound rushed. Record findings in a new `## Findings` section at the end of design.md

## Workflow follow-up

- If the islands and chains hold up by ear, a follow-up change could bring vocal-free windows, beat-sync and the bass-swap strategy into production (`feature_extractor`/`cue_derivation`, `render/transition_renderer`).
- Archive this change with `/opsx:archive` once its tasks are done.
