from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JOURNAL_PATH = ROOT / "docker/scripts/ghosttag_journal.py"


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
