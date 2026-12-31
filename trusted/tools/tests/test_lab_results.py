"""lab_results.py: the declared checks agree in every place that lists them.

    python3 -m pytest -q trusted/tools/tests

Needs labkit 1.5.0: /opt/labkit in the image, else LABKIT_DIR (the directory holding `labkit/`).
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
    if place and (Path(place) / "labkit/completion.py").is_file():
        LABKIT = place
        sys.path.insert(0, place)
        break
else:
    pytest.skip("no labkit on this host", allow_module_level=True)

import labkit  # noqa: E402
import lab_results  # noqa: E402
import plc_report  # noqa: E402

KIT_VERSION = tuple(int(part) for part in labkit.__version__.split("."))


def yaml_list(key: str) -> list[str]:
    text = (ROOT / "scenario.yaml").read_text()
    block = re.search(rf"^{key}:\n((?:  - .*\n)+)", text, re.MULTILINE)
    assert block, key
    return re.findall(r"  - (.*)\n", block.group(1))


def level_baselines() -> dict[str, list[str]]:
    text = (ROOT / "scenario.yaml").read_text().split("\nbaseline:", 1)[1]
    found: dict[str, list[str]] = {}
    for line in text.splitlines()[1:]:
        if level := re.fullmatch(r"  (\d+):", line):
            ids = found.setdefault(level[1], [])
        elif item := re.fullmatch(r"    - (.*)", line):
            ids.append(item[1])
        else:
            break
    return found


def test_scenario_yaml_lists_the_checks_the_validator_reports() -> None:
    assert sorted(yaml_list("checks")) == sorted(lab_results.CHECKS)
    assert level_baselines() == {"1": lab_results.STARTER_BASELINE, "2": lab_results.LEVEL2_BASELINE}
    assert set(yaml_list("checks_core")) <= set(lab_results.CHECKS)
    # native-tests, build and trusted-inputs come from build_plc.py, run-completes from the end of
    # the run, the rest from plc_report.py
    assert len(plc_report.CHECKS) == len(lab_results.CHECKS) - 4
    assert set(lab_results.EXPECTED) == set(plc_report.CHECK_IDS)
    assert set(yaml_list("checks")) - set(yaml_list("checks_core")) >= set(lab_results.CORE_ABSENT)
    windowed = set(" ".join(window[5] for window in lab_results.FAULT_WINDOWS).split())
    assert windowed <= set(lab_results.CHECKS)


# what labkit.resc.run_renode returns for a run that came to its end marker
FINISHED = {"exit_code": 0, "wall_seconds": 140.0, "cpu_seconds": 270.0, "cpu_budget_seconds": 900.0,
            "timed_out": False, "cpu_exceeded": False, "end_reached": True, "planned_seconds": 30.0}
STAGE_CHECKS = {"native-tests", "build", "trusted-inputs"}


def write_dump(directory: Path, last_s: float = 29.8) -> Path:
    """Five field nodes that did their job beside a PLC that never sent a byte."""
    directory.mkdir(parents=True, exist_ok=True)
    for unit in range(1, 6):
        lines = [f"N{unit} BOOT t=117 unit={unit} faults=0x17 phase_ms=0"]
        for tick in range(20, round(last_s * 100) + 1, 20):
            lines.append(f"N{unit} STATE t={tick * 10_000} tick={tick} lvl=1500 li=1500 flow=0 fc=0 vf=0 cl=70 clt=70 "
                         f"tb=80 ast=1 pump=0 valve=1 sp=0 ds=0 ovf=0 dry=0 starts=0")
        (directory / f"n{unit}.log").write_text("\n".join(lines) + "\n")
    (directory.parent / "renode.json").write_text(json.dumps(FINISHED))
    return directory


GREEN = {"build": {"ok": True, "seconds": 1.0, "detail": "built"}, "suite": {"ok": True, "detail": "34 of 34"},
         "trusted": {"ok": True, "detail": "9 files"}}


def judge(tmp_path: Path, work: Path, *extra: str, report: Path = TOOLS / "plc_report.py",
          stage: dict = GREEN) -> tuple[int, dict, str]:
    out = tmp_path / "out"
    work.mkdir(exist_ok=True)
    (work / "stage.json").write_text(json.dumps(stage))
    done = subprocess.run(
        [sys.executable, str(TOOLS / "lab_results.py"), "--plc-report", str(report), "--work", str(work),
         "--stage", str(work / "stage.json"), "--output", str(out), *extra],
        env={**os.environ, "PYTHONPATH": LABKIT},
        capture_output=True, text=True, check=False)
    assert (out / "results.json").is_file(), done.stderr
    return done.returncode, json.loads((out / "results.json").read_text()), done.stdout


def test_a_silent_plc_is_a_failed_run_not_a_void_one(tmp_path: Path) -> None:
    status, doc, _ = judge(tmp_path, write_dump(tmp_path / "work/dump").parent)
    assert (status, doc["verdict"]) == (1, "fail")


def test_a_node_without_a_log_voids_the_run(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "work/dump")
    (dump / "n3.log").unlink()
    status, doc, stdout = judge(tmp_path, dump.parent)
    assert (status, doc["verdict"]) == (3, "void")
    assert "field node n3 (clearwell tank) logged nothing" in doc["infrastructure_error"]["text"] and "VOID run-completes" in stdout
    # the build was judged, nothing that reads the logs was
    assert {check["id"] for check in doc["checks"] if check["passed"] is not None} == STAGE_CHECKS


@pytest.mark.parametrize("damage, text", [
    (lambda log: log + "N2 PLANT_BEHIND t=9000000 target=3 tick=4\n", "reported PLANT_BEHIND"),
    (lambda log: "".join(log.splitlines(True)[1:]).split("N2 STATE t=9000000")[0], "went silent at 8.8"),  # never booted
    (lambda log: log.replace("lvl=1500", "lvl=1400"), "disagree on lvl"),
])
def test_a_node_that_failed_voids_the_run(tmp_path: Path, damage, text: str) -> None:
    dump = write_dump(tmp_path / "work/dump")
    path = dump / "n2.log"
    path.write_text(damage(path.read_text()))
    status, doc, _ = judge(tmp_path, dump.parent)
    assert (status, doc["verdict"]) == (3, "void")
    assert text in doc["infrastructure_error"]["text"]


def ends(tmp_path: Path, cut: float | None = None, extra: str = "", cut_all: float | None = None,
         **renode) -> tuple[int, dict]:
    """One run of the validator: n2's log (or every field log) cut at a share of its length or longer by a line, and how Renode ended."""
    dump = write_dump(tmp_path / "work/dump")
    paths = sorted(dump.glob("n*.log")) if cut_all is not None else [dump / "n2.log"]
    share = cut_all if cut_all is not None else cut
    for path in paths:
        text = path.read_text()
        path.write_text((text if share is None else text[:int(len(text) * share)]) + extra)
    (dump.parent / "renode.json").write_text(json.dumps({**FINISHED, **renode}))
    status, doc, _ = judge(tmp_path, dump.parent)
    return status, doc


