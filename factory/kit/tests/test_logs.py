from __future__ import annotations

from pathlib import Path

from labkit.logs import events, parse_kv, read_lines


def test_parse_kv_converts_ints_hex_floats_and_quoted_strings() -> None:
    parsed = parse_kv('seq=4 temp=-12.5 addr=0x1f name="tank A" bare period=1.0')

    assert parsed == {"seq": 4, "temp": -12.5, "addr": 31, "name": "tank A", "period": 1.0}


def test_events_match_whole_prefix_token_only() -> None:
    lines = [
        "PLC_POLL seq=1",
        "PLC_POLLX seq=2",
        "poll PLC_POLL seq=3 timeout=1",
        "XPLC_POLL seq=4",
        "PLC_POLL seq=5 name=\"tank A\"",
    ]

    found = events(lines, "PLC_POLL")

    assert found == [
        {"seq": 1, "_line": 0},
        {"seq": 3, "timeout": 1, "_line": 2},
        {"seq": 5, "name": "tank A", "_line": 4},
    ]


def test_read_lines_strips_ansi_and_carriage_returns(tmp_path: Path) -> None:
    log = tmp_path / "uart.log"
    log.write_bytes(b"\x1b[32mok\x1b[0m\r\nplain\n\n")
    sourced_lines = read_lines(log)

    assert sourced_lines == ["ok", "plain", ""]
    assert read_lines(tmp_path / "missing.log") == []