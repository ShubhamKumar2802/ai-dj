# Tasks

## 1. Scaffold and config

- [x] 1.1 Create `src/experiments/playlist_fallback/` and `tests/experiments/playlist_fallback/`, with `config.py` subclassing `ExperimentConfig` and adding `transitions` and `chain_search`, and `config.yaml` with the strict-rules lines as a comment, and verify tests cover required keys, unknown keys, a negative penalty, and `max_per_chain` of null and 0

## 2. Entry and exit windows

- [x] 2.1 Add `entry_rules.py` with the trim and short intro passes and the running-swap exit check, and verify tests cover the spec's trimmed, too-short-after-trimming, full-window-preferred, short intro and short-entry-swap scenarios
- [x] 2.2 Verify a test shows that with both rules off, `apply_rules` gives the same windows as `playlist_islands.track_rules` on hand-built tracks

## 3. Transition choice and scoring

- [x] 3.1 Add `schema.py` and `pairs.py` with the choice table, swap length, cut score and penalty, energy over `min_swap` bars and recorded drift, and verify tests cover each row with each switch on and off
- [x] 3.2 Verify a test shows that with all switches off, `evaluate_all` gives the same validity, reasons and scores as `playlist_islands.pairs.evaluate_all` on hand-built tracks

## 4. Chain search

- [x] 4.1 Add `search.py` with the cut count in the state, and verify tests cover the limit-reached and no-limit scenarios, and that a matrix with no cuts gives the same chain as `playlist_islands.islands.best_chain`
- [x] 4.2 Add tempo ranges and the island scope to `search.py`, and verify tests cover a 28-track island with small ranges, one range too large, island scope too large, and agreement between scopes on randomised small matrices

## 5. Rendering

- [x] 5.1 Add `chain_render.py` with `JunctionPlan` and the cut path, and verify tests cover the cut mix length, an A-to-B join on one sample, a chain mixing cuts and swaps, and that an all-swap chain gives the same samples as `playlist_islands.chain_mix.render_chain`, using a fake stretch and load

## 6. Reports and CLI

- [x] 6.1 Add `report.py` with the `transition` column, entry types, cut junctions and settings block, and verify tests cover a cut pair row, a cut junction with no drift, and settings on record
- [x] 6.2 Add `run_experiment.py`, and verify a test with fake analysis and render covers two limits, two folders, one analysis call, and a cut junction

## 7. Integration

- [x] 7.1 Run `uv run --group experiments pytest tests/experiments/playlist_fallback tests/experiments/playlist_islands` and `uv run ruff check .`, and verify both pass with the `playlist_islands` tests unchanged
- [x] 7.2 Render one `playlist_islands` gold mix twice into a scratch folder, and verify Rubber Band gives identical samples both times
- [x] 7.3 Run the sister on the gold set with every switch off and `chain_search: island`, and verify both mixes' samples and the shared `pairs.csv` columns match `src/experiments/playlist_islands/outputs/stretch_3pct/` and `stretch_6pct/`
- [x] 7.4 Run the sister with the shipped settings at 3% and 6% on gold, remix and party sets, into `src/experiments/playlist_fallback/outputs/<set>/`, and verify the party run gets a chain for its largest island, no track is separated again, and every mix peaks at −1 dBFS
- [x] 7.5 Run the same sets again with `max_per_chain: null`, into `src/experiments/playlist_fallback/outputs/<set>-unlimited-cuts/`, and verify each summary records the setting and no chain has fewer tracks than its 7.4 counterpart
- [x] 7.6 Verify `git status --short src/experiments/playlist_islands tests/experiments/playlist_islands` shows nothing, and the modification times of files under `src/experiments/playlist_islands/outputs/` are unchanged
- [ ] 7.7 Listen to the 7.4 and 7.5 mixes for cuts, short-intro swaps and clipped lyrics, then add the verdict and any penalty or limit change to a `## Findings` section in `design.md` (needs the user)

## Workflow follow-up

- Archive this change after the listening check. It doesn't depend on `playlist-island-pairing` being archived.