def test_a_whole_run_completes_and_is_judged(tmp_path: Path) -> None:
    _, doc = ends(tmp_path)
    checks = {check["id"]: check for check in doc["checks"]}
    assert checks["run-completes"]["passed"] is True
    assert set(checks) == set(lab_results.CHECKS) and all(check["passed"] is not None for check in checks.values())


@pytest.mark.parametrize("how", [
    {"cut": 0.9},  # a node the PLC reaches booted and stopped
    {"extra": "N2 RX_OVERRUN t=20500000 n=1024\n"},  # the bus was flooded
    {"cut_all": 0.3, "exit_code": 152, "cpu_exceeded": True, "end_reached": False, "cpu_seconds": 901.0},
], ids=["node stopped", "bytes lost", "processor budget"])
def test_a_run_the_firmware_ended_fails_and_nothing_else_is_judged(tmp_path: Path, how: dict) -> None:
    status, doc = ends(tmp_path, **how)
    assert (status, doc["verdict"]) == (1, "fail")
    assert [check["id"] for check in doc["checks"] if check["passed"] is False] == ["run-completes"]
    if "cpu_exceeded" in how:
        row = next(check for check in doc["checks"] if check["id"] == "run-completes")
        assert "used 901 s of processor time, the limit is 900 s" in row["detail"]
    assert {check["id"] for check in doc["checks"] if check["passed"]} == STAGE_CHECKS
    assert {check["id"] for check in doc["checks"]} == set(lab_results.CHECKS)


