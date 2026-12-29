# Spec Delta

## Purpose

A sandbox sister to the playlist island experiment that tries looser entry rules, a cut transition and a tempo-range chain search, each switchable in config. Its results are informative only and never feed the production pipeline.

## ADDED Requirements

### Requirement: Sister of the island experiment
Unless a requirement here says otherwise, the experiment SHALL behave as the playlist island experiment does: track input, per-track analysis, grid lock bar, pair matrix, tempo filter, near-misses, islands, chain tempo, loudness and one run per stretch limit.

#### Scenario: Default tracks
- **WHEN** the experiment runs with its shipped config
- **THEN** it analyses every audio file in `music/gold-set/` and writes one output set per stretch limit into its own outputs folder

#### Scenario: Stem already cached
- **WHEN** a track was already separated by the island experiment with the same separator settings
- **THEN** its cached stem is reused and separation does not run

### Requirement: Existing experiment untouched
The experiment SHALL NOT change any source, test, config or output of the playlist island experiment. It MAY import from that experiment, and that experiment SHALL NOT import from it.

#### Scenario: After a run
- **WHEN** the experiment is built and run on every test set
- **THEN** the island experiment's files and output folders are unchanged, and its tests pass unchanged

### Requirement: Sandbox isolation
The experiment SHALL NOT change the feature extractor's cache, cue derivation, edge builder, path search or render module behaviour, and no production module SHALL import it.

#### Scenario: Production install
- **WHEN** the project is installed without the experiments group
- **THEN** every production module imports and its tests pass

### Requirement: Transition switches
The config SHALL have a required `transitions` section with independent settings: trim entry to grid lock, short intro entry, cut when B has no entry, cut on grid drift (each on or off), the cut penalty, and the maximum cuts per chain. Each behaviour SHALL work with the others on or off. Missing or unknown keys SHALL fail config loading.

#### Scenario: One switch alone
- **WHEN** only short intro entry is on
- **THEN** short intro entries are used, no window is trimmed and no pair uses a cut

#### Scenario: Unknown key
- **WHEN** the `transitions` section has a key the experiment does not know
- **THEN** loading the config fails with an error naming that key

### Requirement: Matches the island experiment when off
With trim, short intro entry and both cut switches off and the chain search set to island, a run SHALL produce the same valid pairs, scores, chains and mix audio as the playlist island experiment on the same tracks and settings.

#### Scenario: Gold set with everything off
- **WHEN** the gold set runs at 3% and 6% with every switch off and the chain search set to island
- **THEN** each chain matches the island experiment's and each mix's samples are identical

### Requirement: Entry window
A track's entry window SHALL be its earliest vocal-free window of at least the shortest swap length (4 bars in the shipped config) that starts at or after its grid lock bar and by the exit bar (32). With trim on, a window starting earlier SHALL count from the lock bar. With short intro on and no such window, it SHALL be the earliest window meeting those rules of at least half the shortest swap.

#### Scenario: Window before the grid locks
- **WHEN** trim is off, a track's windows are bars 1–4 and 20–25, and its grid locks at bar 5
- **THEN** its entry window is bars 20–25

#### Scenario: Trimmed to the lock bar
- **WHEN** trim is on, a track's first window is bars 1–16, and its grid locks at bar 2
- **THEN** its entry window is bars 2–16

#### Scenario: Too short after trimming
- **WHEN** trim is on, short intro entry is off, a track's only early window is bars 1–7, and its grid locks at bar 6
- **THEN** it has no entry window (bars 6–7 is too short)

#### Scenario: Full window preferred
- **WHEN** short intro entry is on, a track's windows are bars 3–4 and 10–15, with a 4-bar shortest swap
- **THEN** its entry window is bars 10–15

#### Scenario: Short intro
- **WHEN** short intro entry is on, a track's only window by bar 32 is bars 1–3, and the shortest swap is 4 bars
- **THEN** its entry window is bars 1–3

