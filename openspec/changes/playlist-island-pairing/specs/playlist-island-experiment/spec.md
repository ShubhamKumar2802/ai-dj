# Spec Delta

## Purpose

A sandbox experiment that, for n tracks, finds each track's vocal-free entry and exit windows, builds a directed pair matrix of transitions a beat-synced bass swap can join without any vocal under it, ranks the valid pairs, groups tracks into tempo-compatible islands, and renders each island's best chain as one continuous mix. Its results are informative only and never feed the production pipeline.

## ADDED Requirements

### Requirement: Track input
The experiment SHALL take its tracks from either a folder (every audio file in it) or an explicit list of paths in the config, exactly one of the two. The shipped config SHALL use the folder `music/gold-set/`. A track that cannot be analysed SHALL be excluded and listed with its reason, and the run SHALL continue with the rest.

#### Scenario: Default folder
- **WHEN** the experiment runs with the shipped config
- **THEN** it analyses every audio file in `music/gold-set/`

#### Scenario: Both or neither given
- **WHEN** the config sets both a folder and a list, or neither
- **THEN** loading the config fails with an error naming both settings

#### Scenario: One track fails
- **WHEN** one of 15 tracks cannot be decoded
- **THEN** the report lists it with the reason, and the matrix covers the other 14

### Requirement: Per-track vocal analysis
For every track the experiment SHALL take duration, BPM, downbeats, per-bar bars, key with confidence, integrated LUFS and the per-bar energy curve from the cached feature extractor. It SHALL produce the vocal stem, per-bar vocal level and vocal-free windows exactly as the vocal-free transition experiment does, sharing its stem cache, and SHALL write that experiment's vocal chart PNG for each track.

#### Scenario: Stem already cached
- **WHEN** a track was already separated by the vocal-free transition experiment with the same separator settings
- **THEN** its cached stem is reused and separation does not run

#### Scenario: Chart per track
- **WHEN** a run analyses 15 tracks
- **THEN** 15 vocal chart PNGs are written, one per track

### Requirement: Grid lock bar
A track's grid lock bar SHALL be the first bar from which a configured number of consecutive bar lengths (4 in the shipped config) are each within a configured tolerance (5%) of the bar length its BPM implies (four beats). Bars before it are treated as having an unreliable beat grid. A track whose grid never locks SHALL have no entry or exit window.

#### Scenario: Short opening bars
- **WHEN** a 136.7 BPM track (1.76 s bars) has opening bar lengths 1.49, 1.50, 1.39 and 1.53 s, followed by bars of 1.74–1.75 s
- **THEN** its grid lock bar is 5

#### Scenario: Steady from the start
- **WHEN** every bar length is within 5% of the expected length
- **THEN** the grid lock bar is 1

### Requirement: Entry window
A track's entry window SHALL be its earliest vocal-free window that is at least the shortest configured swap length (4 bars in the shipped config), starts at or after its grid lock bar, and starts at or before the configured exit bar (32). A track with no such window has no entry window and SHALL only open a chain.

#### Scenario: Window before the grid locks
- **WHEN** a track's windows are bars 1–4 and 20–25 and its grid locks at bar 5
- **THEN** its entry window is bars 20–25

#### Scenario: Sung opening
- **WHEN** a track's windows are bars 3–4, 10–15 and 40–47, with a 4-bar shortest swap
- **THEN** its entry window is bars 10–15 (bars 3–4 is too short)

#### Scenario: Instrumental intro
- **WHEN** a track's first window covers bars 1–8
- **THEN** its entry window is bars 1–8

#### Scenario: No early window
- **WHEN** a track's only windows that are long enough start after bar 32
- **THEN** it has no entry window

### Requirement: Exit window
A track's exit window SHALL be its earliest vocal-free window that is at least the shortest configured swap length, starts at or after its grid lock bar, starts after the configured exit bar, and starts after its entry window ends. At least the shortest swap length of whole bars SHALL remain from the exit window's first bar to the track's last downbeat. A track with no such window has no exit window and SHALL only close a chain.

#### Scenario: Short gap skipped
- **WHEN** a track's windows after bar 32 are bars 41–42 and 57–63, with a 4-bar shortest swap
- **THEN** its exit window is bars 57–63

#### Scenario: No exit window
- **WHEN** a track has no window of at least 4 bars after bar 32
- **THEN** every pair with that track first is invalid with the reason "no exit window", and pairs with it second are unaffected

### Requirement: Directed pair matrix
The experiment SHALL evaluate every ordered pair of distinct tracks A → B, and no track paired with itself. A → B and B → A SHALL be evaluated separately.

#### Scenario: Pair count
- **WHEN** 15 tracks are analysed
- **THEN** 210 directed pairs are evaluated

### Requirement: Tempo filter
The stretch a pair needs SHALL be `(hi − lo) / (hi + lo)`, where `lo` and `hi` are the slower and faster BPM. This is how far each track moves when both meet at the tempo `2·lo·hi / (lo + hi)`. A pair whose stretch is above the run's maximum stretch SHALL be invalid.