ABORT = {"machine": "n0", "pc": "0x60000000", "line": "n0/cpu: CPU abort [PC=0x60000000]"}


@pytest.mark.skipif(KIT_VERSION < (1, 9, 0), reason="labkit 1.9.0 counts the instructions at the marks")
@pytest.mark.parametrize("how, text", [
    ({"cpu_abort": ABORT, "exit_code": 154}, "jumped to 0x60000000"),
    ({"busy_exceeded": {"machine": "n0", "share": 1.0, "at": 3.0}, "busy_limit": 0.6, "exit_code": 155},
     "kept the processor of n0 busy 100 % of the time, the limit is 60 %"),
], ids=["cpu abort", "never sleeps"])
def test_the_plc_stopped_by_the_kit_fails_run_completes(tmp_path: Path, how: dict, text: str) -> None:
    status, doc = ends(tmp_path, cut_all=0.1, end_reached=False, **how)
    assert (status, doc["verdict"]) == (1, "fail")
    assert [check["id"] for check in doc["checks"] if check["passed"] is False] == ["run-completes"]
    assert text in next(check for check in doc["checks"] if check["id"] == "run-completes")["detail"]


@pytest.mark.skipif(KIT_VERSION < (1, 8, 0), reason="labkit 1.8.0 stops a CPU abort")
def test_a_field_node_that_jumped_to_nowhere_voids_the_run(tmp_path: Path) -> None:
    status, doc = ends(tmp_path, cut_all=0.1, end_reached=False, exit_code=154, cpu_abort={**ABORT, "machine": "n3"})
    assert (status, doc["verdict"]) == (3, "void")


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_or_after_half_of_the_plan_is_void(tmp_path: Path) -> None:
    status, doc = ends(tmp_path, cut_all=0.7, exit_code=152, cpu_exceeded=True, end_reached=False, cpu_seconds=901.0)
    assert (status, doc["verdict"]) == (3, "void")
    assert {check["id"] for check in doc["checks"] if check["passed"] is not None} == STAGE_CHECKS


@pytest.mark.parametrize("how", [
    {"cut": 0.9, "exit_code": 139, "end_reached": False},
    {"cut": 0.9, "exit_code": 124, "timed_out": True, "end_reached": False},
    {"cut": 0.9, "end_reached": False},
    {"cut": 0.0},  # the node never booted
], ids=["crash", "wall clock", "no end marker", "no boot"])
def test_a_run_the_platform_ended_is_void(tmp_path: Path, how: dict) -> None:
    status, doc = ends(tmp_path, **how)
    assert (status, doc["verdict"]) == (3, "void")
    assert {check["id"] for check in doc["checks"] if check["passed"] is not None} == STAGE_CHECKS


def test_a_run_without_a_record_of_its_end_is_void(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "work/dump")
    (dump.parent / "renode.json").unlink()
    status, doc, _ = judge(tmp_path, dump.parent)
    assert (status, doc["verdict"]) == (3, "void")


