"""`pairs.csv` and `summary.md` for one run (one stretch limit)."""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from experiments.playlist_islands.chain_mix import Junction
from experiments.playlist_islands.islands import Island
from experiments.playlist_islands.schema import (
    GRID_DRIFT,
    NO_ENTRY,
    NO_EXIT,
    TEMPO,
    PairResult,
    TrackAnalysis,
    TrackFailure,
)

CSV_COLUMNS = [
    "a_id", "a_name", "b_id", "b_name", "bpm_a", "bpm_b", "stretch", "a_exit_bar",
    "b_entry_bar", "swap_bars", "grid_drift_ms", "key_term", "swap_term", "energy_term",
    "score", "valid", "reasons", "near_miss",
]


@dataclass
class MixInfo:
    path: str
    tempo: float
    gains_db: list[float]
    peak_scale_db: float
    duration_s: float
    junctions: list[Junction]


@dataclass
class RunReport:
    max_stretch: float
    tracks: list[TrackAnalysis]
    failures: list[TrackFailure]
    pairs: dict[tuple[str, str], PairResult]
    islands: list[Island]
    mixes: dict[int, MixInfo] = field(default_factory=dict)  # island number -> mix
    matrix_path: str | None = None


def pct(value: float) -> str:
    return f"{100 * value:g}%"


def _fmt(value: float | None, digits: int = 3) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def _opt(value) -> str:
    return "" if value is None else str(value)


def write_pairs_csv(path: Path, report: RunReport) -> Path:
    by_id = {t.id: t for t in report.tracks}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for (a_id, b_id), p in report.pairs.items():
            a, b = by_id[a_id], by_id[b_id]
            writer.writerow([
                a_id, a.name, b_id, b.name, f"{a.bpm:.2f}", f"{b.bpm:.2f}", f"{p.stretch:.4f}",
                _opt(a.exit_bar), _opt(b.entry_bar), _opt(p.swap_bars), _fmt(p.grid_drift_ms, 1),
                _fmt(p.key_term), _fmt(p.swap_term), _fmt(p.energy_term), _fmt(p.score),
                "yes" if p.valid else "no", "; ".join(p.reasons), p.near_miss or "",
            ])
    return path


def _mmss(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def _window(w) -> str:
    return f"bars {w.first_bar}–{w.last_bar}" if w else "none"


def render_summary(report: RunReport) -> str:
    by_id = {t.id: t for t in report.tracks}
    pairs = list(report.pairs.values())

    def count(reason: str) -> int:
        return sum(reason in p.reasons for p in pairs)

    def label(tid: str) -> str:
        t = by_id[tid]
        return f"{t.name} ({t.bpm:.1f} BPM, {t.key or '?'})"

    lines = [
        f"# playlist_islands — max stretch {pct(report.max_stretch)}",
        "",
        f"- **Tracks:** {len(report.tracks)} analysed, {len(report.failures)} failed",
        f"- **Pairs:** {len(pairs)} directed, {sum(p.valid for p in pairs)} valid — "
        f"{count(TEMPO)} tempo too far, {count(NO_EXIT)} A has no exit, "
        f"{count(NO_ENTRY)} B has no entry, {count(GRID_DRIFT)} grid drift",
    ]
    if report.matrix_path:
        lines.append(f"- **Matrix:** `{report.matrix_path}`")
    lines.append("")

    if report.failures:
        lines += ["## Failed tracks", ""]
        lines += [f"- `{f.path}` — {f.reason}" for f in report.failures]
        lines.append("")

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
        mix = report.mixes.get(island.number)
        tempo = f" at {mix.tempo:.2f} BPM" if mix else ""
        lines.append(f"Chain{tempo} (total score {island.chain_score:.3f}):")
        lines.append("")
        junctions = {(j.a, j.b): j for j in mix.junctions} if mix else {}
        for n, tid in enumerate(island.chain, start=1):
            t = by_id[tid]
            stretch = f", stretched {100 * (mix.tempo / t.bpm - 1):+.2f}%" if mix else ""
            enters = f"enters {_window(t.entry_window)}" if n > 1 else "plays from its start"
            last = n == len(island.chain)
            leaves = "plays to its end" if last else f"exits {_window(t.exit_window)}"
            lines.append(f"{n}. {label(tid)}{stretch} — {enters}, {leaves}")
            if n < len(island.chain):
                p = report.pairs[(tid, island.chain[n])]
                j = junctions.get((tid, island.chain[n]))
                drift = f", remaining drift {j.drift_ms:.0f} ms" if j else ""
                lines.append(
                    f"   - → {p.swap_bars}-bar swap, score {p.score:.3f} (key {p.key_term:.2f}, "
                    f"swap {p.swap_term:.2f}, energy {p.energy_term:.2f}){drift}"
                )
        if island.left_out:
            lines += ["", "Left out (no valid place in the chain): "
                      + ", ".join(label(t) for t in island.left_out)]
        if mix:
            gains = ", ".join(f"{g:+.1f}" for g in mix.gains_db)
            lines += [
                "",
                f"**Mix:** `{mix.path}` ({_mmss(mix.duration_s)}) — track gains [{gains}] dB, "
                f"then {mix.peak_scale_db:+.1f} dB to peak",
            ]
        lines.append("")

    singletons = [i for i in report.islands if i.singleton]
    lines += ["## Singletons", ""]
    lines += [f"- {label(i.tracks[0])}" for i in singletons] or ["- none"]
    lines.append("")

    misses = [p for p in pairs if p.near_miss]
    lines += ["## Near-misses", ""]
    lines += [
        f"- {by_id[p.a].name} → {by_id[p.b].name}: needs {pct(round(p.stretch, 4))} — "
        f"{p.near_miss}"
        for p in sorted(misses, key=lambda p: p.stretch)
    ] or ["- none"]
    lines.append("")

    lines += [
        "## Tracks", "",
        "| Track | BPM | Key | Grid locks | Entry | Exit | Chart |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in report.tracks:
        lock = f"bar {t.grid_lock_bar}" if t.grid_lock_bar else "never"
        lines.append(
            f"| {t.name} | {t.bpm:.1f} | {t.key or '?'} | {lock} | {_window(t.entry_window)} | "
            f"{_window(t.exit_window)} | `{t.chart_path}` |"
        )
    lines.append("")
    return "\n".join(lines)


def write_summary(path: Path, report: RunReport) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_summary(report))
    return path
