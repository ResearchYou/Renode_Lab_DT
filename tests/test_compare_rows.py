"""compare_rows.py: judge.json failed lists against EXPECTED always= rows without host-tests."""
from __future__ import annotations

import json
from pathlib import Path

import compare_rows

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "trusted" / "mutations" / "EXPECTED"


def _row(root: Path, name: str, seed: int, failed, void=None, verdict="fail"):
    d = root / f"{name}-s{seed}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "judge.json").write_text(json.dumps(
        {"code": 1, "verdict": verdict, "failed": failed, "void": void or []}), encoding="utf-8")


def test_matching_rows_ignore_host_tests_and_order(tmp_path):
    # prom_crc_unchecked fails prom-crc (and host-tests is not a board check)
    for seed in (1, 2):
        _row(tmp_path, "prom_crc_unchecked", seed, ["prom-crc", "reset-timing"][:1])
    res = compare_rows.compare_rows(tmp_path, EXPECTED.read_text(encoding="utf-8"))
    assert res["ok"], res["mismatches"]
    assert res["flown"] == 2 and res["rows"] == 1


def test_host_tests_in_failed_is_ignored(tmp_path):
    for seed in (1, 2):
        _row(tmp_path, "prom_crc_unchecked", seed, ["host-tests", "prom-crc"])
    res = compare_rows.compare_rows(tmp_path, EXPECTED.read_text(encoding="utf-8"))
    assert res["ok"], res["mismatches"]


def test_extra_or_missing_check_is_a_mismatch(tmp_path):
    _row(tmp_path, "prom_crc_unchecked", 1, ["prom-crc"])
    _row(tmp_path, "prom_crc_unchecked", 2, ["prom-crc", "protocol"])
    res = compare_rows.compare_rows(tmp_path, EXPECTED.read_text(encoding="utf-8"))
    assert not res["ok"]
    assert any("protocol" in m for m in res["mismatches"])


def test_missing_seed_unknown_row_and_void_are_mismatches(tmp_path):
    _row(tmp_path, "prom_crc_unchecked", 1, ["prom-crc"])
    _row(tmp_path, "not_a_row", 1, ["protocol"])
    _row(tmp_path, "no_soft_reset", 1, ["reset-timing"], void=["line-values"])
    res = compare_rows.compare_rows(tmp_path, EXPECTED.read_text(encoding="utf-8"))
    text = "\n".join(res["mismatches"])
    assert "seed 2 was not flown" in text
    assert "not_a_row" in text
    assert "void checks" in text


def test_row_directory_without_judge_json_is_a_mismatch(tmp_path):
    for seed in (1, 2):
        (tmp_path / f"no_soft_reset-s{seed}").mkdir()
    res = compare_rows.compare_rows(tmp_path, EXPECTED.read_text(encoding="utf-8"))
    assert not res["ok"]
    assert len(res["mismatches"]) == 2 and "unreadable judge.json" in res["mismatches"][0]


def test_starter_row_always_set_is_without_host_tests():
    rows = compare_rows.expected_rows(EXPECTED.read_text(encoding="utf-8"))
    assert compare_rows.expected_failed(rows, "starter_l1") == {
        "reset-timing", "identity", "prom-crc", "busy-read", "raw-one-frame",
        "line-period", "line-values", "protocol"}
    assert compare_rows.expected_failed(rows, "starter_l2") == {
        "identity", "prom-crc", "fifo-config", "fifo-drain", "fifo-overrun", "fifo-samples",
        "por-recovery", "boot-retry"}
    # a row shared by both levels with the same always= resolves without a level
    assert compare_rows.expected_failed(rows, "prom_crc_unchecked") == {"prom-crc"}
