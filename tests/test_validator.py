"""The validator's mapping of a twin's output directory through cg_checks and the check table."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import checks
import grade
import twin_run

ROOT = Path(__file__).resolve().parents[1]
NODES = ("scada", "panel", "fridge", "rack")


@pytest.fixture(scope="module")
def passing(tmp_path_factory):
    out = tmp_path_factory.mktemp("l2_poll-s1")
    binary = twin_run.build(ROOT / "accepted" / "l2_poll", tmp_path_factory.mktemp("twin-build"))
    assert twin_run.run(binary, 1, 2, out) == []
    return out


def copy_out(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


def test_a_passing_twin_output_passes_every_run_check(passing, tmp_path):
    code, results = grade.judge_output(passing, 2, tmp_path / "graded")
    assert code == 0
    run = {c["id"]: c for c in results._checks if c["id"] in checks.RUN_CHECKS}
    assert set(run) == set(checks.RUN_CHECKS)
    assert all(c["passed"] is True for c in run.values()), {k: v for k, v in run.items() if not v["passed"]}


def test_a_trusted_log_cut_in_the_middle_is_void(passing, tmp_path):
    out = copy_out(passing, tmp_path / "out")
    lines = (out / "fridge.log").read_text().splitlines()
    (out / "fridge.log").write_text("\n".join(lines[: len(lines) // 2]) + "\n")
    code, _results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 3
    doc = json.loads((tmp_path / "graded" / "results.json").read_text())
    assert doc["void"] is True and doc["verdict"] == "void"
    assert doc["infrastructure_error"]["text"]


def test_without_the_gateway_frames_every_run_check_fails(passing, tmp_path):
    out = copy_out(passing, tmp_path / "out")
    for node in ("scada", "panel"):
        kept = [line for line in (out / f"{node}.log").read_text().splitlines()
                if not (line.split()[1:2] == ["RX"] if len(line.split()) > 1 else False)]
        (out / f"{node}.log").write_text("\n".join(kept) + "\n")
    for node in ("fridge", "rack"):
        kept = [line for line in (out / f"{node}.log").read_text().splitlines()
                if line.split()[1:2] not in (["RX"], ["TX"], ["REQ"])]
        (out / f"{node}.log").write_text("\n".join(kept) + "\n")
    code, results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 1
    failed = {c["id"] for c in results._checks if c["passed"] is False}
    assert failed == set(checks.RUN_CHECKS), sorted(set(checks.RUN_CHECKS) - failed)


def test_every_failure_carries_expected_actual_and_at(passing, tmp_path):
    out = copy_out(passing, tmp_path / "out")
    path = out / "scada.log"
    lines = path.read_text().splitlines()
    at = next(i for i, line in enumerate(lines) if " RX " in line)
    del lines[at]
    path.write_text("\n".join(lines) + "\n")
    code, results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 1
    failed = [c for c in results._checks if c["passed"] is False]
    assert failed
    for check in failed:
        assert check["expected"] and check["actual"] and check["at"], check


def test_the_check_table_has_every_requirement_once_and_names_the_levels():
    seen = {}
    for ident, (_group, _w1, _w2, _title, reqs) in checks.TABLE.items():
        for rid in reqs:
            assert rid not in seen, f"{rid} in {seen[rid]} and {ident}"
            seen[rid] = ident
    assert set(seen) == {f"R{i}" for i in range(1, 23)}
    assert set(checks.RUN_CHECKS) <= set(checks.TABLE)
    assert set(checks.baseline(1)) <= set(checks.ids_at(1))
    assert set(checks.baseline(2)) <= set(checks.ids_at(2))
    text = (ROOT / "scenario.yaml").read_text()
    for ident in checks.TABLE:
        assert f"  - {ident}\n" in text
    assert "evidence_files:\n  - scada.log\n  - panel.log\n  - fridge.log\n  - rack.log\n  - frames.txt\n" in text

def test_the_matrix_switch_is_cg_run_anyway_and_a_graded_run_records_empty(passing, tmp_path):
    source = (ROOT / "trusted" / "tools" / "grade.py").read_text()
    assert 'os.environ.get("CG_RUN_ANYWAY") == "1"' in source
    assert 'run_info(matrix_only="CG_RUN_ANYWAY=1: a red host suite does not end this run"' in source
    code, _results = grade.judge_output(passing, 2, tmp_path / "graded")
    assert code == 0
    doc = json.loads((tmp_path / "graded" / "results.json").read_text())
    assert doc["run"]["matrix_only"] == ""

def test_the_margins_name_the_image_they_were_measured_on_and_the_prediction_is_recorded():
    doc = json.loads((ROOT / "docs" / "margins.json").read_text())
    assert doc["image"] == ["coldgate:cg15-l1", "coldgate:cg15-l2"]
    assert doc["commit"] == "b82e1e48"
    renode = [row for row in doc["margins"] if row["drawn"].startswith("Renode, seeds")]
    assert renode and all(row["draws"] == 3 for row in renode)
    prediction = (ROOT / "docs" / "cg12-prediction.md").read_text()
    for label in ("reference@s1", "reference@s1-again", "starter@s1", "silent@s1"):
        assert label in prediction
