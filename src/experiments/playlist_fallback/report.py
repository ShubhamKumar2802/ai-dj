"""`pairs.csv` and `summary.md` for one run: playlist_islands' reports plus transitions."""

import csv
from dataclasses import dataclass
from pathlib import Path

from experiments.playlist_fallback.chain_render import Junction, TrackPlacement
from experiments.playlist_fallback.config import MixConfig, TransitionsConfig
from experiments.playlist_fallback.entry_rules import entry_type
from experiments.playlist_fallback.schema import BRIDGE, CUT
from experiments.playlist_fallback.transition_map import clock
from experiments.playlist_islands.report import CSV_COLUMNS, RunReport, pct
from experiments.playlist_islands.schema import GRID_DRIFT, NO_ENTRY, NO_EXIT, TEMPO

_SWAP_COLUMN = CSV_COLUMNS.index("swap_bars")
COLUMNS = [*CSV_COLUMNS[:_SWAP_COLUMN], "transition", *CSV_COLUMNS[_SWAP_COLUMN:]]


@dataclass
class MixInfo:
    path: str
    map_path: str
    gains_db: list[float]
    peak_scale_db: float
    duration_s: float
    junctions: list[Junction]
    placements: list[TrackPlacement]


@dataclass
class FallbackReport(RunReport):
    transitions: TransitionsConfig | None = None
    chain_search: str = ""
    min_swap: int = 0
    threshold_db: float = 0.0
    mix: MixConfig | None = None
    joined: MixInfo | None = None


def _fmt(value: float | None, digits: int = 3) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def _opt(value) -> str:
    return "" if value is None else str(value)


def write_pairs_csv(path: Path, report: FallbackReport) -> Path:
    by_id = {t.id: t for t in report.tracks}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for (a_id, b_id), p in report.pairs.items():
            a, b = by_id[a_id], by_id[b_id]
            writer.writerow(
                [
                    a_id,
                    a.name,
                    b_id,
                    b.name,
                    f"{a.bpm:.2f}",
                    f"{b.bpm:.2f}",
                    f"{p.stretch:.4f}",
                    _opt(a.exit_bar),
                    _opt(b.entry_bar),
                    p.transition or "",
                    _opt(p.swap_bars),
                    _fmt(p.grid_drift_ms, 1),
                    _fmt(p.key_term),
                    _fmt(p.swap_term),
                    _fmt(p.energy_term),
                    _fmt(p.score),
                    "yes" if p.valid else "no",
                    "; ".join(p.reasons),
                    p.near_miss or "",
                ]
            )
    return path