def test_one_sample_that_differs_between_two_copies_is_no_problem(tmp_path: Path) -> None:
    """A write can land between the STATE lines two nodes print for the same tick."""
    dump = write_dump(tmp_path / "work/dump")
    path = dump / "n2.log"
    path.write_text(path.read_text().replace("tick=1000 lvl=1500 li=1500 flow=0 fc=0 vf=0 cl=70 clt=70 tb=80 ast=1 pump=0",
                                             "tick=1000 lvl=1500 li=1500 flow=0 fc=0 vf=0 cl=70 clt=70 tb=80 ast=1 pump=1"))
    assert "pump=1" in path.read_text()
    assert judge(tmp_path, dump.parent)[0] == 1


def test_a_check_that_raises_voids_the_run(tmp_path: Path) -> None:
    broken = tmp_path / "plc_report.py"
    text = (TOOLS / "plc_report.py").read_text()
    broken.write_text(text.replace("def check_bus(logs: Logs) -> str:", "def check_bus(logs: Logs) -> str:\n    1 / 0", 1))
    assert "1 / 0" in broken.read_text()
    status, doc, stdout = judge(tmp_path, write_dump(tmp_path / "work/dump").parent, report=broken)
    assert (status, doc["verdict"]) == (3, "void")
    assert "VOID bus-utilization" in stdout
    assert "bus-utilization" in doc["infrastructure_error"]["text"]
    assert [check["id"] for check in doc["checks"] if check["passed"] is None] == ["bus-utilization"]


def test_a_validator_that_does_not_load_voids_the_run(tmp_path: Path) -> None:
    broken = tmp_path / "plc_report.py"
    broken.write_text("raise RuntimeError('no')\n")
    status, doc, _ = judge(tmp_path, write_dump(tmp_path / "work/dump").parent, report=broken)
    assert (status, doc["verdict"]) == (3, "void")


@pytest.mark.parametrize("key, check_id", [("build", "build"), ("suite", "native-tests"), ("trusted", "trusted-inputs")])
def test_a_red_stage_is_the_participants_and_stops_the_run(tmp_path: Path, key: str, check_id: str) -> None:
    stage = {name: step for name, step in GREEN.items() if key != "build" or name != "suite"}
    stage[key] = {"ok": False, "detail": "x.c:1: error: y"}
    status, doc, stdout = judge(tmp_path, tmp_path / "work", stage=stage)
    assert (status, doc["verdict"]) == (1, "fail")
    assert f"FAIL {check_id}" in stdout
    assert [check["id"] for check in doc["checks"] if check["passed"] is False] == [check_id]
    assert {check["id"] for check in doc["checks"]} == set(lab_results.CHECKS)
    assert next(check for check in doc["checks"] if check["id"] == "level-band")["not_run"] is True


def test_a_failed_check_says_what_was_asked_and_when(tmp_path: Path) -> None:
    _, doc, _ = judge(tmp_path, write_dump(tmp_path / "work/dump").parent, "--phase-ms", "100", "--level0-mm", "1500",
                      "--storm-ms", "18100")
    check = next(check for check in doc["checks"] if check["id"] == "failsafe-dose")
    assert check["expected"].startswith("180 mL/h") and "got 0 mL/h" in check["actual"] and check["at"]
    windows = {window["label"]: window for window in doc["windows"]}
    assert windows["F8 invalid level"]["start"] == pytest.approx(16.1)
    assert windows["F2 analyzer silence"]["start"] == pytest.approx(9.0)


ENTRY = ROOT / "docker/scripts/entrypoint.sh"
WRITES = "import json, pathlib, sys\nwork = pathlib.Path(sys.argv[sys.argv.index('--work') + 1])\n"


