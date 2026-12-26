"""oracle.py against a small hand-written tm24.log."""

import plan
import oracle

HAND_LOG = """\
1000 CS_EDGE 0 frame=1
1000 FRAME_START n=1
1000 BYTE frame=1 n=1 tx=0x0f rx=0x00
1000 WRITE addr=0x0f value=0x5a
1000 SOFT_RESET
1000 BYTE frame=1 n=2 tx=0x5a rx=0x00
1000 FRAME_END n=1 bytes=2 dur_us=0
1000 CS_EDGE 1 frame=1
5000 CS_EDGE 0 frame=2
5000 FRAME_START n=2
5000 BYTE frame=2 n=1 tx=0x80 rx=0x00
5000 BYTE frame=2 n=2 tx=0x00 rx=0x24
5000 FRAME_END n=2 bytes=2 dur_us=0
5000 CS_EDGE 1 frame=2
"""


def test_hand_written_log_matches_the_python_chip():
    d = plan.draw(1, 1)
    result = oracle.replay(HAND_LOG, d, 1)
    assert result["ok"] is True
    assert result["frames"] == 2
    assert result["bytes_compared"] == 4
    assert result["differences"] == 0
    assert result["first_difference"] is None


def test_wrong_reply_byte_is_the_first_difference():
    d = plan.draw(1, 1)
    bad = HAND_LOG.replace("rx=0x24", "rx=0x25")
    result = oracle.replay(bad, d, 1)
    assert result["ok"] is False
    assert result["first_difference"]["line"] == 12
    assert result["first_difference"]["actual"] == "5000 BYTE frame=2 n=2 tx=0x00 rx=0x25"
    assert result["first_difference"]["expected"] == "5000 BYTE frame=2 n=2 tx=0x00 rx=0x24"
    assert result["byte_difference"] == {"byte": 4, "actual": "0x25", "expected": "0x24"}


def test_wrong_event_time_is_a_difference():
    d = plan.draw(1, 1)
    bad = HAND_LOG.replace("1000 SOFT_RESET", "1001 SOFT_RESET")
    result = oracle.replay(bad, d, 1)
    assert result["ok"] is False
    assert result["first_difference"]["line"] == 5


TIMED_LOG = """\
1000 CS_EDGE 0 frame=1
1000 FRAME_START n=1
1000 BYTE frame=1 n=1 tx=0x0f rx=0x00
1006 WRITE addr=0x0f value=0x5a
1006 SOFT_RESET
1006 BYTE frame=1 n=2 tx=0x5a rx=0x00
1012 FRAME_END n=1 bytes=2 dur_us=0
1012 CS_EDGE 1 frame=1
5000 CS_EDGE 0 frame=2
5000 FRAME_START n=2
5000 BYTE frame=2 n=1 tx=0x80 rx=0x00
5000 BYTE frame=2 n=2 tx=0x00 rx=0x24
5000 FRAME_END n=2 bytes=2 dur_us=0
5000 CS_EDGE 1 frame=2
"""


def test_per_byte_times_and_delayed_cs_rise_match():
    d = plan.draw(1, 1)
    result = oracle.replay(TIMED_LOG, d, 1)
    assert result["ok"] is True
    assert result["bytes_compared"] == 4


def test_ignored_frame_during_reset_quiet_reports_ignored_frame():
    d = plan.draw(1, 1)
    with_reset = HAND_LOG.replace("5000 ", "1500 ")
    result = oracle.replay(with_reset, d, 1)
    # At 1500 us the chip is in its 2.8 ms quiet window: both models answer 0xFF.
    assert result["ok"] is False  # hand log still says 0x00 / 0x24
    assert "IGNORED_FRAME" in (result["first_difference"]["expected"] or "")

def test_end_marker_is_not_a_model_line():
    d = plan.draw(1, 1)
    result = oracle.replay(HAND_LOG + "5000 END\n", d, 1)
    assert result["ok"] is True
    assert result["differences"] == 0
    assert result["lines_actual"] == len(HAND_LOG.splitlines())


def test_first_push_delta_accepts_the_renode_1us_timer_quirk():
    normal = ["100 CONT_START conv_us=5800 period_us=10000",
              "5900 FIFO_PUSH sample=1 level=1 p_raw=1 t_raw=2"]
    early = ["100 CONT_START conv_us=5800 period_us=10000",
             "5899 FIFO_PUSH sample=1 level=1 p_raw=1 t_raw=2"]
    other = ["100 CONT_START conv_us=5800 period_us=10000",
             "5898 FIFO_PUSH sample=1 level=1 p_raw=1 t_raw=2"]
    assert oracle._cont_deltas(normal) == {100: 5800}
    assert oracle._cont_deltas(early) == {100: 5799}
    assert oracle._cont_deltas(other) == {}
