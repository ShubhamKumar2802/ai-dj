# Spec Delta

## Purpose

A sister experiment to `playlist_fallback` that gets more of a set's tracks into one joined mix and keeps each track's play near a target length, with every improvement behind a config switch.

## ADDED Requirements

### Requirement: Isolated sister experiment
The experiment SHALL live in its own package with its own config, tests and outputs folder. It SHALL reuse `playlist_fallback`, `playlist_islands` and `vocal_free_windows` without changing their code, configs or outputs, and SHALL read stems and features from the existing caches.

#### Scenario: Earlier experiments untouched
- **WHEN** the experiment is built and run on a set
- **THEN** no file under `playlist_fallback` or `playlist_islands` changes, and no track is separated again

### Requirement: All switches off reproduces playlist_fallback
With further chains off, no beam search, a single-step threshold ladder, no play target and half-time off, a run SHALL produce the same mixes, sample for sample, and the same pair results as `playlist_fallback` with the same shared settings.

#### Scenario: Hybrid set with everything off
- **WHEN** the hybrid set runs at 3% and 6% with every switch off and `playlist_fallback`'s v2 settings
- **THEN** each `mix.wav` matches `playlist_fallback`'s v2 hybrid-set mix sample for sample

### Requirement: Several chains per island
With further chains on, the search SHALL find an island's best chain as `playlist_fallback` does, remove its tracks and search the island's remaining tracks again, until no chain is found. The first chain SHALL always be kept, and each further chain only if it has at least the configured minimum number of tracks.

#### Scenario: Second chain in another tempo range
- **WHEN** an island's best chain uses 13 tracks at 133.6 BPM and 4 other tracks at 139–144 BPM form a valid chain, with a minimum of 3
- **THEN** both chains are kept and the 4 tracks are no longer left out

#### Scenario: Short further chain
- **WHEN** the only further chain found has 2 tracks and the minimum is 3
- **THEN** it is not kept and its tracks stay left out

#### Scenario: Further chains off
- **WHEN** further chains are off
- **THEN** each island gives at most one chain, as in `playlist_fallback`

### Requirement: Joining several chains
All kept chains SHALL join into the one mix from the slowest chain tempo to the fastest, with ties in island order and then in the order the chains were found. Consecutive chains SHALL join through the configured bridge, even when they come from the same island.

#### Scenario: Three chains
- **WHEN** a run keeps chains at 111.5, 140.9 and 133.6 BPM
- **THEN** the mix plays them at 111.5, 133.6 and 140.9 BPM with a bridge before the second and third

### Requirement: Beam search for large tempo ranges
A tempo range with more searchable tracks than the exact-search limit SHALL be searched with a beam search of the configured width, not skipped. Ranges within the limit SHALL use the exact search. With no beam width set, large ranges SHALL be skipped as in `playlist_fallback`.

#### Scenario: Range over the limit
- **WHEN** a tempo range has 19 searchable tracks, the limit is 16 and a beam width is set
- **THEN** it is searched with the beam search and can give a chain

#### Scenario: Beam search off
- **WHEN** the same range is searched with no beam width set
- **THEN** it is skipped and the report says the range was too large

### Requirement: Beam search is reported
The summary SHALL name every chain found by beam search, because that chain may not be the best possible.

#### Scenario: Chain from beam search
- **WHEN** a chain comes from a beam-searched range
- **THEN** the summary marks that chain as found by beam search

### Requirement: Adaptive window threshold
Each track SHALL first get its entry and exit windows at the first threshold of the configured ladder (12 dB shipped). A side that has no window SHALL be retried at each lower threshold in turn (10, then 8 dB shipped), stopping at the first that gives it one. A side that already has a window SHALL keep it.

#### Scenario: Missing exit opens at 8 dB
- **WHEN** a track has an entry but no exit at 12 dB, no exit at 10 dB and an exit at 8 dB
- **THEN** it keeps its 12 dB entry and gets the 8 dB exit

#### Scenario: Windows at the first threshold
- **WHEN** a track has both windows at 12 dB
- **THEN** its windows are the 12 dB ones, unchanged

#### Scenario: Never opens
- **WHEN** a track has no exit at any threshold of the ladder
- **THEN** it has no exit window, as it would with one threshold

### Requirement: Vocal cost for relaxed windows
A pair whose A exit or B entry comes from a relaxed threshold SHALL score higher by the configured vocal weight times how far down the ladder that window came. This SHALL be 0 at the first threshold and 1 at the last, using the larger of the two sides. Pairs that use no relaxed window SHALL score as in `playlist_fallback`.

#### Scenario: Exit at the last threshold
- **WHEN** the ladder is 12, 10, 8 dB, the vocal weight is 0.3, and A's exit came from 8 dB while B's entry came from 12 dB
- **THEN** the pair's score is 0.3 higher than without relaxation

#### Scenario: No relaxed window
- **WHEN** neither A's exit nor B's entry came from a relaxed threshold
- **THEN** the pair's score equals `playlist_fallback`'s

