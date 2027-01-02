"""Did the emulated run finish?  labkit.completion decides, before any other check."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from host_twin import LABKIT, REFERENCE, ROOT, SCRIPTS, failed_checks, record_ending, run_twin

pytestmark = pytest.mark.skipif(not (LABKIT / "labkit/completion.py").is_file(), reason="no labkit")
CHECKS = 11


@pytest.fixture(scope="module")
def good(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("good")
    assert run_twin(REFERENCE, work)["passed"] is True
    return work


@pytest.fixture
def run(good: Path, tmp_path: Path) -> Path:
    """A copy of the reference's run, to be damaged."""
    shutil.copytree(good / "output", tmp_path / "output")
    shutil.copy(good / "build/ghosttag.resc", tmp_path / "ghosttag.resc")
    return tmp_path


def cut(path: Path, share: float = 0.9) -> None:
    data = path.read_bytes()
    path.write_bytes(data[: int(len(data) * share)])


def judge(run: Path, **ending: object) -> tuple[int, dict]:
    """The validator, then harness/lab_results.py; (exit code, results.json)."""
    output = run / "output"
    record_ending(output, run / "ghosttag.resc", **ending)
    env = os.environ | {"OUTPUT_DIR": str(output), "LABKIT_DIR": str(LABKIT)}
    subprocess.run([sys.executable, str(SCRIPTS / "validate_swarm.py")], check=False, capture_output=True, env=env)
    script = run / "lab_results.py"
    script.write_text((ROOT / "harness/lab_results.py").read_text()
                      .replace("/opt/labkit", str(LABKIT)).replace("/workspace/scripts", str(SCRIPTS)))
    done = subprocess.run([sys.executable, str(script), "--output", str(output)], check=False, capture_output=True)
    return done.returncode, json.loads((output / "results.json").read_text())


def verdicts(results: dict) -> dict[str, bool | None]:
    return {check["id"]: check["passed"] for check in results["checks"]}


def is_void(code: int, results: dict) -> None:
    assert (code, results["verdict"], results["passed"]) == (3, "void", False)
    found = verdicts(results)
    assert len(found) == CHECKS and found.pop("protocol_persistence_and_endurance_suite") is True
    assert set(found.values()) == {None}


def is_the_firmwares(code: int, results: dict) -> None:
    assert (code, results["verdict"], results["run"]["ended_early_by"]) == (1, "fail", "firmware")
    found = verdicts(results)
    assert len(found) == CHECKS and found.pop("protocol_persistence_and_endurance_suite") is True
    assert found.pop("run-completes") is False
    assert set(found.values()) == {None}
    assert results["score"] == results["score"] | {"earned": 1, "possible": CHECKS}


def test_a_whole_run_is_judged(run: Path) -> None:
    code, results = judge(run)
    assert (code, results["verdict"]) == (0, "pass")
    assert len(results["checks"]) == CHECKS and set(verdicts(results).values()) == {True}


def test_script_cut_at_90_percent_is_void(run: Path) -> None:
    cut(run / "output/renode.log")
    is_void(*judge(run))


@pytest.mark.parametrize("gateway", [0, 1, 2])
def test_gateway_cut_at_90_percent_fails_run_completes(gateway: int, run: Path) -> None:
    cut(run / f"output/gateway-{gateway}.log")
    is_the_firmwares(*judge(run))


def test_every_log_cut_at_90_percent_is_void(run: Path) -> None:
    for path in [*(run / "output").glob("gateway-*.log"), run / "output/renode.log"]:
        cut(path)
    is_void(*judge(run))


@pytest.mark.parametrize("left", [None, "", "*** Booting Zephyr OS build v4.4.1 ***\nGATEWAY_FATAL bluetooth_init=-5\n"],
                         ids=["no log", "empty log", "stopped in its start"])
def test_gateway_that_never_booted_is_void(left: str | None, run: Path) -> None:
    log = run / "output/gateway-1.log"
    log.unlink() if left is None else log.write_text(left)
    is_void(*judge(run))


def test_gateway_that_booted_and_stopped_fails_run_completes(run: Path) -> None:
    log = run / "output/gateway-2.log"
    log.write_text(log.read_text().partition("GHOST_CLOCK gateway=2 t=4250\n")[0])
    code, results = judge(run)
    is_the_firmwares(code, results)
    check = next(check for check in results["checks"] if check["id"] == "run-completes")
    assert "gateway 2 went silent at 4.000 s of 8 s" in check["detail"]


