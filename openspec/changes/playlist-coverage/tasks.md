# Tasks

## 1. Package and config

- [x] 1.1 Create `src/experiments/playlist_coverage/` and `tests/experiments/playlist_coverage/` with `__init__.py` and a `conftest.py`, and verify `uv run --group experiments pytest tests/experiments/playlist_coverage` collects with no errors
- [x] 1.2 Add `config.py` with `CoverageConfig(FallbackConfig)` and the `coverage` section, plus `config.yaml` with the shipped values, the `outputs_dir` under `playlist_coverage/outputs/` and a comment naming the all-off values. Verify tests cover: required keys, a ladder whose first step differs from `windows.threshold_db`, a ladder that doesn't strictly decrease, `min_tracks` below 2, a beam width below 1, and nulls accepted for beam, target and half-time

## 2. Threshold ladder and vocal term

- [x] 2.1 Add `ladder.py`: entry and exit down the ladder under the fallback rules, with each side's ladder index and the windows used. Verify tests with synthetic levels cover the spec's scenarios: missing exit opens at 8 dB, windows at the first threshold, never opens, and a one-step ladder giving exactly `entry_rules.apply_rules`' windows
- [x] 2.2 Add `pairs.py` wrapping `playlist_fallback.pairs.evaluate_pair` with the vocal term. Verify tests cover: exit at the last threshold (+0.3), no relaxed window (score equals fallback's), an invalid pair unchanged, and a one-step ladder giving term 0

## 3. Play target

- [x] 3.1 Add `play_target.py` with `play_s`, retrying a late exit, and the downbeat where a chain end stops. Verify tests cover: no target, earlier exit at 8 dB, no exit within the target (flagged), an early exit kept at a chain end, and the target downbeat being at or before the target time

## 4. Search

- [x] 4.1 Add the beam search, and verify tests show it equals `playlist_fallback.search.best_chain` on random small groups when the beam is wider than every layer, and that it still returns a valid chain with a beam width of 1
- [x] 4.2 Add the repeated chain search with the exact limit, the beam fallback and the chain records. Verify tests cover: a second chain in another tempo range, a short further chain dropped, further chains off matching `_best_in_ranges`, a range over the limit searched by beam, beam off skipping with fallback's reason text, and mix order by (tempo, island, order found)

## 5. Half-time

- [x] 5.1 Add `half_time.py`: merged bars, `downbeats[0::2]`, half BPM, power-mean energy and merged bar times for levels. Verify tests cover: the 172.3 → 86.15 BPM scenario, tracks at or below the limit unchanged, an unset limit, and an odd bar count

## 6. Analysis

- [x] 6.1 Add `analysis.py`: `playlist_islands` analysis, levels from the stem cache, half-time when set, then the ladder and play-target retry. A cache miss separates as in the other experiments and says so in the log. Verify tests with fake features and stems cover a relaxed exit and a half-time track, and verify on the hybrid set that all 42 tracks analyse with no separation

## 7. Render and map

- [x] 7.1 Add `render.py`: chain-end copies with the target exit passed to `playlist_fallback.render_mix`, then the final echo-out, re-peak and outro junction. Verify tests with fake load and stretch cover: final track at the target, chain end with an early exit, no target giving samples identical to `render_mix`, and the mix peaking at `peak_dbfs`
- [x] 7.2 Add `transition_map.py` with the relaxed shade, the outro marker and sparser time ticks. Verify tests cover the spec's transition-map scenarios (a row per track, times matching the mix, bridges between several chains, the final echo-out, axis labels on a long mix not overlapping) and the relaxed window's colour

## 8. Report and run

- [x] 8.1 Add `report.py`: settings, chains marked if found by beam search, bridge count, relaxed windows with their threshold, over-target flags with play time, play time per track, mix length, dropped tracks with reasons and the in-mix count. Also a `pairs.csv` with `vocal_term`, `a_exit_db` and `b_entry_db`. Verify tests cover each dropped-track reason, the beam-search mark, the relaxed listing, the over-target flag, and every setting on record
- [x] 8.2 Add `run_experiment.py` with the same interface as fallback, writing the five files per stretch folder and refusing to write into another set's folder. Verify tests with fake analysis and render cover the hybrid-set scenario and the folder rule. Also verify `uv run ruff check .` is clean and the full `playlist_fallback` and `playlist_islands` test suites still pass

## 9. Runs and checks

- [x] 9.1 Parity: run the hybrid set at 3% and 6% with every switch off and v2 settings, and verify each `mix.wav` matches `playlist_fallback/outputs/v2/hybrid-set` sample for sample and the shared `pairs.csv` columns match
- [x] 9.2 Run the shipped config on `hybrid-set`, `gold-set` and `party-gold` at 3% and 6%. Verify `git status` shows no change under `playlist_fallback` or `playlist_islands`, every mix peaks at −1.00 dBFS, and the logs show no separation
- [x] 9.3 Open every map and summary and verify they agree: transition times, relaxed shading, outro, flags and dropped-track reasons. Record tracks in the mix, mix length and bridge count against v2 in a `## Findings` section in `design.md`
- [ ] 9.4 Listen to the hybrid-set mixes for relaxed windows, bridges and chain-end echo-outs, and record the verdict in `## Findings` (needs the user)

## Workflow follow-up

- Archive `playlist-island-fallback-transitions` and then `playlist-fallback-low-voice-and-map` whenever their verdicts are recorded. This change doesn't depend on them.
- Archive this change after the listening verdict.
