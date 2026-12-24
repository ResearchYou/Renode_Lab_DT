"""lab_results.py: the declared checks agree in every place that lists them.

    python3 -m pytest -q trusted/tools/tests

Needs labkit 1.2.0: /opt/labkit in the image, else LABKIT_DIR (the directory holding `labkit/`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
ROOT = TOOLS.parent.parent
sys.path.insert(0, str(TOOLS))
for place in (os.environ.get("LABKIT_DIR"), "/opt/labkit",
              str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
    if place and (Path(place) / "labkit/results.py").is_file():
        LABKIT = place
        sys.path.insert(0, place)
        break
else:
    pytest.skip("no labkit on this host", allow_module_level=True)

import lab_results  # noqa: E402
import plc_report  # noqa: E402


def yaml_list(key: str) -> list[str]:
    text = (ROOT / "scenario.yaml").read_text()
    block = re.search(rf"^{key}:\n((?:  - .*\n)+)", text, re.MULTILINE)
    assert block, key
    return re.findall(r"  - (.*)\n", block.group(1))


def test_scenario_yaml_lists_the_checks_the_validator_reports() -> None:
    assert sorted(yaml_list("checks")) == sorted(lab_results.CHECKS)
    assert sorted(yaml_list("baseline")) == sorted(lab_results.STARTER_BASELINE)
    assert set(yaml_list("checks_core")) <= set(lab_results.CHECKS)
    # native-tests and build come from the entrypoint, the rest from plc_report.py
    assert len(plc_report.CHECKS) == len(lab_results.CHECKS) - 2


def write_dump(directory: Path, last_s: float = 29.8) -> Path:
    """Five field nodes that did their job beside a PLC that never sent a byte."""
    directory.mkdir(parents=True, exist_ok=True)
    for unit in range(1, 6):
        lines = [f"N{unit} BOOT t=117 unit={unit} faults=0x17 phase_ms=0"]
        for tick in range(20, round(last_s * 100) + 1, 20):
            lines.append(f"N{unit} STATE t={tick * 10_000} tick={tick} lvl=1500 li=1500 flow=0 fc=0 vf=0 cl=70 clt=70 "
                         f"tb=80 ast=1 pump=0 valve=1 sp=0 ds=0 ovf=0 dry=0 starts=0")
        (directory / f"n{unit}.log").write_text("\n".join(lines) + "\n")
    return directory


def judge(tmp_path: Path, dump: Path, *extra: str, report: Path = TOOLS / "plc_report.py") -> tuple[int, dict, str]:
    out = tmp_path / "out"
    done = subprocess.run(
        [sys.executable, str(TOOLS / "lab_results.py"), "--plc-report", str(report), "--dump", str(dump),
         "--output", str(out), *extra],
        env={**os.environ, "PYTHONPATH": LABKIT},
        capture_output=True, text=True, check=False)
    assert (out / "results.json").is_file(), done.stderr
    return done.returncode, json.loads((out / "results.json").read_text()), done.stdout


def test_a_silent_plc_is_a_failed_run_not_a_void_one(tmp_path: Path) -> None:
    status, doc, _ = judge(tmp_path, write_dump(tmp_path / "dump"))
    assert (status, doc["verdict"]) == (1, "fail")


def test_a_node_without_a_log_voids_the_run(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "dump")
    (dump / "n3.log").unlink()
    status, doc, stdout = judge(tmp_path, dump)
    assert (status, doc["verdict"]) == (3, "void")
    assert "field node n3 left no log" in doc["infrastructure_error"]["text"] and "VOID evidence" in stdout
    # the build was judged, nothing that reads the logs was
    assert {check["id"] for check in doc["checks"] if check["passed"] is not None} == {"native-tests", "build"}


@pytest.mark.parametrize("damage, text", [
    (lambda log: log.replace("N2 BOOT", "N2 BOO"), "did not boot"),
    (lambda log: log + "N2 RX_OVERRUN t=9000000 n=3\n", "reported RX_OVERRUN"),
    (lambda log: log[:len(log) // 2], "stopped logging the plant at"),
    (lambda log: log.replace("lvl=1500", "lvl=1400"), "disagree on lvl"),
])
def test_a_node_that_failed_voids_the_run(tmp_path: Path, damage, text: str) -> None:
    dump = write_dump(tmp_path / "dump")
    path = dump / "n2.log"
    path.write_text(damage(path.read_text()))
    status, doc, _ = judge(tmp_path, dump)
    assert (status, doc["verdict"]) == (3, "void")
    assert text in doc["infrastructure_error"]["text"]


def test_one_sample_that_differs_between_two_copies_is_no_problem(tmp_path: Path) -> None:
    """A write can land between the STATE lines two nodes print for the same tick."""
    dump = write_dump(tmp_path / "dump")
    path = dump / "n2.log"
    path.write_text(path.read_text().replace("tick=1000 lvl=1500 li=1500 flow=0 fc=0 vf=0 cl=70 clt=70 tb=80 ast=1 pump=0",
                                             "tick=1000 lvl=1500 li=1500 flow=0 fc=0 vf=0 cl=70 clt=70 tb=80 ast=1 pump=1"))
    assert "pump=1" in path.read_text()
    assert judge(tmp_path, dump)[0] == 1


def test_a_check_that_raises_voids_the_run(tmp_path: Path) -> None:
    broken = tmp_path / "plc_report.py"
    text = (TOOLS / "plc_report.py").read_text()
    broken.write_text(text.replace("def check_bus(logs: Logs) -> str:", "def check_bus(logs: Logs) -> str:\n    1 / 0", 1))
    assert "1 / 0" in broken.read_text()
    status, doc, stdout = judge(tmp_path, write_dump(tmp_path / "dump"), report=broken)
    assert (status, doc["verdict"]) == (3, "void")
    assert "VOID bus-utilization" in stdout
    assert "bus-utilization" in doc["infrastructure_error"]["text"]
    assert [check["id"] for check in doc["checks"] if check["passed"] is None] == ["bus-utilization"]


def test_a_validator_that_does_not_load_voids_the_run(tmp_path: Path) -> None:
    broken = tmp_path / "plc_report.py"
    broken.write_text("raise RuntimeError('no')\n")
    status, doc, _ = judge(tmp_path, write_dump(tmp_path / "dump"), report=broken)
    assert (status, doc["verdict"]) == (3, "void")


def test_a_failed_build_is_the_participants(tmp_path: Path) -> None:
    status, doc, _ = judge(tmp_path, tmp_path, "--build-failed", "error: x")
    assert (status, doc["verdict"]) == (1, "fail")


ENTRY = ROOT / "docker/scripts/entrypoint.sh"


@pytest.mark.parametrize("run_plc, status, verdict", [
    ("echo 'Renode exited with 139 before the end of the run' >$4.platform_error; exit 3", 3, "void"),
    ("mkdir -p $4; echo 'x.c:1: error: y' >$4/plc.build.log; exit 1", 1, "fail"),
    ("mkdir -p $4/dump; exit 0", 3, "void"),
])
def test_the_entrypoint_tells_a_platform_failure_from_a_build_failure(
        tmp_path: Path, run_plc: str, status: int, verdict: str) -> None:
    """The real entrypoint.sh with its two absolute roots moved and run_plc.sh replaced."""
    space = tmp_path / "workspace"
    (space / "harness").mkdir(parents=True)
    (space / "firmware/tests").mkdir(parents=True)
    (space / "firmware/tests/run.sh").write_text("")
    shutil.copytree(TOOLS, space / "harness/tools", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (space / "harness/tools/run_plc.sh").write_text(run_plc + "\n")
    script = tmp_path / "entrypoint.sh"
    script.write_text(ENTRY.read_text().replace("/workspace", str(space)).replace("WORK=/tmp/plc", f"WORK={tmp_path}/plc"))
    done = subprocess.run(["bash", str(script)], capture_output=True, text=True, check=False,
                          env={**os.environ, "PYTHONPATH": LABKIT, "AQL_PHASE_MS": "7"})
    doc = json.loads((space / "output/results.json").read_text())
    assert (done.returncode, doc["verdict"]) == (status, verdict), done.stdout + done.stderr
