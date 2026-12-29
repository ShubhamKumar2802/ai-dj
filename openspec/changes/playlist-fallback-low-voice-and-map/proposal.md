# Proposal

## Why

Listening to `playlist_fallback` showed that it includes more tracks but transitions sound no better, and that cuts don't work on these tracks. Too few tracks have exits, sets with a tempo gap still give several separate mixes, and judging a mix means hunting for its transitions by ear.

## What Changes

- **Low-voice windows:** the shipped window threshold goes from 18 dB to 12 dB below a track's loud singing, so very quiet chorus regions can hold a transition. It stays a config value.
- **No cuts:** both cut switches are off in the shipped config. The code and switches stay.
- **One mix per run:** each stretch limit's chains are joined into one continuous track, in order of tempo. A new switch restores one mix per island.
- **Bridge transition:** the last track of one chain joins the first of the next through a beat-timed echo-out, which doesn't need matching tempos. It is deliberately simple and replaceable, because transition specifics are still to be discussed.
- **Transition map:** each mix gets an image with one row per track on the mix timeline, showing waveform, windows, transition regions, track names and timestamps.

Not in this change: new transition types within a chain (vocal-duck or filter swaps), phrase-aligned exits, further chains from left-out tracks, and adding singleton tracks to the joined mix. `playlist_islands` stays untouched.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `playlist-fallback-experiment`: adds low-voice windows, the joined mix, the bridge and the transition map, and changes run outputs. This capability is still in the active change `playlist-island-fallback-transitions`, which has to be archived first so that the main spec exists.

## Impact

- **Code:** `src/experiments/playlist_fallback/` (`config.py`, `config.yaml`, `chain_render.py`, `report.py`, `run_experiment.py`, new `bridges.py` and `transition_map.py`) and its tests.
- **Unchanged:** `src/experiments/playlist_islands/`, its tests, config and outputs, and earlier `playlist_fallback` output folders. New runs go to new folders.
- **Config:** a new required `mix` section, so older copies of the config must add it.
- **Dependencies:** none new.