#### Scenario: No entry window
- **WHEN** a track has no window that qualifies
- **THEN** it has no entry window, and can only follow another track through a cut

### Requirement: Exit window
A track's exit window SHALL be its earliest vocal-free window of at least the shortest swap length that starts at or after its grid lock bar, after the exit bar, after its entry window ends, and after the longest swap its entry allows has finished. At least the shortest swap length of whole bars SHALL remain from its first bar to the last downbeat.

#### Scenario: Short entry swap still running
- **WHEN** a track's entry window is bars 31–32, the shortest swap is 4 bars, and its next window starts at bar 33
- **THEN** that window can't be its exit, because the incoming swap runs through bar 34

#### Scenario: No exit window
- **WHEN** a track has no window of at least 4 bars after bar 32
- **THEN** every pair with that track first is invalid with the reason "no exit window", whatever the cut switches are

### Requirement: Transition choice per pair
A pair whose swap passes every filter SHALL use the bass swap. A cut SHALL be used only when no swap is possible and the matching switch is on: cut when B has no entry for a B with no entry window, or cut on grid drift for a swap over the drift limit. Otherwise the pair SHALL be invalid with that filter's reason. Every pair SHALL still need A's exit window and pass the tempo filter.

#### Scenario: Swap preferred
- **WHEN** both cut switches are on, and a pair's swap passes the grid drift filter
- **THEN** the pair uses the bass swap

#### Scenario: B has no entry, switch off
- **WHEN** cut when B has no entry is off, and B has no entry window
- **THEN** the pair is invalid with the reason "no entry window"

#### Scenario: Drift, switch off
- **WHEN** cut on grid drift is off, and a pair's swap drifts more than the limit
- **THEN** the pair is invalid with the reason "grid drift"

#### Scenario: Drift, switch on
- **WHEN** cut on grid drift is on, and a pair's swap drifts more than the limit
- **THEN** the pair is valid, uses a cut, and its row still shows the drift

#### Scenario: Tempo still applies
- **WHEN** both cut switches are on, and a pair needs more stretch than the limit
- **THEN** the pair is invalid with the reason "tempo too far"

### Requirement: Cut transition
A cut SHALL end A at the first downbeat of A's exit window and start B at its cut entry bar on the same sample, with no overlap and no bass swap. The cut entry bar SHALL be the first bar of B's entry window if it has one, otherwise bar 1, the first detected downbeat. Both tracks SHALL play at the chain tempo.

#### Scenario: B sings from its first bar
- **WHEN** a pair uses a cut, and B has no entry window
- **THEN** A stops at its exit downbeat and B starts at bar 1 on that sample

#### Scenario: Cut after a failed swap
- **WHEN** a pair uses a cut because its swap drifted, and B has an entry window
- **THEN** A stops at its exit downbeat and B starts at the first bar of its entry window

### Requirement: Swap length
For a pair with an exit window in A and an entry window in B, the swap SHALL be the longest configured length (16, 8 and 4 bars in the shipped config) no longer than A's exit window, B's entry window and the whole bars left in A from its exit. An entry window shorter than the shortest swap SHALL use the shortest swap, so B stays vocal-free at least through the midpoint.

#### Scenario: Short entry window
- **WHEN** A's exit window is 10 bars long and B's entry window is 6 bars long
- **THEN** the swap is 4 bars

#### Scenario: Room for the longest
- **WHEN** A's exit window is 18 bars and B's entry window is 16 bars
- **THEN** the swap is 16 bars

#### Scenario: Short intro entry
- **WHEN** A's exit window is 10 bars long and B's entry window is 3 bars long, with a 4-bar shortest swap
- **THEN** the swap is 4 bars

### Requirement: Ranking score
Every valid pair SHALL get the island experiment's weighted score of its key, swap and energy terms, where 0 is best. A cut SHALL have a swap term of 1, and SHALL add the configured cut penalty to its score, so a cut's score MAY exceed 1.