def cut_gateways(run: Path, keep_s: float) -> None:
    for number in range(3):
        path = run / f"output/gateway-{number}.log"
        text = path.read_text()
        marker = f"GHOST_CLOCK gateway={number} t={int(keep_s * 1000 // 250 * 250 + 250)}\n"
        assert marker in text
        path.write_text(text.partition(marker)[0])


def test_processor_budget_fails_only_before_half_of_the_plan(run: Path) -> None:
    cut_gateways(run, 3.0)
    is_the_firmwares(*judge(run, exit_code=152, cpu_exceeded=True, cpu_seconds=961.0, end_reached=False))
    is_void(*judge(run, exit_code=124, timed_out=True, end_reached=False))
    is_void(*judge(run, exit_code=134, end_reached=False))


def test_processor_budget_at_half_of_the_plan_is_void(run: Path) -> None:
    is_void(*judge(run, exit_code=152, cpu_exceeded=True, cpu_seconds=961.0, end_reached=False))


def test_a_marker_of_another_run_does_not_count(run: Path) -> None:
    log = run / "output/renode.log"
    text = log.read_text()
    word = text.rpartition("LABKIT-END ")[2].split()[0]
    log.write_text(text.replace(word, "0" * len(word)))
    is_void(*judge(run))


@pytest.mark.parametrize(("machine", "code"), [("tag-1", 1), ("rogue-0", 1), ("replay-0", 1),
                                               ("gateway-1", 3)])
def test_a_jump_to_nowhere_is_the_participants_on_the_tags_and_void_on_a_gateway(
    machine: str, code: int, run: Path
) -> None:
    abort = {"machine": machine, "pc": "0x60000001", "line": f"[ERROR] {machine}/cpu: CPU abort [PC=0x60000001]"}
    got, results = judge(run, exit_code=154, end_reached=False, cpu_abort=abort)
    check = next(item for item in results["checks"] if item["id"] == "run-completes")
    assert "0x60000001" in check["detail"]
    if code == 1:
        is_the_firmwares(got, results)
        assert "the code jumped to 0x60000001" in check["detail"]
    else:
        is_void(got, results)
        assert "the trusted machine gateway-1" in check["detail"]


def test_the_participants_pattern_names_every_tag_rogue_and_replay_and_no_gateway(tmp_path: Path) -> None:
    import validate_swarm

    script = tmp_path / "ghosttag.resc"
    subprocess.run(
        [sys.executable, str(SCRIPTS / "generate_swarm_resc.py")], check=True, capture_output=True,
        env=os.environ | {"RESC_OUTPUT": str(script)},
    )
    names = re.findall(r'^mach create "([^"]+)"$', script.read_text(), re.M)
    assert names
    participants = [name for name in names if name.split("-")[0] != "gateway"]
    gateways = [name for name in names if name.split("-")[0] == "gateway"]
    assert participants and gateways
    assert all(re.fullmatch(validate_swarm.PARTICIPANTS, name) for name in participants), participants
    assert not any(re.fullmatch(validate_swarm.PARTICIPANTS, name) for name in gateways), gateways


def test_nothing_recorded_about_renode_is_void(run: Path) -> None:
    code = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_swarm.py")], check=False, capture_output=True,
        env=os.environ | {"OUTPUT_DIR": str(run / "output"), "LABKIT_DIR": str(LABKIT)},
    ).returncode
    assert code == 0
    (run / "output/renode-run.json").unlink()
    code = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_swarm.py")], check=False, capture_output=True,
        env=os.environ | {"OUTPUT_DIR": str(run / "output"), "LABKIT_DIR": str(LABKIT)},
    ).returncode
    assert code == 3


def test_the_starter_passes_the_baseline_of_the_manifest(tmp_path: Path) -> None:
    """The image ends the same way with the starter: what fails there is its protocol."""
    import ghosttag_checks

    listed = yaml.safe_load((ROOT / "scenario.yaml").read_text())["baseline"]
    validation = run_twin(ROOT / "firmware", tmp_path)
    failed = failed_checks(validation)
    passed = [ghosttag_checks.check_id(check["label"]) for check in validation["checks"] if check["passed"]]
    assert "run-completes" not in failed
    assert passed == listed[3]
    assert listed == {level: list(ids) for level, ids in ghosttag_checks.BASELINES.items()}