def entry(tmp_path: Path, run_plc: str, build_plc: str) -> tuple[subprocess.CompletedProcess, dict, Path]:
    """The real entrypoint.sh with its two absolute roots moved and the two steps replaced."""
    space = tmp_path / "workspace"
    (space / "firmware").mkdir(parents=True)
    (space / "firmware/CMakeLists.txt").write_text("")
    shutil.copytree(TOOLS, space / "harness/tools", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (space / "harness/tools/run_plc.sh").write_text(run_plc + "\n")
    (space / "harness/tools/build_plc.py").write_text(WRITES + build_plc + "\n")
    script = tmp_path / "entrypoint.sh"
    script.write_text(ENTRY.read_text().replace("/workspace", str(space)).replace("WORK=/tmp/plc", f"WORK={tmp_path}/plc"))
    done = subprocess.run(["bash", str(script)], capture_output=True, text=True, check=False,
                          env={**os.environ, "PYTHONPATH": LABKIT, "AQL_PHASE_MS": "7"})
    return done, json.loads((space / "output/results.json").read_text()), space


GREEN_STAGE = f"(work / 'stage.json').write_text(json.dumps({GREEN!r}))"


@pytest.mark.parametrize("run_plc, build_plc, status, text", [
    ("echo 'the trusted build failed' >$2.platform_error; exit 3", "raise SystemExit(9)", 3, "the trusted build failed"),
    ("mkdir -p $2", "pathlib.Path(f'{work}.platform_error').write_text('no root')\nraise SystemExit(3)", 3, "no root"),
    ("mkdir -p $2", "raise SystemExit(1)", 3, "wrote no results"),
    ("[ $1 = node ] && mkdir -p $2 && exit 0; echo 'Renode exited with 139' >$4.platform_error; exit 3",
     GREEN_STAGE, 3, "Renode exited with 139"),
    (f"[ $1 = node ] && mkdir -p $2 && exit 0; mkdir -p $4/dump; echo '{json.dumps(FINISHED)}' >$4/renode.json",
     GREEN_STAGE, 3, "logged nothing"),
])
def test_a_platform_failure_at_any_step_voids_the_run(
        tmp_path: Path, run_plc: str, build_plc: str, status: int, text: str) -> None:
    done, doc, _ = entry(tmp_path, run_plc, build_plc)
    assert (done.returncode, doc["verdict"]) == (status, "void"), done.stdout + done.stderr
    assert text in doc["infrastructure_error"]["text"]


def test_the_seed_is_drawn_after_everything_of_the_participant_ran(tmp_path: Path) -> None:
    text = ENTRY.read_text()
    assert text.index("tools/build_plc.py") < text.index("/dev/urandom") < text.index('run_plc.sh" run')
    done, _, _ = entry(tmp_path, "echo step-$1 seed=${AQL_LEVEL0_MM:-none}; [ $1 = node ] && mkdir -p $2 && exit 0; mkdir -p $4/dump",
                       "import os\nprint('step-build', 'AQL_LEVEL0_MM' in os.environ)\n" + GREEN_STAGE)
    assert "step-node seed=none" in done.stdout and "step-build False" in done.stdout
    assert "step-run seed=1500" in done.stdout


def test_evidence_files_are_the_trusted_nodes_logs_only() -> None:
    """What two equal runs must leave byte for byte: not the participant's console, not Renode's own output."""
    globs = re.search(r'^evidence_files: \["(.*)"\]$', (ROOT / "scenario.yaml").read_text(), re.MULTILINE)
    assert globs
    left = ["logs/aqualine.resc", "renode.out", "results.json", *(f"logs/n{unit}.log" for unit in range(6))]
    assert [name for name in left if Path(name).match(globs[1])] == [f"logs/n{unit}.log" for unit in range(1, 6)]


def test_every_run_says_that_it_is_not_for_a_matrix_only(tmp_path: Path) -> None:
    """The gate reads run.matrix_only (SCENARIO_CONTRACT.md); this harness has no switch that would fill it."""
    judged = judge(tmp_path, write_dump(tmp_path / "work/dump").parent)[1]
    red = judge(tmp_path / "red", tmp_path / "work", stage={**GREEN, "suite": {"ok": False, "detail": "x"}})[1]
    void = judge(tmp_path / "void", tmp_path / "work", "--infrastructure-error", "x")[1]
    assert [doc["run"]["matrix_only"] for doc in (judged, red, void)] == ["", "", ""]
