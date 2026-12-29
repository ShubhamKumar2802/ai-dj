"""`pairs.csv` and `summary.md` for one run: playlist_fallback's reports, plus chains, relaxed
windows, play-target flags and every dropped track with its reason."""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from experiments.playlist_coverage.config import CoverageSection
from experiments.playlist_coverage.schema import CoverageTrack
from experiments.playlist_coverage.search import Chain
from experiments.playlist_fallback.chain_render import Junction
from experiments.playlist_fallback.entry_rules import entry_type
from experiments.playlist_fallback.report import (
    COLUMNS as FALLBACK_COLUMNS,
)
from experiments.playlist_fallback.report import (
    FallbackReport,
    MixInfo,
    _enters,
    _fmt,
    _junction,
    _mmss,
    _on,
    _opt,
    _settings,
    _times,
    _window,
)
from experiments.playlist_fallback.schema import BRIDGE, CUT
from experiments.playlist_islands.report import pct
from experiments.playlist_islands.schema import GRID_DRIFT, NO_ENTRY, NO_EXIT, TEMPO

COLUMNS = [*FALLBACK_COLUMNS, "vocal_term", "a_exit_db", "b_entry_db"]

NO_WINDOWS = "no entry and no exit window"
ONLY_ENTRY = "only an entry window, so it can only close a chain"
ONLY_EXIT = "only an exit window, so it can only open a chain"
TEMPO_TOO_FAR = "tempo too far from every other track"
NO_VALID_PAIR = "no valid pair"
NOT_CHAINED = "valid pairs, but in no kept chain"


@dataclass
class CoverageMixInfo(MixInfo):
    outro: Junction | None = None
    stopped: dict[str, int] = field(default_factory=dict)  # chain end id -> bridge bar


@dataclass
class CoverageReport(FallbackReport):
    coverage: CoverageSection | None = None
    chains: list[Chain] = field(default_factory=list)


def dropped_reason(track: CoverageTrack, pairs: dict) -> str:
    """Why a track is not in the mix, the first that applies in the spec's order."""
    if track.entry_window is None and track.exit_window is None:
        return NO_WINDOWS
    if track.exit_window is None:
        return ONLY_ENTRY
    if track.entry_window is None:
        return ONLY_EXIT
    mine = [p for (a, b), p in pairs.items() if track.id in (a, b)]
    if all(TEMPO in p.reasons for p in mine):
        return TEMPO_TOO_FAR
    if not any(p.valid for p in mine):
        return NO_VALID_PAIR
    return NOT_CHAINED


def _db(track: CoverageTrack, ladder: list[float], side: str) -> str:
    value = track.step_db(ladder, side)
    return "" if value is None else f"{value:g}"


def write_pairs_csv(path: Path, report: CoverageReport) -> Path:
    by_id = {t.id: t for t in report.tracks}
    ladder = report.coverage.threshold_ladder_db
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
                    _fmt(p.vocal_term),
                    _db(a, ladder, "exit"),
                    _db(b, ladder, "entry"),
                ]
            )
    return path


def _coverage_settings(c: CoverageSection) -> list[str]:
    ladder = " → ".join(f"{v:g}" for v in c.threshold_ladder_db)
    beam = "off" if c.search.beam_width is None else f"width {c.search.beam_width}"
    target = "off" if c.play_target_s is None else _mmss(c.play_target_s)
    half = "off" if c.half_time_above_bpm is None else f"above {c.half_time_above_bpm:g} BPM"
    return [
        f"- **Threshold ladder:** {ladder} dB",
        f"- **Vocal weight:** {c.vocal_weight:g}",
        f"- **Further chains:** {_on(c.chains.further)} (minimum {c.chains.min_tracks} tracks)",
        f"- **Beam search:** {beam}",
        f"- **Play target:** {target}",
        f"- **Half-time:** {half}",
    ]


