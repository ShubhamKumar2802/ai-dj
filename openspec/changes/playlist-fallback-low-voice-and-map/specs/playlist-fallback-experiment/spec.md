# Spec Delta

## ADDED Requirements

### Requirement: Low-voice windows
A bar SHALL count as clean when its vocal level is at least the configured threshold below the track's loud singing: 12 dB in the shipped config. Clean bars SHALL form windows, and every entry, exit and swap rule SHALL treat them as it treats vocal-free windows. The threshold SHALL stay a config value.

#### Scenario: Quiet chorus bars
- **WHEN** the threshold is 12 dB and a track's bars 40–47 sit 14 dB below its loud singing
- **THEN** bars 40–47 are a window and can hold an exit

#### Scenario: Stricter threshold
- **WHEN** the threshold is 18 dB and the same bars sit 14 dB below its loud singing
- **THEN** bars 40–47 are not a window

### Requirement: Joined mix
With joining on, each run SHALL render all its chains as one continuous WAV, `mix.wav`, in place of one mix per island. With joining off, it SHALL render one mix per island. Only chains SHALL be joined: singleton tracks and islands with no chain SHALL stay out and be listed in the report.

#### Scenario: Two chains
- **WHEN** joining is on and a run has chains of 6 and 4 tracks
- **THEN** it writes one `mix.wav` holding all 10 tracks, and no per-island mix

#### Scenario: One chain
- **WHEN** joining is on and a run has one chain
- **THEN** `mix.wav` holds that chain with no bridge

#### Scenario: No chains
- **WHEN** joining is on and a run has no chain
- **THEN** no mix is written and the report says so

#### Scenario: Joining off
- **WHEN** joining is off and a run has chains on two islands
- **THEN** it writes `island_1.wav` and `island_2.wav` and no `mix.wav`

### Requirement: Chain order in the joined mix
Chains SHALL be joined from the slowest chain tempo to the fastest, with ties in island order. Each chain SHALL keep its own tempo, and every track SHALL stay at its chain's tempo up to the bridge.

#### Scenario: Order by tempo
- **WHEN** a run's chains play at 132.9, 111.5 and 120.0 BPM
- **THEN** the joined mix plays them at 111.5, 120.0 and 132.9 BPM

### Requirement: Bridge between chains
Consecutive chains SHALL join through the configured bridge, whatever their tempo gap. The only shipped type SHALL be echo-out: A's audio fades to silence over the configured bars with echoes timed to A's beat, the echoes ring on for the configured tail, and B starts as A's audio ends. Adding a bridge type SHALL NOT change how chains render.

#### Scenario: Tempo gap beyond the limit
- **WHEN** chains at 111.5 and 132.9 BPM are joined at a 3% limit
- **THEN** they join by the bridge, with each side staying at its own tempo

#### Scenario: Echo tail
- **WHEN** a bridge has 4 fade bars and a 2-bar tail
- **THEN** A's audio ends 4 bars after the bridge starts, and its echoes overlap B's first 2 bars at A's bar length

#### Scenario: Unknown bridge type
- **WHEN** the config names a bridge type the experiment does not know
- **THEN** loading the config fails with an error naming it

### Requirement: Where a bridge starts and enters
A bridge SHALL start at the first downbeat of A's exit window if it has one. Otherwise it SHALL start the configured fade bars before A's last downbeat. B SHALL start at the first downbeat of its entry window if it has one, otherwise at bar 1.

#### Scenario: Closer with no exit
- **WHEN** A has no exit window, 100 bars, and a bridge with 4 fade bars
- **THEN** the bridge starts at bar 97

#### Scenario: Closer with an exit
- **WHEN** A's exit window starts at bar 57
- **THEN** the bridge starts at bar 57

#### Scenario: Opener with a window
- **WHEN** B's entry window starts at bar 9
- **THEN** B starts at bar 9

### Requirement: Joined mix loudness
In a joined mix every track SHALL be turned down to the integrated LUFS of the quietest track in the whole mix, with no track turned up. The finished mix SHALL then be scaled so its peak is −1 dBFS.

#### Scenario: Quietest in another chain
- **WHEN** chain 1 has tracks at −8 and −10 LUFS and chain 2 has one at −12 LUFS
- **THEN** they get −4, −2 and 0 dB before the final peak scaling

### Requirement: Transition map
Each mix SHALL get a `<mix name>_map.png` with one row per track on the mix timeline. Each row SHALL show the track's name and waveform at its place in the mix, with its clean windows marked. Every transition SHALL be marked across its two rows with its type, length and start and end times.

#### Scenario: Row per track
- **WHEN** a mix has 10 tracks
- **THEN** its map has 10 rows, in play order

#### Scenario: Times match the mix
- **WHEN** a transition starts 3:12 into the mix and ends at 3:19
- **THEN** the map labels it 3:12–3:19, and its marked region covers that span of the timeline

#### Scenario: Bridge on the map
- **WHEN** a mix joins two chains
- **THEN** the bridge is marked as a bridge, and each chain's tempo is labelled

### Requirement: Mix timeline is recorded
Rendering SHALL record, in mix time, where each track starts and ends and where each transition starts and ends, including stretch. The summary SHALL list each transition's start and end time.

#### Scenario: Stretched track
- **WHEN** a track at 132.0 BPM plays at 130.0 BPM, starts at 60.0 s in the mix, enters at its own time 0.0 s, and has a window starting at its own time 100.0 s
- **THEN** that window starts at 161.54 s on the mix timeline

#### Scenario: Summary times
- **WHEN** a run finishes with a mix
- **THEN** its `summary.md` lists every transition with its start and end time

## MODIFIED Requirements

### Requirement: Matches the island experiment when off
With trim, short intro entry, both cut switches and joining off, the chain search set to island, and the same window threshold, a run SHALL produce the same valid pairs, scores, chains and mix audio as the playlist island experiment on the same tracks and settings.

#### Scenario: Gold set with everything off
- **WHEN** the gold set runs at 3% and 6% with every switch off, the chain search set to island and an 18 dB threshold
- **THEN** each chain matches the island experiment's and each mix's samples are identical

### Requirement: Run outputs
Each run SHALL write a heatmap PNG, `pairs.csv` with the island experiment's columns plus the transition, `summary.md`, and a transition map per mix. The summary SHALL state the switches, search, threshold and bridge used, each junction's transition, its remaining drift for a swap and none for a cut or bridge, and each track's entry type: window, trimmed, short intro or none.

#### Scenario: Cut pair row
- **WHEN** a valid pair uses a cut
- **THEN** its `pairs.csv` row shows "cut" as the transition and 0 swap bars

#### Scenario: Settings on record
- **WHEN** a run finishes
- **THEN** its `summary.md` states each transition setting, the chain search, the window threshold and the bridge it used

#### Scenario: Cut junction in the summary
- **WHEN** a junction is a cut
- **THEN** the summary names it as a cut and shows no remaining drift

#### Scenario: Bridge in the summary
- **WHEN** a mix joins two chains
- **THEN** the summary names the junction as a bridge, gives both tempos and shows no remaining drift