#### Scenario: Cut costs more than a swap
- **WHEN** two pairs have equal key and energy terms, one uses a 4-bar swap and the other a cut, and the cut penalty is 0.25
- **THEN** the cut's score is higher by 0.25 plus the weighted difference in the swap term

### Requirement: Energy across a cut
For a cut, the energy term SHALL compare the shortest swap length of bars from A's exit with the same number from B's cut entry bar, each relative to its own integrated LUFS, as the island experiment does over a swap.

#### Scenario: Louder exit than entry
- **WHEN** a pair uses a cut, the shortest swap is 4 bars, A's 4 bars from its exit sit 3 dB above its integrated LUFS, B's first 4 bars sit at its integrated LUFS, and the full-cost difference is 6 dB
- **THEN** the energy term is 0.5

### Requirement: Cuts per chain
When a maximum cuts per chain is set, no chain SHALL contain more cuts than that. When it is empty, the number of cuts SHALL be unlimited. Chains SHALL still use the most tracks, then the lowest summed score, then input order.

#### Scenario: Limit reached
- **WHEN** the maximum is 2, and the longest valid chain of 8 tracks needs 3 cuts while a 7-track chain needs 2
- **THEN** the best chain is the 7-track chain

#### Scenario: No limit
- **WHEN** the maximum is empty, and the longest valid chain of 8 tracks needs 3 cuts
- **THEN** the best chain is the 8-track chain

### Requirement: Chain search scope
The config SHALL set the chain search to island or tempo ranges. For tempo ranges, each island SHALL be searched over its maximal groups of tracks whose slowest and fastest fit the stretch limit, keeping only tracks with a valid pair inside the group. The island's best chain SHALL be the best across its groups.

#### Scenario: Large island with small ranges
- **WHEN** an island has 28 tracks, its largest tempo range has 12, and the maximum for the chain search is 16
- **THEN** the island gets a chain and a mix

#### Scenario: Same answer as the island search
- **WHEN** an island is small enough to search whole
- **THEN** tempo ranges give the same best chain as the island search

#### Scenario: One range too large
- **WHEN** one tempo range has more searchable tracks than the maximum and another does not
- **THEN** the other range is still searched, and the report says which range was too large

#### Scenario: Island search too large
- **WHEN** the chain search is set to island, and an island has more tracks than the maximum
- **THEN** it gets no chain or mix, and the report says it was too large to search

### Requirement: Mix with mixed transitions
Each best chain SHALL render as one continuous WAV at the chain tempo. The first track SHALL play from its start and the last to its end. Each junction SHALL use its pair's transition, with the bass swap in the island experiment's stages and the incoming track entering at its entry window's first downbeat, or a cut.

#### Scenario: Swap mix length
- **WHEN** a chain A → B → C uses swaps, every track is at the chain tempo, A exits at 100.0 s, B enters at 20.0 s and exits at 90.0 s, and C enters at 10.0 s with a length of 200.0 s
- **THEN** the mix is 360.0 s long (to the nearest sample)

#### Scenario: Cut mix length
- **WHEN** a chain A → B has every track at the chain tempo, the junction is a cut, A exits at 100.0 s, B enters at 0.0 s and B is 200.0 s long
- **THEN** the mix is 300.0 s long, with A's audio ending and B's starting on the same sample

### Requirement: Run outputs
Each run SHALL write a heatmap PNG, `pairs.csv` with the island experiment's columns plus the transition, and `summary.md`. The summary SHALL state the switches and search used, each junction's transition, its remaining drift for a swap and none for a cut, and each track's entry type: window, trimmed, short intro or none.

#### Scenario: Cut pair row
- **WHEN** a valid pair uses a cut
- **THEN** its `pairs.csv` row shows "cut" as the transition and 0 swap bars

#### Scenario: Settings on record
- **WHEN** a run finishes
- **THEN** its `summary.md` states each transition setting and the chain search it used

#### Scenario: Cut junction in the summary
- **WHEN** a junction is a cut
- **THEN** the summary names it as a cut and shows no remaining drift
