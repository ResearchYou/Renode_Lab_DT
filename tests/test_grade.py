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
import link  # noqa: E402

DATA = Path(__file__).parent / "data"


def excerpt():
    with gzip.open(DATA / "l1s1-excerpt.reader.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    return lines, json.loads((DATA / "l1s1-excerpt.plan.json").read_text())


def test_table_levels_and_weights():
    assert [r["id"] for r in checks.table(1)] == ["build", "host-tests", *link.CHECKS1]
    assert [r["id"] for r in checks.table(2)] == ["build", "host-tests", *link.CHECKS1, *link.CHECKS2]
    assert sum(r["weight"] for r in checks.table(1)) == 21
    assert sum(r["weight"] for r in checks.table(2)) == 43
    for row in checks.table(2):
        assert set(row) == {"id", "title", "group", "weight"}
        assert row["group"] in ("build", "functional", "robustness")


def test_wrapper_passes_the_flown_excerpt():
    lines, plan = excerpt()
    rows, verdict, why = checks.rows(lines, plan)
    assert verdict == "pass" and why == ""
    assert [r["id"] for r in rows] == list(link.CHECKS1)
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_wrapper_void_on_excerpt_cut_at_100_lines():
    lines, plan = excerpt()
    rows, verdict, why = checks.rows(lines[:100], plan)
    assert verdict == "void" and rows == [] and why


def test_wrapper_failure_detail_names_first_event_and_time():
    lines, plan = excerpt()
    silent = [x for x in lines if " RX " not in x]
    rows, verdict, why = checks.rows(silent, plan)
    assert verdict == "fail" and why == ""
    by_id = {r["id"]: r for r in rows}
    assert by_id["run-completes"]["ok"]
    assert not by_id["framing"]["ok"]
    assert "t=" in by_id["framing"]["detail"]


def test_record_skips_run_completes_and_uses_table_metadata(tmp_path):
    from labkit import Results
    lines, plan = excerpt()
    results = Results("meterlink", "MeterLink")
    verdict, why = checks.record(results, lines, plan, 1)
    assert verdict == "pass" and why == ""
    doc = results.to_dict()
    assert "run-completes" not in [c["id"] for c in doc["checks"]]
    assert len(doc["checks"]) == 6
    assert results.write(tmp_path) == 0


def test_grade_module_imports_and_script_has_end_marker(tmp_path):
    import grade
    elf = tmp_path / "fw.elf"
    elf.write_bytes(b"\x7fELF")
    plan = tmp_path / "plan.txt"
    plan.write_text("end 7900000\n")
    resc = grade.write_script(elf, plan, tmp_path, 7_900_000)
    text = resc.read_text()
    assert "ML_PEER_FINISHED" not in text
    assert "ReaderPeer.cs" in text
    assert "LABKIT-END" in text
    assert text.rstrip().splitlines()[-1] == "quit"


def test_cpu_budget_per_level_and_wall_limit():
    import grade
    assert grade.CPU_BUDGET_S == {1: 30, 2: 40}
    assert grade.WALL_LIMIT_S == 120.0
    for level, budget in grade.CPU_BUDGET_S.items():
        assert 0 < budget < grade.WALL_LIMIT_S, level


def test_grade_points_the_model_at_the_harness_and_passes_the_level_budget(tmp_path, monkeypatch):
    import grade
    assert (grade.HARNESS / "model" / "link.py").is_file()
    assert grade.os.environ["ML_HUB"] == str(grade.HARNESS / "model")
    assert Path(grade.gen_plan.link.__file__).resolve() == (grade.HARNESS / "model" / "link.py").resolve()
    for level in (1, 2):
        monkeypatch.setattr(grade, "LEVEL", level)
        (tmp_path / f"work{level}").mkdir()
        (tmp_path / f"out{level}").mkdir()
        monkeypatch.setattr(grade, "WORK", tmp_path / f"work{level}")
        monkeypatch.setattr(grade, "OUT", tmp_path / f"out{level}")
        monkeypatch.setattr(grade, "write_script", lambda *a, **k: tmp_path / "run.resc")
        seen = {}

        class Stop(Exception):
            pass

        def fake_run(*args, **kwargs):
            seen.update(kwargs)
            raise Stop()

        monkeypatch.setattr(grade, "run_renode", fake_run)
        with pytest.raises(Stop):
            grade.emulate(None, 1)
        assert seen["cpu_budget_s"] == grade.CPU_BUDGET_S[level]
        assert seen["timeout_s"] == 120.0
