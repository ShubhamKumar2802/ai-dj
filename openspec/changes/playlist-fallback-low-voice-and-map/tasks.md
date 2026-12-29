# Tasks

## 1. Config

- [x] 1.1 Add the `mix` section with a bridge type list to `config.py`, and set the shipped values in `config.yaml`, including the updated strict-rules comment, and verify tests cover required keys, an unknown bridge type, invalid bridge values, and the shipped threshold and cut values

## 2. Timeline and renderer

- [x] 2.1 Add `TrackPlacement`, mix times on `Junction` and `to_mix_time`, and verify tests cover the spec's stretched-track scenario
- [x] 2.2 Add `render_mix` with per-track tempos, whole-mix gains and recorded placements, with `render_chain` as its wrapper, and verify tests cover whole-mix loudness, recorded swap and cut times, and that all-swap chains still match `playlist_islands.chain_mix.render_chain` samples using a fake stretch and load

## 3. Bridge

- [x] 3.1 Add `bridges.py` with the registry and echo-out, and verify tests cover fade length, echo spacing of one beat, tail length, a tail longer than B, and silence at the end of the tail
- [x] 3.2 Add the bridge path to `render_mix`, including where it starts and enters, and verify tests cover the closer-with-no-exit, closer-with-exit, opener-with-a-window and tempo-gap scenarios, and the mix length with a tail

## 4. Joined run

- [x] 4.1 Add chain ordering and joining to `run_experiment.py`, and verify tests with fake analysis and render cover two chains, one chain, no chains, joining off and tempo order
- [x] 4.2 Update `report.py` with the threshold, bridge, transition times, tempos per chain, joined-mix section and left-out singletons, and verify tests cover the settings on record, summary times and bridge junction scenarios

## 5. Transition map

- [x] 5.1 Add `transition_map.py`, called for every mix, and verify tests cover row count and order, window and transition regions matching recorded times, labels, truncated names and a bridge with both tempos

## 6. Integration

- [x] 6.1 Run `uv run --group experiments pytest tests/experiments/playlist_fallback tests/experiments/playlist_islands` and `uv run ruff check .`, and verify both pass with the `playlist_islands` tests unchanged
- [x] 6.2 Run the gold set with every switch off, joining off, `chain_search: island` and an 18 dB threshold into a scratch folder, and verify mix samples and the shared `pairs.csv` columns match `src/experiments/playlist_islands/outputs/stretch_3pct/` and `stretch_6pct/`
- [x] 6.3 Run the shipped settings on gold, remix and party sets into `src/experiments/playlist_fallback/outputs/v2/<set>/`, and verify each run has one `mix.wav` and map where a chain exists, the party 3% mix contains a bridge, no track is separated again, and every mix peaks at −1 dBFS
- [x] 6.4 Open each 6.3 map and verify its transition times match the summary, and that it is legible at 10 or more tracks
- [x] 6.5 Verify `git status --short src/experiments/playlist_islands tests/experiments/playlist_islands` shows nothing, and that files in existing output folders are unmodified
- [x] 6.6 Listen to the 6.3 mixes for low-voice swaps and the bridge, then record the verdict and any threshold change in a `## Findings` section in `design.md` (needs the user)

## Workflow follow-up

- Archive `playlist-island-fallback-transitions` first, then this change.
- Discuss transition specifics next: vocal-duck and filter swaps, phrase-aligned exits and a better bridge.
