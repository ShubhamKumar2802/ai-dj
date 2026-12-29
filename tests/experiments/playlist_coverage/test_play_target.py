from experiments.playlist_coverage.play_target import play_s, retry_late_exit, stop_bar
from tests.experiments.playlist_islands.fixtures import window

BAR_S = 2.0  # 120 BPM
DOWNBEATS = [i * BAR_S for i in range(181)]  # 180 bars
TARGET = 120.0  # 60 bars


def _steps(*exits_by_step):
    """One list of windows per ladder step: an entry at bars 8-15 plus that step's exit."""
    return [
        [window(8, 15, BAR_S), *(window(f, f + 7, BAR_S) for f in exits)] for exits in exits_by_step
    ]


def test_play_time():
    assert play_s(DOWNBEATS, 8, 63) == 110.0


def test_within_target_kept():
    steps = _steps([50])
    kept = retry_late_exit(steps, DOWNBEATS, 32, 4, steps[0][0], 1, steps[0][1], 0, TARGET)
    assert kept == (steps[0][1], 0, None)


def test_earlier_exit_at_8_db():
    # enters bar 8; 12 dB exit at bar 112 (208 s), 8 dB exit at bar 63 (110 s)
    steps = _steps([112], [112], [63, 112])
    exit_, step, over = retry_late_exit(
        steps, DOWNBEATS, 32, 4, steps[0][0], 1, steps[0][1], 0, TARGET
    )
    assert (exit_.first_bar, step, over) == (63, 2, None)


def test_no_exit_within_target_flagged():
    steps = _steps([112], [110], [100])
    exit_, step, over = retry_late_exit(
        steps, DOWNBEATS, 32, 4, steps[0][0], 1, steps[0][1], 0, TARGET
    )
    assert (exit_.first_bar, step) == (112, 0)
    assert over == play_s(DOWNBEATS, 8, 112)


def test_no_exit_nothing_to_retry():
    assert retry_late_exit(_steps([]), DOWNBEATS, 32, 4, None, 1, None, None, TARGET) == (
        None,
        None,
        None,
    )


def test_chain_end_early_exit_kept():
    # exit window 1:10 into the play
    assert stop_bar(DOWNBEATS, 1, TARGET, 36, 5) == 36


def test_chain_end_stops_at_or_before_the_target():
    bar = stop_bar(DOWNBEATS, 5, TARGET, None, 9)
    assert play_s(DOWNBEATS, 5, bar) <= TARGET < play_s(DOWNBEATS, 5, bar + 1)
    assert bar == 65


def test_late_exit_replaced_by_the_target():
    assert stop_bar(DOWNBEATS, 5, TARGET, 150, 9) == 65


def test_whole_track_within_target():
    assert stop_bar(DOWNBEATS[:40], 1, TARGET, None, 5) is None


def test_never_before_the_incoming_swap_ends():
    assert stop_bar(DOWNBEATS, 1, 10.0, None, 17) == 17
