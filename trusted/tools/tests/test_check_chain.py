"""check_chain.py against small synthetic chain logs.

    python3 -m pytest -q -p no:cacheprovider trusted/tools/tests

A clean two-hop chain (n1 and n2 forwarding a PING and its answer, a READ_ALL answer growing
on the way up) passes; every test breaks one thing: a missing address, a missing answer, a late
forward.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import check_chain  # noqa: E402

UNITS = (1, 2, 3, 4)
AUTO_ADDRESS = check_chain.AUTO_ADDRESS
PING = check_chain.PING
READ_ALL = check_chain.READ_ALL
HOLD_SLACK = 100


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def frame(cmd: int, addr: int, payload: bytes = b"") -> str:
    body = bytes([len(payload) + 2, cmd, addr]) + payload
    crc = crc16(body)
    return (b"\xa5" + body + bytes([crc >> 8, crc & 0xFF])).hex()


def ev(where: str, _line: str, t_us: int, cmd: int, addr: int, payload: bytes = b"") -> str:
    return f"{where} t_us={t_us} {frame(cmd, addr, payload)}"


def clean_logs() -> dict[int, list[str]]:
    """A 2-ms chain: AUTO_ADDRESS walks n1..n4, PING 2 is forwarded n1->n2 and answered back,
    the READ_ALL answer carries records 4..1 up to n1."""
    rec = {unit: bytes([unit] + [0] * 14) for unit in UNITS}
    logs: dict[int, list[str]] = {unit: [] for unit in UNITS}
    logs[1] = ["...", "ADDRESSED",
               ev("RX UP", "UP", 1_000_000, AUTO_ADDRESS, 0, b"\x01"),
               ev("TX DOWN", "DOWN", 1_000_200, AUTO_ADDRESS, 0, b"\x02"),
               ev("RX UP", "UP", 1_100_000, PING, 2, b"\x00"),
               ev("TX DOWN", "DOWN", 1_100_200, PING, 2, b"\x01"),
               ev("RX DOWN", "DOWN", 1_101_000, 0x80 | PING, 2, b"\x02"),
               ev("TX UP", "UP", 1_101_200, 0x80 | PING, 2, b"\x02"),
               ev("RX UP", "UP", 1_200_000, READ_ALL, 0),
               ev("TX DOWN", "DOWN", 1_200_200, READ_ALL, 0),
               ev("RX DOWN", "DOWN", 1_202_000, 0x80 | READ_ALL, 4, rec[4] + rec[3] + rec[2]),
               ev("TX UP", "UP", 1_202_200, 0x80 | READ_ALL, 4, rec[4] + rec[3] + rec[2] + rec[1])]
    logs[2] = ["ADDRESSED",
               ev("RX UP", "UP", 1_000_200, AUTO_ADDRESS, 0, b"\x02"),
               ev("TX DOWN", "DOWN", 1_000_400, AUTO_ADDRESS, 0, b"\x03"),
               ev("RX UP", "UP", 1_100_200, PING, 2, b"\x01"),
               ev("TX UP", "UP", 1_100_400, 0x80 | PING, 2, b"\x02"),
               ev("RX UP", "UP", 1_200_200, READ_ALL, 0),
               ev("TX DOWN", "DOWN", 1_200_400, READ_ALL, 0),
               ev("RX DOWN", "DOWN", 1_201_800, 0x80 | READ_ALL, 4, rec[4] + rec[3]),
               ev("TX UP", "UP", 1_202_000, 0x80 | READ_ALL, 4, rec[4] + rec[3] + rec[2])]
    logs[3] = ["ADDRESSED",
               ev("RX UP", "UP", 1_000_400, AUTO_ADDRESS, 0, b"\x03"),
               ev("TX DOWN", "DOWN", 1_000_600, AUTO_ADDRESS, 0, b"\x04"),
               ev("RX UP", "UP", 1_200_400, READ_ALL, 0),
               ev("TX DOWN", "DOWN", 1_200_600, READ_ALL, 0),
               ev("RX DOWN", "DOWN", 1_201_600, 0x80 | READ_ALL, 4, rec[4]),
               ev("TX UP", "UP", 1_201_800, 0x80 | READ_ALL, 4, rec[4] + rec[3])]
    logs[4] = ["ADDRESSED",
               ev("RX UP", "UP", 1_000_600, AUTO_ADDRESS, 0, b"\x04"),
               ev("TX UP", "UP", 1_000_800, 0x80 | AUTO_ADDRESS, 4, b"\x04"),
               ev("RX UP", "UP", 1_200_600, READ_ALL, 0),
               ev("TX UP", "UP", 1_200_800, 0x80 | READ_ALL, 4, rec[4])]
    logs[1] = [line for line in logs[1] if line != "..."]
    logs[0] = [f"RSP cmd=6 addr={unit} st={unit}" for unit in UNITS]
    return logs


def write_logs(tmp_path: Path, logs: dict[int, list[str]]) -> Path:
    dump = tmp_path / "dump"
    dump.mkdir()
    for unit, lines in logs.items():
        (dump / f"n{unit}.log").write_text("\n".join(lines) + "\n")
    return dump


def run_checker(dump: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    sys.argv = ["check_chain.py", str(dump)]
    code = check_chain.main()
    return code, capsys.readouterr().out


def test_clean_chain_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run_checker(write_logs(tmp_path, clean_logs()), capsys)
    assert code == 0, out
    assert "hop_hold:" in out and "0 outside" in out


def test_addressed_fails_when_a_cmu_is_not_addressed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    logs = clean_logs()
    logs[3] = [line for line in logs[3] if line != "ADDRESSED"]
    code, out = run_checker(write_logs(tmp_path, logs), capsys)
    assert code == 1 and "addressed n3: 0 ADDRESSED lines" in out


def test_ping_fails_without_an_answer(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    logs = clean_logs()
    logs[0] = []
    code, out = run_checker(write_logs(tmp_path, logs), capsys)
    assert code == 1 and "ping 2: no answer with counter 2" in out


def test_hop_hold_fails_when_a_forward_is_late(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    logs = clean_logs()
    kept = ev("TX DOWN", "DOWN", 1_100_200, PING, 2, b"\x01")
    moved = ev("TX DOWN", "DOWN", 1_100_200 + HOLD_SLACK, PING, 2, b"\x01")
    logs[1] = [moved if line == kept else line for line in logs[1]]
    code, out = run_checker(write_logs(tmp_path, logs), capsys)
    assert code == 1 and "hop_hold" in out and "outside 200-260" in out