#!/usr/bin/env python3
"""Tests for trusted/tools/margins.py: the measured fixture rows and the 33-row margins rebuild.

usage:
    python3 -m pytest -q trusted/tests/test_margins.py
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
TRUSTED = TESTS_DIR.parent
TOOLS = TRUSTED / "tools"
DOCS = TRUSTED.parent / "docs"


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


margins = _load("margins", TOOLS / "margins.py")


def test_fixture_rows_count_and_worsts() -> None:
    rows = margins.fixture_rows(TESTS_DIR / "sp18_rows.tsv")
    assert len(rows) == 25
    worst_air = max(rows, key=lambda r: r["airtime_ratio"])
    worst_data = max(rows, key=lambda r: r["data_bytes"])
    assert worst_air["seed"] == 61002 and worst_air["airtime_ratio"] == 39037 / 32768
    assert worst_data["seed"] == 61002 and worst_data["data_bytes"] == 34160


def test_proof_rows_parse_a_passing_result(tmp_path: Path) -> None:
    out = tmp_path / "p1" / "output" / "batch" / "reference@s72969" / "output"
    out.mkdir(parents=True)
    (out / "results.json").write_text(json.dumps({
        "verdict": "pass",
        "run": {"seed": 72969, "data_bytes": 34160},
        "checks": [
            {"id": "airtime", "passed": True,
             "detail": "bytes on the radio: station B (id 1) 79417 of 106496, station C (id 2) 37641 of 52428, "
                       "station A (id 3) 39055 of 52428"},
        ],
    }))
    rows = margins.proof_rows([tmp_path])
    assert rows == [{"seed": 72969, "data_bytes": 34160, "airtime_ratio": 79417 / 66560}]


def test_measured_margins_with_new_limit() -> None:
    rows = [{"seed": 1, "data_bytes": 34160, "airtime_ratio": 1.1932},
            {"seed": 2, "data_bytes": 33232, "airtime_ratio": 1.1913}]
    by_check = {r["check"]: r for r in margins.measured_margins(rows, "test rows")}
    assert by_check["resume-after-cut"]["limit"] == 49152
    assert by_check["resume-after-cut"]["worst"] == 34160
    assert by_check["resume-after-cut"]["margin"] == 0.305
    assert by_check["airtime"]["limit"] == 1.75
    assert by_check["airtime"]["worst"] == 1.1932
    assert by_check["airtime"]["margin"] == 0.318
    assert all(r["draws"] == 2 for r in by_check.values())


def test_committed_margins_are_measured_on_the_judged_image() -> None:
    """sp21-l1's own reference rows: 2 of its matrix, 22 at the seeds of the sp18 fixture, and sp19-l1's worst."""
    data = json.loads((DOCS / "margins.json").read_text())
    rows = {(r["check"], r["quantity"]): r for r in data["margins"]}
    air = rows[("airtime", "bytes of radio per byte of image, worst station")]
    cut = rows[("resume-after-cut", "DATA for station A's interrupted image")]
    assert (air["limit"], air["worst"], air["margin"], air["draws"]) == (1.75, 1.1932, 0.318, 25)
    assert air["worst_draw"] == "seed 72969"
    assert (cut["limit"], cut["worst"], cut["margin"], cut["draws"]) == (49152, 34160, 0.305, 25)
    assert "61019" in air["drawn"] and "72969" in air["drawn"]
    assert data["image"] == "renode-lab/skypatch:sp21-l1"
    assert all(r["margin"] >= 0.25 for r in data["margins"])