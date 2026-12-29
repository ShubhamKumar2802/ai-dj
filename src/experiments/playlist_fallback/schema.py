"""The pair record with its transition; everything else is playlist_islands' schema."""

from dataclasses import dataclass

from experiments.playlist_islands.schema import PairResult

BASS_SWAP = "bass swap"
CUT = "cut"
BRIDGE = "bridge"  # between chains only; never a pair's transition


@dataclass
class FallbackPair(PairResult):
    transition: str | None = None  # None without A's exit, or B's entry and a cut to bring it in
    cut_entry_bar: int | None = None  # where B starts on a cut
