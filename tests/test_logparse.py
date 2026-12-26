"""tm24.log frame parser."""

import pytest

import logparse

FIXTURE = """\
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


def test_parses_frames_bytes_events_and_replies():
    parsed = logparse.parse(FIXTURE)
    assert len(parsed.frames) == 2
    f1, f2 = parsed.frames
    assert (f1.number, f1.start_us, f1.end_us, f1.cs_rise_us) == (1, 1000, 1000, 1000)
    assert f1.tx == [0x0F, 0x5A] and f1.rx == [0, 0]
    assert f1.command == 0x0F and f1.read is False and f1.addr == 0x0F
    assert f2.tx == [0x80, 0x00] and f2.rx == [0x00, 0x24]
    assert f2.read is True and f2.addr == 0
    kinds = [e.kind for e in parsed.events]
    assert kinds == ["WRITE", "SOFT_RESET"]
    assert parsed.events[0].fields == {"addr": "0x0f", "value": "0x5a"}
    assert parsed.events[1].t_us == 1000


def test_detects_incomplete_and_malformed_frames():
    with pytest.raises(logparse.LogParseError):
        logparse.parse("100 CS_EDGE 0 frame=1\n100 FRAME_START n=1\n")
    with pytest.raises(logparse.LogParseError):
        logparse.parse("100 CS_EDGE 0 frame=1\n100 FRAME_START n=1\n"
                       "100 BYTE frame=1 n=1 tx=0x0f rx=0x00\n"
                       "100 FRAME_END n=1 bytes=2 dur_us=0\n100 CS_EDGE 1 frame=1\n")
    with pytest.raises(logparse.LogParseError):
        logparse.parse("100 CS_EDGE 0 frame=1\n100 FRAME_START n=1\n"
                       "100 BYTE frame=1 n=1 tx=0x0f rx=0x00\n"
                       "100 BYTE frame=1 n=2 tx=0x5a rx=0x00\n"
                       "100 FRAME_END n=1 bytes=2 dur_us=0\n100 CS_EDGE 1 frame=1\n"
                       "200 BYTE frame=1 n=1 tx=0x00 rx=0x00\n")
    with pytest.raises(logparse.LogParseError):
        logparse.parse("not a log line\n")