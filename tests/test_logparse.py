"""Parsers accept valid logs and reject malformed and cut logs."""
import pytest

import logparse


LAMPS = """0 MAIN_R 1
0 MAIN_Y 0
0 MAIN_G 0
0 CROSS_R 1
0 CROSS_Y 0
0 CROSS_G 0
0 PED_R 1
0 PED_G 0
1234 MAIN_R 0
1500 MAIN_G 1
"""


def test_lamps_parses_initial_block_and_edges():
    edges = logparse.parse_lamps(LAMPS)
    assert len(edges) == 10
    assert edges[-2].t_us == 1234 and edges[-2].lamp == "MAIN_R" and edges[-2].level == 0
    assert edges[-1].lamp == "MAIN_G" and edges[-1].level == 1


def test_lamps_cut_or_malformed_is_error():
    with pytest.raises(logparse.LogParseError):
        logparse.parse_lamps(LAMPS + "1600 MAIN_R 0\n")  # repeated level, not an edge
    with pytest.raises(logparse.LogParseError):
        logparse.parse_lamps(LAMPS[:-1])  # no final newline: cut last line
    with pytest.raises(logparse.LogParseError):
        logparse.parse_lamps("0 MAIN_X 1\n")
    with pytest.raises(logparse.LogParseError):
        logparse.parse_lamps("10 MAIN_R 1\n5 MAIN_R 0\n")


def test_io_parses_and_rejects_cut():
    text = ("0 STRAP0 1\n0 STRAP1 0\n11000000 BTN 1\n12000000 FAULT_ASSERT\n"
            "12020000 FAULT_CLEAR\n")
    ev = logparse.parse_io(text)
    assert [e.kind for e in ev] == ["STRAP0", "STRAP1", "BTN", "FAULT_ASSERT", "FAULT_CLEAR"]
    assert ev[2].level == 1 and ev[0].level == 1
    with pytest.raises(logparse.LogParseError):
        logparse.parse_io(text[:-1])
    with pytest.raises(logparse.LogParseError):
        logparse.parse_io("1 BTN maybe\n")


def _frame(addr, ftype, payload=b""):
    body = bytes([addr, ftype, len(payload)]) + payload
    c = logparse.crc16_ccitt_false(body)
    return body + c.to_bytes(2, "big")


def test_bus_parses_crc_and_rejects_cut_and_bad_flag():
    f = _frame(0x0F, 0x02, b"\x00")
    ok = f"{1234} centre {f.hex()} crc_ok=1\n"
    frames = logparse.parse_bus(ok)
    assert frames[0].t_us == 1234 and frames[0].crc_ok and frames[0].data == f
    # a cut hex line
    with pytest.raises(logparse.LogParseError):
        logparse.parse_bus(ok[:-1])
    # crc flag disagrees
    with pytest.raises(logparse.LogParseError):
        logparse.parse_bus(f"1234 centre {f.hex()} crc_ok=0\n")
    # length header says more bytes than present
    with pytest.raises(logparse.LogParseError):
        logparse.parse_bus("1234 centre 0f0202\n")


def test_centre_parses_and_rejects_cut():
    text = "SMOKE CENTRE boot at=0\nCENTRE SYNC n=0 at=500 cyc0=84000000 cyc1=84000000\n"
    ev = logparse.parse_centre(text)
    assert len(ev) == 1 and ev[0].kind == "SYNC" and ev[0].t_at_ms == 500
    with pytest.raises(logparse.LogParseError):
        logparse.parse_centre(text[:-1])
    with pytest.raises(logparse.LogParseError):
        logparse.parse_centre("CENTRE SYNC n=x\n")