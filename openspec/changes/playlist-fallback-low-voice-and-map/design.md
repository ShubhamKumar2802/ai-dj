# Design

## Context

See proposal.md (Why). The current state that shapes the approach:

- **`playlist_fallback`** already has the switches this needs: `windows.threshold_db` is a config value, and `transitions.cut.*` turns cuts off. Neither needs code.
- **Rendering:** `chain_render.render_chain` handles one chain at one tempo, computes gains within that chain, and peak-scales the result. A joined mix needs several tempos and one set of gains. It records no mix times.
- **Chain ends:** search leaves tracks with no exit for last place, so closers usually have no exit window. On the party set at 3%, both chain closers have none.
- **Simulation** (12 dB, cuts off, cached analysis, nothing rendered): tracks in a mix go to gold 11/14, remixes 10/11 and party 10/8 at 3%/6%, from 8/10, 9/10 and 7/5 at 18 dB. At 12 dB the party set has two chains at 3% (111.5 and 133.6 BPM) and one at 6%. Gold and remixes have one chain, so no bridge.

## Goals / Non-Goals

**Goals:**
- One listenable file per run, and one image that shows what happens in it.
- Bridges are isolated, so replacing the echo-out touches one module.
- All-off parity with `playlist_islands` still holds.

**Non-Goals:**
- Making bridges sound great. The echo-out is a working placeholder until transition specifics are discussed.
- Choosing closers or openers for a better bridge. Search ignores the bridge.
- Reducing the overlap of two quiet vocals in a swap. That belongs with the vocal-duck discussion.
- Removing the cut code. It stays behind its switch, which keeps the existing tests and parity meaningful.

## Decisions

### Config

```yaml
windows:
  threshold_db: 12        # was 18
transitions:
  cut:
    when_no_entry: false  # was true
    when_grid_drift: false
mix:
  join_islands: true
  bridge:
    type: echo_out
    fade_bars: 4
    tail_bars: 2
    feedback: 0.5
```

`mix` is a required section, following this config's convention. The strict-rules comment in `config.yaml` gains `mix.join_islands: false` and `windows.threshold_db: 18`.

*Alternative:* a separate window threshold for entries and exits. Both use the same one until listening shows they need to differ.

### One renderer for chains and joined mixes

`render_chain` becomes a thin wrapper over a new `render_mix(tracks, tempos, plans, ...)`, where `tempos[i]` is that track's tempo and a plan's transition can be a bass swap, cut or bridge. Loudness and peak scaling happen once, over the whole mix. Chains then take no separate path, so bass swap samples stay the same, and the all-swap parity test stays valid.

*Alternative:* render each chain and concatenate. That can't overlap the echo tail or use one set of gains without undoing per-chain scaling.

### Bridges (`bridges.py`)

A small registry maps a type to a function: `(a_span, beat_samples, tail_samples, bridge config) -> (faded_a, tail)`. The config lists the same types, and a test keeps the two in step. Echo-out:

- `faded_a`: A's samples from the bridge start, fading to silence over `fade_bars`, with a feedback delay of one beat at A's tempo.
- `tail`: the delay line ringing on for `tail_bars`, added onto B's first samples and fading to silence.

The tail stops with B's audio if B is shorter. One beat is the simplest delay that stays in time. Mix time advances by `fade_bars` of A's bars, then B plays from its entry.

*Alternatives:* a plain crossfade is the project's stated worst failure mode. A tempo ramp over this gap would be very noticeable. A filter fade is a good candidate for the later discussion.

### Where a bridge starts

From A's exit window when it has one, since that's the cleanest place. Otherwise `fade_bars` before A's last downbeat, or from bar 1 if the track is shorter than that. B enters at its entry window, or bar 1. A may therefore still be singing as it fades, which is the known weak spot in this bridge.

### Chain order

Slowest chain first. Any order that moves steadily in one direction has the same total tempo travel, and slow-to-fast builds energy. An energy arc is a production `path_search` concern, so nothing more is attempted.

### Timeline and map (`transition_map.py`)

`render_mix` returns `TrackPlacement` (id, name, mix start and end, own-time start, time scale, tempo, a downsampled peak envelope captured from the stretched audio) and adds mix start and end to each `Junction`. A pure `to_mix_time(placement, seconds)` converts a track's window into mix time, so timeline maths is tested with no audio or plotting.

Map: one row per track, with a shared time axis in minutes:seconds. The waveform comes from the stored envelope. Clean windows are a light band behind it, and each transition is a labelled region across its two rows. The envelope is captured during rendering, which avoids loading each audio file twice. Long names are truncated.

*Alternatives:* album art isn't available for these files, and an interactive HTML page is more than this needs now.

### Outputs

```
outputs/v2/<set>/
  tracks/<id>_vocal_lane.png
  stretch_3pct/  mix.wav  mix_map.png  matrix.png  pairs.csv  summary.md
  stretch_6pct/  ...
```

With joining off, it writes `island_<n>.wav` and `island_<n>_map.png` instead. Vocal charts already use the configured threshold.

## Risks / Trade-offs

- [At 12 dB two quiet vocals can overlap during a swap] → It's a config value, the charts show the cutoff, and vocal-duck comes next if it's audible.
- [Quiet does not always mean instrumental, since a threshold relative to the track's own singing can misjudge quietly sung tracks] → Listening check, and the map shows where windows fell.
- [An echo-out over a sung ending can sound messy] → Replaceable by design, and flagged for the transition discussion.
- [Mid-chain windows shift as the threshold changes, so chains don't grow steadily] → Measured in simulation (gold falls from 14 to 13 tracks between 12 and 9 dB). Each run records its threshold.
- [Joined remix mixes run about 30 minutes, so each WAV is about 700 MB] → Same writer as today, and earlier runs' folders remain separate.
- [The earlier cut-limit setting no longer matters with cuts off] → It stays for the switch to work.

## Migration Plan

1. `playlist-island-fallback-transitions` has to be archived before this change, because this delta modifies its capability. Its listening task needs the user's verdict recorded first.
2. New runs write to `outputs/v2/`, so earlier outputs stay for comparison.
3. Rollback is config: the `mix`, `windows` and `cut` values above.

## Findings

- **Listening verdict (user and friends, v2 mixes):** everyone was genuinely impressed. This version is much closer to the project's original intent than any before it, and is a good v1. More improvements are still to come.
- **Threshold:** no change, so 12 dB stays.
- **Next test:** a hybrid set (`music/hybrid-set`) of all 42 unique gold-set and party-gold tracks, run at 3% and 6%, written to `outputs/v2/hybrid-set`.