def _plays(mix: CoverageMixInfo) -> dict[str, float]:
    """Each track's play in mix time: from where it starts to where its outgoing transition (or
    the echo-out) starts, else its end."""
    starts = [j.mix_start_s for j in mix.junctions]
    if mix.outro is not None:
        starts.append(mix.outro.mix_start_s)
    return {
        p.id: (starts[i] if i < len(starts) else p.mix_end_s) - p.mix_start_s
        for i, p in enumerate(mix.placements)
    }


def _mix_section(report: CoverageReport, by_id) -> list[str]:
    mix = report.joined
    if mix is None:
        return ["## Mix", "", "No mix: no island has a chain.", ""]
    tempo = {p.id: p.tempo for p in mix.placements}
    gains = ", ".join(f"{g:+.1f}" for g in mix.gains_db)
    bridges = sum(j.transition == BRIDGE for j in mix.junctions)
    lines = [
        "## Mix",
        "",
        f"**Mix:** `{mix.path}` ({_mmss(mix.duration_s)}, {len(mix.placements)} tracks, "
        f"{bridges} bridge{'s' * (bridges != 1)}) — track gains [{gains}] dB, "
        f"then {mix.peak_scale_db:+.1f} dB to peak",
        "",
        f"**Map:** `{mix.map_path}`",
        "",
    ]
    for j in mix.junctions:
        a, b = by_id[j.a].name, by_id[j.b].name
        if j.transition == BRIDGE:
            stop = (
                f", stopped at bar {mix.stopped[j.a]} for the play target"
                if j.a in mix.stopped
                else ""
            )
            lines.append(
                f"- {_times(j)} bridge: {a} ({tempo[j.a]:.1f} BPM) → {b} "
                f"({tempo[j.b]:.1f} BPM){stop}"
            )
        else:
            kind = "cut" if j.transition == CUT else f"{j.swap_bars}-bar swap"
            lines.append(f"- {_times(j)} {kind}: {a} → {b}")
    if mix.outro is not None:
        lines.append(f"- {_times(mix.outro)} echo-out: {by_id[mix.outro.a].name} (the play target)")
    lines.append("")
    return lines


def _label(t: CoverageTrack) -> str:
    half = f", half-time from {t.detected_bpm:.1f}" if t.half_time else ""
    return f"{t.name} ({t.bpm:.1f} BPM{half}, {t.key or '?'})"


def _chains_section(report: CoverageReport, by_id) -> list[str]:
    mix = report.joined
    tempos = {p.id: p.tempo for p in mix.placements} if mix else {}
    junctions = {(j.a, j.b): j for j in mix.junctions} if mix else {}
    plays = _plays(mix) if mix else {}
    target = report.coverage.play_target_s
    lines = ["## Chains", ""]
    if not report.chains:
        lines += ["No chain.", ""]
    for n, chain in enumerate(report.chains, start=1):
        beam = ", found by beam search, so possibly not the best" if chain.beam else ""
        lines += [
            f"### Chain {n}: island {chain.island}, chain {chain.order} at {chain.tempo:.2f} BPM "
            f"({len(chain.tracks)} tracks, total score {chain.score:.3f}{beam})",
            "",
        ]
        for k, tid in enumerate(chain.tracks, start=1):
            t = by_id[tid]
            stretch = (
                f", stretched {100 * (tempos[tid] / t.bpm - 1):+.2f}%" if tid in tempos else ""
            )
            enters = (
                _enters(t, report.pairs[(chain.tracks[k - 2], tid)])
                if k > 1
                else "plays from its start"
            )
            last = k == len(chain.tracks)
            leaves = "ends its chain" if last else f"exits {_window(t.exit_window)}"
            play = ""
            if tid in plays:
                over = " — over the play target" if target and t.over_target_s and not last else ""
                play = f", plays {_mmss(plays[tid])}{over}"
            lines.append(f"{k}. {_label(t)}{stretch} — {enters}, {leaves}{play}")
            if not last:
                key = (tid, chain.tracks[k])
                pair = report.pairs[key]
                vocal = f", vocal {pair.vocal_term:.2f}" if pair.vocal_term else ""
                lines.append(_junction(pair, junctions.get(key)) + vocal)
        lines.append("")
    skipped = [i for i in report.islands if i.reason and i.chain]
    for island in skipped:
        lines += [f"Island {island.number} not fully searched: {island.reason}.", ""]
    return lines