FAKE_RENODE = """#!/bin/sh
for script; do :; done
{log_args}
{body}
"""


@pytest.mark.parametrize(
    ("body", "code", "verdict"),
    [
        ("cat {logs}/console; cp {logs}/gateway-*.log {logs}/tag-sample.log {output}; "
         "sed -n 's/^echo \"\\(LABKIT-END .*\\)\"$/\\1/p' \"$script\"", 0, "pass"),
        ("cp {logs}/gateway-*.log {output}; exit 134", 3, "void"),
        ("for f in {logs}/gateway-*.log; do sed '/t=3250/q' \"$f\" > {output}/$(basename \"$f\"); done; "
         "while :; do :; done", 1, "fail"),
        ("cp {logs}/gateway-*.log {output}; while :; do :; done", 3, "void"),
        ("cp {logs}/gateway-*.log {output}; exec yes", 3, "void"),
    ],
    ids=["whole", "crash", "busy-before-half", "busy-at-half", "log flood"],
)
def test_run_test_script(body: str, code: int, verdict: str, good: Path, tmp_path: Path) -> None:
    """run_test.sh itself, with a stand-in for Renode and a budget of one second."""
    home = tmp_path / "workspace"
    shutil.copytree(SCRIPTS, home / "scripts")
    shutil.copytree(ROOT / "harness", home / "harness")
    shutil.copytree(ROOT / "support", home / "support")
    for path in [*home.glob("scripts/*.sh"), *home.glob("scripts/*.py"), *home.glob("harness/*.py")]:
        path.write_text(path.read_text().replace("/workspace/", f"{home}/").replace("/opt/labkit", str(LABKIT)))
    script = home / "scripts/run_test.sh"
    text = script.read_text()
    assert "CPU_BUDGET=$((120 * " in text
    script.write_text(text.replace("CPU_BUDGET=$((120 * ", "CPU_BUDGET=$((48 + 0 * ")
                      .replace("ulimit -f $((1024 * 1024))", "ulimit -f 512"))
    logs, output = tmp_path / "logs", home / "output"
    shutil.copytree(good / "output", logs)
    (logs / "console").write_text((logs / "renode.log").read_text().partition("LABKIT-END")[0])
    output.mkdir()
    for name in ("protocol-tests.log", "protocol-tests.status", "firmware-built.txt"):
        shutil.copy(logs / name, output)
    renode = tmp_path / "bin/renode"
    renode.parent.mkdir()
    renode.write_text(FAKE_RENODE.format(log_args=f'echo "$@" >{tmp_path}/arguments; timeout 0.2 cat; echo $? >>{tmp_path}/arguments', body=body.format(logs=logs, output=output)))
    renode.chmod(0o755)
    done = subprocess.run(
        ["bash", str(script)], check=False, capture_output=True, text=True, timeout=120,
        env=os.environ | {"PATH": f"{renode.parent}:{os.environ['PATH']}", "OUTPUT_DIR": str(output),
                          "RESC_FILE": str(tmp_path / "run.resc"), "LABKIT_DIR": str(LABKIT)},
    )
    assert done.returncode == code, done.stdout[-3000:] + done.stderr[-3000:]
    assert json.loads((output / "results.json").read_text())["verdict"] == verdict
    # The result comes first, its first line names what failed; then the gateways, then the verdict.
    lines = done.stdout.splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("Result: "))
    validating, evidence = (lines.index(f"=== {name} ===") for name in ("Validating fleet behavior", "Gateway evidence"))
    assert first < validating < evidence
    assert lines[-1].startswith(">>> ")
    named = {0: "Result: all 11 checks passed", 3: "Result: the run could not be judged", 1: "Result: 1 of "}[code]
    assert lines[first].startswith(named), lines[first]
    if code == 1:
        assert "run-completes" in lines[first] or "simulation" in lines[first]
    # --plain, and standard input still open: `timeout` had to stop the reader.
    arguments, reader = (tmp_path / "arguments").read_text().splitlines()
    assert "--plain" in arguments.split() and reader == "124"
    # labkit gets the limit, not Renode: it is on the script's own command.
    assert "--busy-limit 0.6" in (SCRIPTS / "run_test.sh").read_text()
