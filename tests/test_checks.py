"""checks.table and the wrapper around judge.judge on the committed flown excerpt."""
import gzip
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(ROOT / "trusted" / "native"))
sys.path.insert(0, str(KIT))

import checks  # noqa: E402
import panel  # noqa: E402

DATA = Path(__file__).parent / "data"


def excerpt():
    with gzip.open(DATA / "l1s1-flown.panel.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    return lines, json.loads((DATA / "l1s1.plan.json").read_text())


def test_table_levels_weights_and_reading_order():
    assert [r["id"] for r in checks.table(1)] == [
        "build", "host-tests", "run-completes", "encoder", "step", "status", "alarm", "priority"]
    assert [r["id"] for r in checks.table(2)] == [
        "build", "host-tests", "run-completes", "encoder", "step", "status", "priority",
        "onset", "hysteresis", "spike", "latch", "ack", "silence", "resound", "buzzer", "lamp"]
    assert sum(r["weight"] for r in checks.table(1)) == 16
    assert sum(r["weight"] for r in checks.table(2)) == 35
    for level in (1, 2):
        for row in checks.table(level):
            assert set(row) == {"id", "title", "group", "weight"}
            assert row["group"] in ("build", "functional", "robustness")
            assert row["weight"] == panel.WEIGHT[row["id"]]
            assert row["title"]
    assert checks.ids(1) == tuple(r["id"] for r in checks.table(1))
    assert checks.ids(2) == tuple(r["id"] for r in checks.table(2))


def test_wrapper_passes_the_flown_excerpt():
    lines, plan = excerpt()
    rows, verdict, why = checks.rows(lines, plan)
    assert verdict == "pass" and why == ""
    assert [r["id"] for r in rows] == list(panel.CHECKS1)
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_wrapper_void_on_excerpt_cut_at_100_lines():
    lines, plan = excerpt()
    rows, verdict, why = checks.rows(lines[:100], plan)
    assert verdict == "void" and rows == [] and why


def test_wrapper_failure_detail_names_first_event_and_time():
    lines, plan = excerpt()
    silent = [x for x in lines if " D " not in x and " BZ " not in x and " LAMP " not in x]
    rows, verdict, why = checks.rows(silent, plan)
    assert verdict == "fail" and why == ""
    by_id = {r["id"]: r for r in rows}
    assert by_id["run-completes"]["ok"]
    assert not by_id["encoder"]["ok"]
    assert "t=" in by_id["encoder"]["detail"]


def test_record_skips_run_completes_and_uses_table_metadata(tmp_path):
    from labkit import Results
    lines, plan = excerpt()
    results = Results("medpanel", "MedPanel")
    verdict, why = checks.record(results, lines, plan, 1)
    assert verdict == "pass" and why == ""
    doc = results.to_dict()
    by_id = {c["id"]: c for c in doc["checks"]}
    assert "run-completes" not in by_id
    assert list(by_id) == ["encoder", "step", "status", "alarm", "priority"]
    for id_, row in by_id.items():
        group, weight, title = checks.TABLE[id_]
        assert row["group"] == group and row["weight"] == weight and row["title"] == title
    assert results.write(tmp_path) == 0