def _relaxed_section(report: CoverageReport) -> list[str]:
    ladder = report.coverage.threshold_ladder_db
    lines = ["## Relaxed windows", ""]
    rows = []
    for t in report.tracks:
        for side, w, step in (
            ("entry", t.entry_window, t.entry_step),
            ("exit", t.exit_window, t.exit_step),
        ):
            if w is not None and step:
                rows.append(f"- {t.name}: {side} {_window(w)} at {ladder[step]:g} dB")
    return lines + (rows or ["- none"]) + [""]


def _over_target_section(report: CoverageReport, in_mix: set[str]) -> list[str]:
    """Tracks whose exit is still past the target; a chain's last track stops at the target
    instead, so it is listed only when it is not in the mix that way."""
    if report.coverage.play_target_s is None:
        return []
    ends = {c.tracks[-1] for c in report.chains}
    lines = [f"## Over the play target ({_mmss(report.coverage.play_target_s)})", ""]
    rows = [
        f"- {t.name}: exit {_window(t.exit_window)} after {_mmss(t.over_target_s)} of play"
        + ("" if t.id in in_mix else " (not in the mix)")
        for t in report.tracks
        if t.over_target_s and t.id not in ends
    ]
    return lines + (rows or ["- none"]) + [""]


def _dropped_section(report: CoverageReport, in_mix: set[str]) -> list[str]:
    lines = [f"## Dropped tracks ({len(report.tracks) - len(in_mix)})", ""]
    rows = [
        f"- {_label(t)}: {dropped_reason(t, report.pairs)}"
        for t in report.tracks
        if t.id not in in_mix
    ]
    return lines + (rows or ["- none"]) + [""]


def render_summary(report: CoverageReport) -> str:
    by_id = {t.id: t for t in report.tracks}
    pairs = list(report.pairs.values())
    in_mix = {t for c in report.chains for t in c.tracks}

    def count(reason: str) -> int:
        return sum(reason in p.reasons for p in pairs)

    cuts = sum(p.valid and p.transition == CUT for p in pairs)
    lines = [
        f"# playlist_coverage — max stretch {pct(report.max_stretch)}",
        "",
        *_settings(report),
        *_coverage_settings(report.coverage),
        "",
        f"- **In the mix:** {len(in_mix)} of {len(report.tracks)} analysed tracks "
        f"({len(report.failures)} failed)",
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

    lines += _mix_section(report, by_id)
    lines += _chains_section(report, by_id)
    lines += _relaxed_section(report)
    lines += _over_target_section(report, in_mix)
    lines += _dropped_section(report, in_mix)

    misses = [p for p in pairs if p.near_miss]
    lines += ["## Near-misses", ""]
    lines += [
        f"- {by_id[p.a].name} → {by_id[p.b].name}: needs {pct(round(p.stretch, 4))} — {p.near_miss}"
        for p in sorted(misses, key=lambda p: p.stretch)
    ] or ["- none"]
    lines.append("")

    ladder = report.coverage.threshold_ladder_db
    lines += [
        "## Tracks",
        "",
        "| Track | BPM | Key | Grid locks | Entry | Entry dB | Entry type | Exit | Exit dB "
        "| Chart |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in report.tracks:
        lock = f"bar {t.grid_lock_bar}" if t.grid_lock_bar else "never"
        bpm = f"{t.bpm:.1f}" + (" (half-time)" if t.half_time else "")
        lines.append(
            f"| {t.name} | {bpm} | {t.key or '?'} | {lock} | {_window(t.entry_window)} | "
            f"{_db(t, ladder, 'entry')} | {entry_type(t, report.min_swap)} | "
            f"{_window(t.exit_window)} | {_db(t, ladder, 'exit')} | `{t.chart_path}` |"
        )
    lines.append("")
    return "\n".join(lines)


def write_summary(path: Path, report: CoverageReport) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_summary(report))
    return path