### Requirement: Transition map
Each mix SHALL get a `mix_map.png` with one row per track on the mix timeline, in play order. Each row SHALL show the track's name, its chain's tempo and its waveform at its place in the mix, with its clean windows marked. Every transition SHALL be marked across its two rows with its type, length and start and end times in mix time, including stretch. Time labels on the axis SHALL NOT overlap.

#### Scenario: Row per track
- **WHEN** a mix has 25 tracks
- **THEN** its map has 25 rows, in play order

#### Scenario: Times match the mix
- **WHEN** a transition starts 3:12 into the mix and ends at 3:19
- **THEN** the map labels it 3:12–3:19, and its marked region covers that span of the timeline

#### Scenario: Bridges between several chains
- **WHEN** a mix joins three chains
- **THEN** both bridges are marked as bridges, and each row shows its chain's tempo

#### Scenario: Final echo-out
- **WHEN** the mix's last track echoes out at the play target
- **THEN** the echo-out is marked on its row with its start and end times

#### Scenario: Long mix
- **WHEN** a mix runs 40 minutes
- **THEN** no two time labels on the axis overlap

### Requirement: Relaxed windows are visible
The transition map SHALL shade relaxed windows differently from windows at the first threshold. The summary SHALL give each relaxed window's threshold.

#### Scenario: Relaxed exit on the map
- **WHEN** a track's exit window came from 8 dB
- **THEN** that window is drawn in the relaxed shade and the summary lists it at 8 dB

### Requirement: Play target
Each track SHALL aim to play at most the configured target. Play time runs in the track's own time from the downbeat where it enters, or its first bar, to the downbeat where its outgoing transition starts. With no target set, plays SHALL be as in `playlist_fallback`.

#### Scenario: No target
- **WHEN** no play target is set
- **THEN** every track enters and exits where `playlist_fallback` would

### Requirement: Chain ends stop at the target
With a target, a chain's last track SHALL start its bridge at its exit window if that fits within the target. Otherwise the bridge SHALL start at the last downbeat that keeps the play within the target. The mix's final track SHALL echo out the same way, rather than play to its end.

#### Scenario: Final track at the target
- **WHEN** the mix's last track enters at bar 1, has no exit window, the target is 2:00 and its bars are 1.8 s long
- **THEN** its echo-out starts at the downbeat at or before 2:00 into its play, and the mix ends after the fade and tail

#### Scenario: Chain end with an early exit
- **WHEN** a chain's last track has an exit window that starts 1:10 into its play and the target is 2:00
- **THEN** its bridge starts at that exit window

### Requirement: Late middle exits retry, then are flagged
With a target, a track whose exit window starts after the target SHALL retry its exit down the threshold ladder and take the first exit that fits within the target. If none fits, it SHALL keep its first exit, and the summary SHALL flag the track with its play time.

#### Scenario: Earlier exit at 8 dB
- **WHEN** a track enters at bar 8, its 12 dB exit is at bar 112, its 8 dB exit is at bar 63, and bar 63 is within the target
- **THEN** it exits at bar 63 and the window counts as relaxed

#### Scenario: No exit within the target
- **WHEN** a track's exits at every threshold start after the target
- **THEN** it keeps its first-threshold exit and the summary flags it as over the target

### Requirement: Dropped-track report
The summary SHALL list every analysed track that is not in the mix, with one reason, checked in this order:
- No entry and no exit window
- Only an entry window, or only an exit window
- Tempo too far from every other track
- No valid pair, for example every pair fails on grid drift
- Valid pairs but in no kept chain

It SHALL also give how many tracks are in the mix out of how many were analysed.

#### Scenario: Track with pairs but no chain
- **WHEN** a track has valid pairs both ways but is in no kept chain
- **THEN** the summary lists it as having valid pairs but in no chain

#### Scenario: Track with no valid pair
- **WHEN** a track has both windows and tempo neighbours but every pair with it fails on grid drift
- **THEN** the summary lists it as having no valid pair

#### Scenario: Track with no windows
- **WHEN** a track has no entry and no exit window after the ladder
- **THEN** the summary lists it as having no windows

### Requirement: Half-time analysis
With a half-time BPM limit set, every track detected above it SHALL be analysed at half its tempo: half the BPM, every other downbeat from its first, and windows from the merged bars. Tracks at or below the limit, and every track with the limit unset, SHALL be analysed as in `playlist_fallback`. The summary SHALL mark half-time tracks.

#### Scenario: Track above the limit
- **WHEN** the limit is 160 BPM and a track is detected at 172.3 BPM
- **THEN** it is paired and rendered at 86.15 BPM and the summary marks it as half-time

#### Scenario: Limit unset
- **WHEN** no half-time limit is set
- **THEN** a 172.3 BPM track is analysed at 172.3 BPM

### Requirement: Run outputs
Each stretch limit SHALL write `mix.wav`, `mix_map.png`, `matrix.png`, `pairs.csv` and `summary.md` to its own folder under the experiment's outputs. A run SHALL NOT overwrite another set's folder. The summary SHALL record every switch's setting.

#### Scenario: Hybrid set run
- **WHEN** the hybrid set runs at 3% and 6%
- **THEN** both stretch folders hold the five files, and each summary lists its settings