def _mmss(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def _window(w) -> str:
    return f"bars {w.first_bar}–{w.last_bar}" if w else "none"


def _on(value: bool) -> str:
    return "on" if value else "off"


def _settings(report: FallbackReport) -> list[str]:
    t, b = report.transitions, report.mix.bridge
    limit = "unlimited" if t.cut.max_per_chain is None else t.cut.max_per_chain
    return [
        f"- **Trim entry to grid lock:** {_on(t.trim_entry_to_grid_lock)}",
        f"- **Short intro entry:** {_on(t.short_intro_entry)}",
        f"- **Cut when B has no entry:** {_on(t.cut.when_no_entry)}",
        f"- **Cut on grid drift:** {_on(t.cut.when_grid_drift)}",
        f"- **Cut penalty:** {t.cut.penalty:g}",
        f"- **Maximum cuts per chain:** {limit}",
        f"- **Chain search:** {report.chain_search}",
        f"- **Window threshold:** {report.threshold_db:g} dB below loud singing",
        f"- **Join islands:** {_on(report.mix.join_islands)}",
        f"- **Bridge:** {b.type}, {b.fade_bars} fade bars, {b.tail_bars} tail bars, "
        f"feedback {b.feedback:g}",
    ]


def _times(junction) -> str:
    return f"{clock(junction.mix_start_s)}–{clock(junction.mix_end_s)}"


def _junction(pair, junction) -> str:
    terms = (
        f"score {pair.score:.3f} (key {pair.key_term:.2f}, swap {pair.swap_term:.2f}, "
        f"energy {pair.energy_term:.2f})"
    )
    at = f" at {_times(junction)}" if junction else ""
    if pair.transition == CUT:
        return f"   - → cut{at}, {terms}"
    drift = f", remaining drift {junction.drift_ms:.0f} ms" if junction else ""
    return f"   - → {pair.swap_bars}-bar swap{at}, {terms}{drift}"


def _joined_section(report, by_id) -> list[str]:
    mix = report.joined
    if mix is None:
        return ["## Joined mix", "", "No mix: no island has a chain.", ""]
    tempo = {p.id: p.tempo for p in mix.placements}
    gains = ", ".join(f"{g:+.1f}" for g in mix.gains_db)
    lines = [
        "## Joined mix",
        "",
        f"**Mix:** `{mix.path}` ({_mmss(mix.duration_s)}) — track gains [{gains}] dB, "
        f"then {mix.peak_scale_db:+.1f} dB to peak",
        "",
        f"**Map:** `{mix.map_path}`",
        "",
    ]
    for j in mix.junctions:
        a, b = by_id[j.a].name, by_id[j.b].name
        if j.transition == BRIDGE:
            lines.append(
                f"- {_times(j)} bridge: {a} ({tempo[j.a]:.1f} BPM) → {b} ({tempo[j.b]:.1f} BPM)"
            )
        else:
            kind = "cut" if j.transition == CUT else f"{j.swap_bars}-bar swap"
            lines.append(f"- {_times(j)} {kind}: {a} → {b}")
    lines.append("")
    return lines


def _enters(track, pair) -> str:
    if pair.transition == CUT:
        return f"cuts in at bar {pair.cut_entry_bar}"
    return f"enters {_window(track.entry_window)}"


def render_summary(report: FallbackReport) -> str:
    by_id = {t.id: t for t in report.tracks}
    pairs = list(report.pairs.values())

    def count(reason: str) -> int:
        return sum(reason in p.reasons for p in pairs)

    def label(tid: str) -> str:
        t = by_id[tid]
        return f"{t.name} ({t.bpm:.1f} BPM, {t.key or '?'})"

    cuts = sum(p.valid and p.transition == CUT for p in pairs)
    lines = [
        f"# playlist_fallback — max stretch {pct(report.max_stretch)}",
        "",
        *_settings(report),
        "",
        f"- **Tracks:** {len(report.tracks)} analysed, {len(report.failures)} failed",
        f"- **Pairs:** {len(pairs)} directed, {sum(p.valid for p in pairs)} valid "
        f"({cuts} by cut) — {count(TEMPO)} tempo too far, {count(NO_EXIT)} A has no exit, "
        f"{count(NO_ENTRY)} B has no entry, {count(GRID_DRIFT)} grid drift",
    ]
    if report.matrix_path:
        lines.append(f"- **Matrix:** `{report.matrix_path}` (a cut cell reads `0b`)")
    lines.append("")

    if report.failures:
        lines += ["## Failed tracks", ""]
        lines += [f"- `{f.path}` — {f.reason}" for f in report.failures]
        lines.append("")

    if report.mix.join_islands:
        lines += _joined_section(report, by_id)

    lines += ["## Islands", ""]
    multi = [i for i in report.islands if not i.singleton]
    if not multi:
        lines += ["No island has more than one track.", ""]
    for island in multi:
        lines += [f"### Island {island.number} ({len(island.tracks)} tracks)", ""]
        if island.chain is None:
            lines += [f"No chain: {island.reason}.", ""]
            lines += [f"- {label(t)}" for t in island.tracks]
            lines.append("")
            continue
        if island.reason:
            lines += [f"Not searched: {island.reason}.", ""]
        mix = report.mixes.get(island.number)
        tempos = {p.id: p.tempo for p in mix.placements} if mix else {}
        tempo = f" at {tempos[island.chain[0]]:.2f} BPM" if mix else ""
        lines.append(f"Chain{tempo} (total score {island.chain_score:.3f}):")
        lines.append("")
        junctions = {(j.a, j.b): j for j in mix.junctions} if mix else {}
        for n, tid in enumerate(island.chain, start=1):
            t = by_id[tid]
            stretch = f", stretched {100 * (tempos[tid] / t.bpm - 1):+.2f}%" if mix else ""
            enters = (
                _enters(t, report.pairs[(island.chain[n - 2], tid)])
                if n > 1
                else "plays from its start"
            )
            last = n == len(island.chain)
            leaves = "plays to its end" if last else f"exits {_window(t.exit_window)}"
            lines.append(f"{n}. {label(tid)}{stretch} — {enters}, {leaves}")
            if not last:
                key = (tid, island.chain[n])
                lines.append(_junction(report.pairs[key], junctions.get(key)))
        if island.left_out:
            lines += [
                "",
                "Left out (no valid place in the chain): "
                + ", ".join(label(t) for t in island.left_out),
            ]
        if mix and not report.mix.join_islands:
            gains = ", ".join(f"{g:+.1f}" for g in mix.gains_db)
            lines += [
                "",
                f"**Mix:** `{mix.path}` ({_mmss(mix.duration_s)}) — track gains [{gains}] dB, "
                f"then {mix.peak_scale_db:+.1f} dB to peak",
                "",
                f"**Map:** `{mix.map_path}`",
            ]
        lines.append("")

    singletons = [i for i in report.islands if i.singleton]
    lines += ["## Singletons", ""]
    lines += [f"- {label(i.tracks[0])}" for i in singletons] or ["- none"]
    lines.append("")

    misses = [p for p in pairs if p.near_miss]
    lines += ["## Near-misses", ""]
    lines += [
        f"- {by_id[p.a].name} → {by_id[p.b].name}: needs {pct(round(p.stretch, 4))} — {p.near_miss}"
        for p in sorted(misses, key=lambda p: p.stretch)
    ] or ["- none"]
    lines.append("")

    lines += [
        "## Tracks",
        "",
        "| Track | BPM | Key | Grid locks | Entry | Entry type | Exit | Chart |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for t in report.tracks:
        lock = f"bar {t.grid_lock_bar}" if t.grid_lock_bar else "never"
        lines.append(
            f"| {t.name} | {t.bpm:.1f} | {t.key or '?'} | {lock} | {_window(t.entry_window)} | "
            f"{entry_type(t, report.min_swap)} | {_window(t.exit_window)} | `{t.chart_path}` |"
        )
    lines.append("")
    return "\n".join(lines)


def write_summary(path: Path, report: FallbackReport) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_summary(report))
    return path
