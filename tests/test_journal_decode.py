from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JOURNAL_PATH = ROOT / "docker/scripts/ghosttag_journal.py"
VALIDATOR = ROOT / "docker/scripts/validate_swarm.py"


def load_journal():
    spec = importlib.util.spec_from_file_location("ghosttag_journal_test", JOURNAL_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


j = load_journal()


def blank():
    return j.empty_journal()


def put(journal, page, slot, raw):
    j.put_slot(journal, page, slot, raw)


def test_committed_record_decodes_and_leases_next_epoch() -> None:
    journal = blank()
    # The worked 40-byte record of problem.md (fixture seed 0x0123456789abcdef).
    raw = bytes.fromhex(
        "52545347010000001000000000000000"
        "2f2d376277c71283d38c7c5bf0ed5f11"
        "3dda2e28ed1711c0"
    )
    put(journal, 0, 0, raw)
    scan = j.scan_journal(bytes(journal))
    assert scan.newest is not None
    assert (scan.newest.page, scan.newest.slot) == (0, 0)
    assert scan.newest.generation == 1
    assert scan.newest.resume_epoch == 16
    assert scan.newest.erase_count == 0
    assert scan.newest.key == bytes.fromhex("2f2d376277c71283d38c7c5bf0ed5f11")
    assert scan.uncertain is False
    expected = j.expected_boot(scan)
    assert expected == {
        "epoch": 16,
        "lease_end": 32,
        "generation": 2,
        "recovered": True,
        "resume_epoch": 32,
    }


def test_torn_body_after_committed_record_is_uncertain() -> None:
    journal = blank()
    put(journal, 0, 0, j.make_record(1, 16, 0, b"\x22" * 16))
    put(journal, 0, 1, j.make_record(2, 32, 0, b"\x33" * 16)[:20] + b"\xff" * 20)
    scan = j.scan_journal(bytes(journal))
    assert scan.newest is not None and scan.newest.generation == 1
    assert scan.uncertain is True
    expected = j.expected_boot(scan)
    assert expected["epoch"] == 48
    assert expected["lease_end"] == 64
    assert expected["recovered"] is True
    summary = j.record_summary(scan)
    assert "page 0 slot 1" in summary
    assert "two-lease skip" in summary


def test_torn_commit_after_committed_record_is_uncertain() -> None:
    journal = blank()
    put(journal, 0, 0, j.make_record(1, 16, 0, b"\x22" * 16))
    put(journal, 0, 1, j.make_record(2, 32, 0, b"\x33" * 16, commit=False))
    scan = j.scan_journal(bytes(journal))
    assert scan.newest is not None and scan.newest.generation == 1
    assert scan.uncertain is True
    info = scan.slots[(0, 1)]
    assert info.commit == 0xFFFFFFFF
    assert "commit" in info.reason
    assert j.expected_boot(scan)["epoch"] == 48


def test_rollover_case_last_slot_and_other_page_slot_zero() -> None:
    journal = blank()
    for slot in range(101):
        put(journal, 0, slot, j.make_record(0, 16 + slot, 0, b"\x11" * 16))
    put(journal, 0, 101, j.make_record(1, 1632, 0, b"\x44" * 16))
    clean = j.scan_journal(bytes(journal))
    assert clean.newest is not None
    assert (clean.newest.page, clean.newest.slot) == (0, 101)
    assert clean.newest.generation == 1
    assert clean.uncertain is False
    assert j.expected_boot(clean)["epoch"] == 1632

    put(
        journal,
        1,
        0,
        j.make_record(2, 1648, 0, b"\x55" * 16, commit=False),
    )
    torn = j.scan_journal(bytes(journal))
    assert torn.uncertain is True
    assert j.expected_boot(torn)["epoch"] == 1664
    assert j.expected_boot(torn)["lease_end"] == 1680

    put(journal, 1, 0, j.make_record(2, 1648, 0, b"\x55" * 16))
    newer = j.scan_journal(bytes(journal))
    assert newer.newest is not None
    assert (newer.newest.page, newer.newest.slot) == (1, 0)
    assert newer.newest.generation == 2
    assert newer.uncertain is False
    assert j.expected_boot(newer)["epoch"] == 1648


def test_empty_journal_is_a_fresh_boot() -> None:
    scan = j.scan_journal(bytes(blank()))
    assert scan.newest is None
    assert scan.uncertain is False
    expected = j.expected_boot(scan)
    assert expected == {
        "epoch": 0,
        "lease_end": 16,
        "generation": 1,
        "recovered": False,
        "resume_epoch": 16,
    }


def test_two_byte_marker_is_not_a_record() -> None:
    journal = blank()
    journal[0] = 0x00
    journal[4] = 0x00
    scan = j.scan_journal(bytes(journal))
    assert scan.newest is None
    assert scan.uncertain is True
    expected = j.expected_boot(scan)
    assert expected["epoch"] == 32
    assert expected["lease_end"] == 48
    assert expected["recovered"] is True
    summary = j.record_summary(scan)
    assert "page 0 slot 0" in summary
    assert "no committed record" in summary


def _dump_lines(name: str):
    data = bytes(blank())
    lines = [f"{name}-BEGIN", "["]
    for offset in range(0, len(data), 16):
        chunk = data[offset : offset + 16]
        lines.append(", ".join(f"0x{byte:02x}" for byte in chunk) + ",")
    lines.append("]")
    lines.append(f"{name}-END")
    return lines


def _write_flash(renode: Path, reset: bytes, end: bytes) -> None:
    def emit(marker: str, data: bytes):
        lines = [f"{marker}-BEGIN", "["]
        for offset in range(0, len(data), 16):
            chunk = data[offset : offset + 16]
            lines.append(", ".join(f"0x{byte:02x}" for byte in chunk) + ",")
        lines.append("]")
        lines.append(f"{marker}-END")
        return lines

    lines = emit("GT20-JOURNAL-RESET", reset) + emit("GT20-JOURNAL-END", end)
    renode.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_validator(output: Path):
    env = os.environ.copy()
    env.update({"OUTPUT_DIR": str(output), "TAG_COUNT": "1", "GATEWAY_COUNT": "1"})
    result = subprocess.run(
        [sys.executable, str(VALIDATOR)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    return result, json.loads((output / "validation.json").read_text(encoding="utf-8"))


def test_validator_rejects_marker_journal_and_names_slot_and_epoch(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    marker = bytes(blank())
    marker = bytearray(marker)
    marker[0] = 0
    marker[4] = 0
    _write_flash(output / "renode.log", bytes(marker), bytes(marker))
    (output / "gateway-0.log").write_text(
        "GHOST_GATEWAY_READY gateway=0 sector=0 fleet=1\n"
        "GHOST_SIGHT gateway=0 tag=1 sector=0 epoch=0 eid=0000000000000000 first=1\n"
        "GHOST_SIGHT gateway=0 tag=1 sector=0 epoch=100 eid=1111111111111111 rotated=1\n"
        "GHOST_SUMMARY gateway=0 sector=0 unique=1 valid=2 rotations=1 rogues=1 replays=0\n",
        encoding="utf-8",
    )
    (output / "tag-sample.log").write_text(
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        "GHOST_ENERGY epoch=0 advertisements=1 writes=2 erases=0 units=17\n"
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=100 lease_end=116 generation=2 recovered=1\n"
        "GHOST_ENERGY epoch=100 advertisements=1 writes=2 erases=0 units=33\n",
        encoding="utf-8",
    )
    _, validation = _run_validator(output)
    recovery = next(
        check
        for check in validation["checks"]
        if check["label"] == "power-cut recovery never reuses a ratchet epoch"
    )
    assert recovery["passed"] is False
    assert "page 0 slot 0 is not a record" in recovery["detail"]
    assert "expected epoch=32" in recovery["detail"]


def test_validator_accepts_trusted_torn_slot_and_gateway_witness(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    record1 = j.make_record(1, 16, 0, j.ratchet_from_seed(7, 16))
    reset = blank()
    put(reset, 0, 0, record1)
    put(reset, 0, 1, j.make_record(2, 32, 0, b"\x33" * 16)[:18] + b"\xff" * 22)
    end = blank()
    put(end, 0, 0, record1)
    put(end, 0, 1, j.make_record(2, 64, 0, j.ratchet_from_seed(7, 64)))
    _write_flash(output / "renode.log", bytes(reset), bytes(end))
    key48 = j.ratchet_from_seed(7, 48)
    eid48 = j.payload_eid(key48, 48, 0)
    (output / "gateway-0.log").write_text(
        "GHOST_GATEWAY_READY gateway=0 sector=0 fleet=1\n"
        "GHOST_SIGHT gateway=0 tag=1 sector=0 epoch=0 eid=0000000000000000 first=1\n"
        f"GHOST_SIGHT gateway=0 tag=1 sector=0 epoch=48 eid={eid48:016x} rotated=1\n"
        "GHOST_SUMMARY gateway=0 sector=0 unique=1 valid=2 rotations=1 rogues=1 replays=0\n",
        encoding="utf-8",
    )
    (output / "tag-sample.log").write_text(
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        "GHOST_ENERGY epoch=0 advertisements=1 writes=2 erases=0 units=17\n"
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=48 lease_end=64 generation=2 recovered=1\n"
        "GHOST_ENERGY epoch=48 advertisements=1 writes=2 erases=0 units=33\n",
        encoding="utf-8",
    )
    _, validation = _run_validator(output)
    recovery = next(
        check
        for check in validation["checks"]
        if check["label"] == "power-cut recovery never reuses a ratchet epoch"
    )
    assert recovery["passed"] is True, recovery["detail"]
    assert "page 0 slot 0" in recovery["detail"]
    assert "two-lease skip" in recovery["detail"]
    energy = next(
        check
        for check in validation["checks"]
        if check["label"] == "flash and advertising energy stays within budget"
    )
    assert energy["passed"] is True, energy["detail"]
    assert "trusted units=33/80" in energy["detail"]