#### Scenario: Close tempos
- **WHEN** A is 132.0 BPM and B is 130.7 BPM
- **THEN** the stretch is about 0.49%, so the pair passes at a 3% limit

#### Scenario: Across two limits
- **WHEN** A is 130.0 BPM and B is 140.0 BPM
- **THEN** the stretch is about 3.7%, so the pair is invalid at a 3% limit and valid at a 6% limit

### Requirement: Window filters
A pair SHALL be invalid when A has no exit window, and when B has no entry window.

#### Scenario: B sings from its first bar to bar 40
- **WHEN** B has no entry window
- **THEN** every pair with B second is invalid with the reason "no entry window"

### Requirement: Grid drift filter
For a pair with a swap length, the grid drift SHALL be the remaining drift over the swap (as defined for junctions), computed with both tracks stretched to their shared tempo. A pair whose grid drift is above a configured limit (50 ms in the shipped config) SHALL be invalid with the reason "grid drift".

#### Scenario: Broken grid at the entry
- **WHEN** B's bars at its entry are 1.45 s long while its BPM implies 1.83 s, and the swap is 4 bars
- **THEN** the grid drift is far above 50 ms and the pair is invalid with the reason "grid drift"

#### Scenario: Steady grids pass
- **WHEN** both tracks' bars are evenly spaced at their BPMs
- **THEN** the grid drift is about 0 ms and this filter passes

### Requirement: Filter reasons are recorded
Every invalid pair SHALL record every filter it fails, not just the first.

#### Scenario: Fails several
- **WHEN** a pair needs too much stretch, A has no exit window and B has no entry window
- **THEN** all three reasons are recorded for that pair

### Requirement: Swap length fits both windows
For every pair with an exit window in A and an entry window in B, the swap length SHALL be the longest of the configured lengths (16, 8 and 4 bars in the shipped config) that is no longer than A's exit window, B's entry window, and the whole bars left in A from its exit. During the swap both tracks SHALL therefore be inside their vocal-free windows.

#### Scenario: Short entry window
- **WHEN** A's exit window is 10 bars long and B's entry window is 6 bars long
- **THEN** the swap is 4 bars

#### Scenario: Room for the longest
- **WHEN** A's exit window is 18 bars and B's entry window is 16 bars
- **THEN** the swap is 16 bars

### Requirement: Ranking score
Every valid pair SHALL get a score from 0 (best) to 1: the weighted mean of three terms, each from 0 to 1, with configured weights where key has the largest weight. The terms SHALL be:
- key: the edge builder's confidence-blended Camelot key cost
- swap: 1 − swap length / longest configured swap length
- energy: as defined by the energy term requirement

#### Scenario: Perfect pair
- **WHEN** A and B share a key at full confidence, the swap is the longest configured length, and their relative energies are equal
- **THEN** the score is 0

#### Scenario: Key outweighs swap length
- **WHEN** pair P has a key term of 1 and a swap term of 0, pair Q has a key term of 0 and a swap term of 1, and both have an energy term of 0
- **THEN** P scores worse than Q

### Requirement: Energy term
The energy term SHALL be the difference between A's and B's mean per-bar energy over the swap (A's bars from its exit, B's from its entry), each relative to its own integrated LUFS, divided by a configured full-cost difference (6 dB in the shipped config) and capped at 1.

#### Scenario: Louder exit than entry
- **WHEN** A's swap bars sit 3 dB above its integrated LUFS and B's entry bars sit at its integrated LUFS
- **THEN** the energy term is 0.5

### Requirement: Near-misses are reported
For each run the report SHALL list as near-misses:
- pairs whose stretch is above the limit but no more than a configured multiple of it (2 in the shipped config)
- pairs whose stretch would be within the limit if B's BPM were doubled or halved (a likely tempo-estimate error)

Near-misses SHALL stay invalid.

#### Scenario: Just over
- **WHEN** the limit is 3% and a pair needs 4%
- **THEN** the pair is invalid and listed as a near-miss

#### Scenario: Half tempo
- **WHEN** A is 130.0 BPM and B is estimated at 65.0 BPM
- **THEN** the pair is invalid and listed as a possible half/double-tempo error

### Requirement: Islands
Two tracks SHALL be linked when their pair passes the tempo filter. An island SHALL be a maximal group of tracks connected through links. Every track SHALL belong to exactly one island, and an island of one track SHALL be listed as a singleton.

#### Scenario: Linked through a neighbour
- **WHEN** A links to B, B links to C, and A does not link to C
- **THEN** A, B and C form one island

### Requirement: Best chain per island
For each island of two or more tracks, the best chain SHALL be the ordering of distinct tracks in which every neighbouring pair is valid and the stretch between the chain's slowest and fastest track is within the limit. It SHALL use the most tracks and, among those, have the lowest summed score. Further ties SHALL be broken by track order in the input. An island with no valid pair SHALL have no chain, with that reason reported.

