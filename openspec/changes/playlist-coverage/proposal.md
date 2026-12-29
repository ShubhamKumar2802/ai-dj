# Proposal

## Why

Listeners rated the `playlist_fallback` v2 mixes a good v1, but on the 42-track hybrid set the 3% mix drops 25 tracks and runs 37 minutes. Most of the dropped tracks are lost because each island gives only one chain, not because of vocals. Five tracks that play long take 21 of the 37 minutes.

Measured on the hybrid set at 3%:

- **13 dropped tracks have valid pairs both ways.** They're left out because each island gives only one chain. At 6%, a 19-track tempo range isn't searched at all because it's over the 16-track limit.
- **12 dropped tracks lack an entry window, an exit window or both at 12 dB.** About 5 of them open at 10–8 dB. The other 7 have vocals in nearly every bar, so their quietest stretch is only 4–7 dB below their loud singing.
- **Five tracks take 21 of the mix's 37 minutes.** Two are the last tracks of their chains, which play to their end. Three have a first clean exit after bar 110.

## What Changes

A new sister experiment, `playlist_coverage`, built on `playlist_fallback` the way that one is built on `playlist_islands`. Every improvement is a config switch, and with all of them off the experiment reproduces `playlist_fallback`.

- **Several chains per island:** the search takes the best chain, removes its tracks and repeats, keeping each further chain only if it has at least the configured number of tracks (3 shipped). All chains join into the one mix, slowest tempo first, with bridges between them.
- **Larger tempo ranges:** a tempo range over the exact-search limit is searched with a beam search, not skipped. The report says where the beam search ran.
- **Adaptive threshold:** a track missing an entry or exit window retries that side at lower thresholds (12 → 10 → 8 dB shipped). Tracks with both windows keep 12 dB. A relaxed window adds a vocal cost to every pair that uses it, and the map shades it differently.
- **Play target:** each track aims to play at most the configured time (2:00 shipped).
  - **Last track of a chain:** its bridge, or the mix's final echo-out, starts at the target.
  - **Middle track that exits late:** it first tries the adaptive threshold for an earlier exit. If it's still late, it keeps the late exit and the report flags it.
- **Coverage report:** the summary lists every dropped track with its reason. The reasons are: no windows, one side only, has pairs but in no chain, or no valid pair.
- **Half-time tempos (off by default):** tracks above a configured BPM are analysed at half their detected tempo, so a likely double-tempo error can pair with slower tracks.

Not in this change:
- **Transitions for tracks that sing throughout:** a vocal-duck swap or an echo-out exit mid-chain.
- **Late middle exits:** ending them at the target, which would break a chain.
- **Shortening the reported mix lengths further.**
- **Phrase-aligned exits.**

`playlist_islands` and `playlist_fallback` stay untouched.

## Capabilities

### New Capabilities

- `playlist-coverage-experiment`: sister experiment to `playlist_fallback` covering several chains per island, beam search for large tempo ranges, an adaptive window threshold with a vocal cost, a per-track play target, a dropped-track report and optional half-time analysis.

### Modified Capabilities

None. This is a new capability, so it doesn't wait for `playlist-island-fallback-transitions` or `playlist-fallback-low-voice-and-map` to be archived.

## Impact

- **Code:** new `src/experiments/playlist_coverage/` and `tests/experiments/playlist_coverage/`. It imports `playlist_fallback`, `playlist_islands` and `vocal_free_windows` one way.
- **Unchanged:** `src/experiments/playlist_fallback/`, `src/experiments/playlist_islands/`, their tests, configs and outputs. Stems and features are reused from the existing caches, so no track is separated again.
- **Outputs:** `src/experiments/playlist_coverage/outputs/<set>/stretch_<n>pct/`.
- **Dependencies:** none new.
