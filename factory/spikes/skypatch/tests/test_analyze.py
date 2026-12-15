"""analyze.py on small hand-written logs; no Renode, no labkit needed beyond logs.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import analyze  # noqa: E402

MARK = "MARK"
BOOT_MARK_PREFIX = 0x600D0000


def app(time_us: int, body: str) -> str:
    return f"t_us={time_us} {body}"


def run_dir(root: Path, name: str, lines: list[str], wall_ms: int = 1000) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    (directory / "n0.log").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    (directory / "time.json").write_text(json.dumps({"wall_ms": wall_ms, "exit_code": 0}))
    return directory


def mark(value: int) -> list[str]:
    return [MARK, f"2001FFF0 {value:08X}"]


def dump_rows(start: int, data: bytes) -> list[str]:
    return [f"{start + at:08X}: " + " ".join(f"{byte:02X}" for byte in data[at:at + 16])
            for at in range(0, len(data), 16)]


def pattern_bytes(start: int, length: int) -> bytes:
    return bytes((offset * 7 + 3) & 0xFF for offset in range(start, start + length))


def flash_run(root: Path) -> Path:
    return run_dir(root, "flash1", [
        app(2000, "erase sector=1 len=16384 rc=0 dur_us=300 cycles=50400"),
        app(3000, "erase sector=5 len=131072 rc=0 dur_us=400 cycles=67200"),
        app(4000, "write chunk=0 rc=0 dur_us=50 cycles=8400"),
        app(9000, "readback mismatches=0"),
        app(9100, "byte_0to1 first_rc=0 second_rc=-5 byte=0x00"),
        app(9200, "byte_1to0 rc=0"),
        app(9300, "off_partition low_rc=0 high_rc=-22"),
    ])


def test_erase_duration_and_return_code_are_reported(tmp_path: Path) -> None:
    flash_run(tmp_path)

    result = analyze._flash_events_run(tmp_path)["erase"]

    assert [entry["sector"] for entry in result] == [1, 5]
    assert result[1]["dur_us"] == 400
    assert result[1]["rc"] == 0


def test_zero_bit_set_without_erase_reports_both_returns(tmp_path: Path) -> None:
    flash_run(tmp_path)

    result = analyze._flash_events_run(tmp_path)

    assert result["byte_zero_then_one"] == {"first_rc": 0, "second_rc": -5, "byte_after": 0x00}
    assert result["byte_one_then_zero_rc"] == 0


def test_pattern_bytes_of_the_victim_chunk_are_counted(tmp_path: Path) -> None:
    cell = bytearray(b"\xff" * 512)
    cell[0:4] = (41).to_bytes(4, "little")
    lines = [
        app(1_001_000, "CHUNK 40"),
        *dump_rows(analyze.SELECTOR_ADDR + 41 * 512, bytes(cell)),
        "CUT_AT",
        app(2_002_000, "APP slot=A t_us=2000 exp=5"),
        app(2_100_000, "readback generations=3 bad_words=0"),
        app(2_101_000, "first_nonpattern=256 violations=6 gen_last=41"),
    ]
    run_dir(tmp_path, "cut", lines)

    result = analyze.q2(tmp_path)

    assert result["victim_chunk"] == 41
    assert result["victim_pattern_violations"] == 512 - 4
    assert result["reset_while_programming"] is True


def test_partly_blank_victim_chunk_names_its_blank_bytes(tmp_path: Path) -> None:
    lines = [
        app(1_000_000, "CHUNK 7"),
        *dump_rows(analyze.SELECTOR_ADDR + 8 * 512, b"\xff" * 64),
        "CUT_AT",
        app(2_002_000, "APP slot=A t_us=2000 exp=5"),
    ]
    run_dir(tmp_path, "cut", lines)

    result = analyze.q2(tmp_path)

    assert result["victim_chunk"] == 8
    assert result["victim_pattern_violations"] == 508
    assert "64 bytes" in result["note_victim"]


def test_ram_canary_is_read_after_the_cut_marker(tmp_path: Path) -> None:
    run_dir(tmp_path, "cut", [
        app(1_000_000, "ram_canary set=0x5a17cafe"),
        app(1_001_000, "CHUNK 3"),
        "CUT_AT",
        "CANARY 0x2001FFE0",
        "2001FFE0 00000000",
        *dump_rows(analyze.SELECTOR_ADDR + 4 * 512, pattern_bytes(4 * 512, 512)),
        app(2_000_000, "readback generations=0 bad_words=0"),
    ])

    result = analyze.q2(tmp_path)

    assert result["ram_canary_set"] == 0x5A17CAFE
    assert result["ram_canary_after_reset"] == 0
    assert result["flash_kept"] is False


def boot_lines(slot_char: int, ticks: list[int]) -> list[str]:
    """A good chain boot: bootloader mark, app mark with the slot, then the 1 s ticks."""
    lines = [app(1000, "APP slot=%c t_us=1000 exp=3" % slot_char)]
    lines += mark(BOOT_MARK_PREFIX | 0x4000)
    lines += mark(0xA11C0000 | slot_char)
    lines += [app(1_000_000 * (n + 1), f"TICK {n}") for n in range(1, len(ticks) + 1)]
    return lines


def test_boot_and_app_marks_are_split_by_class(tmp_path: Path) -> None:
    run_dir(tmp_path, "boot", ["0x08000000"] + boot_lines(ord("A"), [1, 2]))

    result = analyze.q3(tmp_path)["boot"]

    assert result["before_reset"]["bootloader_marks"] == 1
    assert result["before_reset"]["marks"] == ["0x600D4000", "0xA11C0041"]
    assert result["before_reset"]["tick_spacing_ms"] == [1000.0]
    assert result["before_reset"]["app_slots"] == ["A"]
    assert result["after_reset"] == {"status": "no reset"}


def test_boot_after_the_cut_reads_the_selector_slot(tmp_path: Path) -> None:
    lines = boot_lines(ord("A"), [1])
    lines += ["RESET_AT", "machine Reset", "08004000 00000001", "0x08000000"]
    lines += boot_lines(ord("B"), [1, 2])
    run_dir(tmp_path, "bootB", lines)

    result = analyze.q3(tmp_path)["bootB"]

    assert result["reset_seen"] is True
    assert result["after_reset"]["app_slots"] == ["B"]
    assert result["after_reset"]["bootloader_marks"] == 2


def test_probe_methods_get_their_response_size(tmp_path: Path) -> None:
    data = bytes(range(32))
    run_dir(tmp_path, "evidence", [
        "RUN_BEGIN evidence",
        "STM32F4_FlashController fields",
        "Q4_BEGIN ReadBytes",
        *dump_rows(0x08004000, data),
        "Q4_END ReadBytes",
        "Q4_BEGIN ReadDoubleWord",
        "0x08004000: 0x12345678",
        "Q4_END ReadDoubleWord",
        "RUN_END evidence",
    ], wall_ms=7000)
    run_dir(tmp_path, "evidence5", ["RUN_BEGIN evidence", "RUN_END evidence"], wall_ms=21000)

    result = analyze.q4(tmp_path)

    assert result["methods"][0]["response_bytes"] == 32
    assert result["methods"][0]["row_format"] == "AABBCCDD: XX XX ..."
    assert result["help_sysbus_flash"] == ["STM32F4_FlashController fields"]
    assert result["wall_one_machine_ms"] == 7000
    assert result["five_over_one"] == 3.0


def test_boot_budget_adds_hash_and_verify(tmp_path: Path) -> None:
    run_dir(tmp_path, "crypto", [
        app(1000, "sha256 bytes=61440 rc=0 digest_match=1 cycles=100 dur_us=2000000"),
        app(3000, "ecdsa_p256 key_rc=0 verify_rc=0 cycles=100 dur_us=4000000"),
    ])

    result = analyze.q5(tmp_path)

    assert result["ecdsa_p256"]["verify_rc"] == 0
    assert result["boot_budget"] == {"sha_plus_verify_s": 6.0, "five_stations_s": 30.0}


def test_missing_run_is_reported_not_invented(tmp_path: Path) -> None:
    result = analyze.analyze(tmp_path)

    assert result["q1_flash"] == {"status": "not measured", "reason": "no flash run"}
    assert result["q4_evidence"]["status"] == "not measured"
    assert result["q5_crypto"]["status"] == "not measured"