#### Scenario: Full chain exists
- **WHEN** an island of 3 tracks has a valid ordering using all 3
- **THEN** the best chain uses all 3

#### Scenario: Only a sub-chain is valid
- **WHEN** no valid ordering uses all 4 tracks of an island but one uses 3
- **THEN** the best chain uses 3 tracks and the report names the track left out

#### Scenario: Chain spread too wide
- **WHEN** A (130.0) → B (134.0) and B → C (138.0) each need about 1.5%, A and C together need about 3.0%, and the limit is 2.9%
- **THEN** no chain contains all three

#### Scenario: Island too large
- **WHEN** an island has more tracks than the configured maximum for the chain search
- **THEN** it gets no chain or mix, and the report says it was too large to search

### Requirement: Beat-synced chain tempo
Each chain SHALL play at one tempo: `2·lo·hi / (lo + hi)` of its slowest and fastest BPM. Every track in the chain SHALL be time-stretched to that tempo with its pitch kept, and all of its times (downbeats, windows, duration) SHALL scale by its BPM divided by the chain tempo.

#### Scenario: Stretched times
- **WHEN** a track at 132.0 BPM plays in a chain at 130.0 BPM and its exit downbeat is at 100.0 s
- **THEN** in the mix its exit comes 101.54 s after the track's start

#### Scenario: Already at tempo
- **WHEN** every track in a chain has the same BPM
- **THEN** no track's timing changes

### Requirement: Island mix
Each best chain SHALL be rendered as one continuous WAV, with every track at the chain tempo:
- the first track plays from its start
- each junction is a bass swap of that pair's swap length, starting at the outgoing track's exit window's first downbeat, in the vocal-free transition experiment's stages
- each incoming track enters at its entry window's first downbeat
- the last track plays to its end

#### Scenario: Three-track mix length
- **WHEN** a chain A → B → C has every track at the chain tempo, A exits at 100.0 s, B enters at 20.0 s and exits at 90.0 s, and C enters at 10.0 s with a length of 200.0 s
- **THEN** the mix is 100.0 + 70.0 + 190.0 = 360.0 s long (to the nearest sample)

#### Scenario: Incoming swap finishes first
- **WHEN** a middle track enters at its entry window and later leaves at its exit window
- **THEN** its incoming swap has finished before its outgoing swap begins

### Requirement: Remaining drift is reported
For each junction of a chain the report SHALL show the remaining drift after beat-sync: the largest gap, over the swap's downbeats, between A's and B's stretched downbeat times, each measured from the swap's first downbeat, in milliseconds.

#### Scenario: Steady grids
- **WHEN** both tracks' downbeats are evenly spaced
- **THEN** the remaining drift is 0 ms (to within 1 ms)

### Requirement: Mix loudness
In each mix every track SHALL be turned down to the integrated LUFS of the quietest track in that chain, with no track turned up. The finished mix SHALL then be scaled so its peak is −1 dBFS.

#### Scenario: Gains
- **WHEN** a chain has tracks at −8.1, −10.0 and −12.5 LUFS
- **THEN** they get −4.4, −2.5 and 0.0 dB before the final peak scaling

#### Scenario: Peak
- **WHEN** a mix is written
- **THEN** its peak sample is −1 dBFS (to within 0.01 dB)

### Requirement: One run per stretch limit
The config SHALL list one or more maximum stretches (3% and 6% in the shipped config). The experiment SHALL analyse each track once per invocation and then produce a full set of run outputs per limit, each in its own folder named after the limit.

#### Scenario: Two limits
- **WHEN** the experiment runs with limits of 3% and 6%
- **THEN** it writes `stretch_3pct/` and `stretch_6pct/`, each with its own matrix, CSV, summary and mixes, and separates no track twice

### Requirement: Run outputs
Each run SHALL write:
- a heatmap PNG of the matrix, showing invalid cells with reason letters (including grid drift), scores, and near-misses
- `pairs.csv` with one row per directed pair, with the columns of the pairs CSV requirement
- `summary.md` with filter counts, islands, each chain in order with its tempo, each junction's swap length, score and remaining drift, the mix path, singletons, and near-misses

#### Scenario: CSV rows
- **WHEN** 15 tracks are analysed
- **THEN** `pairs.csv` has 210 data rows

### Requirement: Pairs CSV columns
Each `pairs.csv` row SHALL hold: A, B, both BPMs, stretch, A's exit bar, B's entry bar, swap bars, grid drift, the three terms, the score, valid or not, the filter reasons, and the near-miss reason.

#### Scenario: Invalid pair row
- **WHEN** a pair fails the grid drift filter
- **THEN** its row shows its grid drift, "no" for valid, and "grid drift" among its reasons

### Requirement: Sandbox isolation
The experiment SHALL NOT change the feature extractor's cache, cue derivation, edge builder, path search or render module behaviour, and no production module SHALL import it.

#### Scenario: Production install
- **WHEN** the project is installed without the experiments group
- **THEN** every production module imports and its tests pass
