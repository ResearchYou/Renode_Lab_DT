"""The entrypoint's order around the participant's build, and what a red stage writes.

run_bms.sh runs for real here, with stand-ins for west, Renode and labkit.sandbox (which needs root
and is tested in the kit). What the real sandbox does in the image is a run of redteam/sandbox/.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_phase import load_gen_resc

REPO = Path(__file__).resolve().parents[3]
RUN_BMS = REPO / "trusted/tools/run_bms.sh"

FAKE_SANDBOX = '''import os, sys
with open(os.environ["CALLS"], "a") as calls:
    calls.write("sandbox " + " ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "build":
    args = sys.argv
    open(args[args.index("--log") + 1], "w").write("x.c:1: error: made up\\n")
    code = int(os.environ.get("BUILD_EXIT", "0"))
    if code == 0:
        open(args[args.index("--fetch") + 1].split("=")[1], "wb").write(b"\\x7fELF")
    sys.exit(code)
if sys.argv[1] == "verify":
    code = int(os.environ.get("VERIFY_EXIT", "0"))
    print("/workspace/harness/tools/check_bms.py changed" if code else "trusted inputs unchanged")
    sys.exit(code)
'''
FAKE_WEST = '''#!/bin/sh
echo "west $*" >> "$CALLS"
while [ "$1" != "-d" ]; do shift; done
mkdir -p "$2/zephyr" && printf '\\177ELF' > "$2/zephyr/zephyr.elf"
'''

# It prints the script's end marker, as the monitor does; RENODE_EXIT: it dies before that.
FAKE_RENODE = '''#!/bin/sh
echo "renode" >> "$CALLS"
[ -z "$RENODE_EXIT" ] || exit "$RENODE_EXIT"
for script; do :; done
sed -n 's/^echo "\\(.*\\)"$/\\1/p' "$script"
'''


def run(tmp_path: Path, **env: str) -> tuple[int, list[str], Path]:
    load_gen_resc()
    import labkit

    bin_dir, work = tmp_path / "bin", tmp_path / "work"
    bin_dir.mkdir()
    shutil.copytree(Path(labkit.__file__).parent, tmp_path / "kit/labkit")
    (tmp_path / "kit/labkit/sandbox.py").write_text(FAKE_SANDBOX)
    (tmp_path / "kit/labkit/prebuilt.py").write_text(FAKE_PREBUILT)
    for name, text in (("west", FAKE_WEST), ("renode", FAKE_RENODE)):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    calls = tmp_path / "calls"
    done = subprocess.run(
        ["bash", RUN_BMS, REPO / "firmware", work], capture_output=True, text=True, check=False,
        env={"PATH": f"{bin_dir}:{os.environ['PATH']}", "PYTHONPATH": str(tmp_path / "kit"), "CALLS": str(calls), **env})
    print(done.stdout, done.stderr)
    return done.returncode, [" ".join(line.split()[:2]) for line in calls.read_text().splitlines()], work


def test_the_order_of_a_whole_run(tmp_path: Path) -> None:
    code, calls, work = run(tmp_path)
    assert calls[:5] == ["west build", "west build", "sandbox snapshot", "sandbox build", "sandbox verify"]
    assert code == 0 and calls[5:] == ["renode"]
    ending = json.loads((work / "renode.json").read_text())
    assert ending["end_reached"] is True and 41 <= ending["planned_seconds"] < 41.1
    assert ending["cpu_budget_seconds"] == 860 and ending["busy_limit"] == 0.6


def test_a_renode_that_dies_leaves_a_record(tmp_path: Path) -> None:
    code, _calls, work = run(tmp_path, RENODE_EXIT="9")
    ending = json.loads((work / "renode.json").read_text())
    assert code == 5 and ending["exit_code"] == 9 and ending["end_reached"] is False
    assert 0 <= int((work / "phase").read_text()) <= 99_900
    assert (work.stat().st_mode & 0o777) == 0o700


def test_a_red_build_stops_before_the_phase_is_drawn(tmp_path: Path) -> None:
    code, calls, work = run(tmp_path, BUILD_EXIT="1")
    assert code == 1 and calls[-1] == "sandbox verify" and (work / "bmu.build.failed").exists()
    assert not (work / "phase").exists()


def test_a_sandbox_that_cannot_hold_is_no_verdict(tmp_path: Path) -> None:
    code, calls, work = run(tmp_path, BUILD_EXIT="3")
    assert code == 3 and calls[-1] == "sandbox build" and not (work / "bmu.build.failed").exists()


@pytest.mark.parametrize("build", ["0", "1"])
def test_a_changed_trusted_file_stops_the_run(tmp_path: Path, build: str) -> None:
    code, calls, work = run(tmp_path, VERIFY_EXIT="1", BUILD_EXIT=build)
    assert code == 4 and "renode" not in calls and "check_bms.py" in (work / "trusted.changed").read_text()


def test_root_touches_nothing_the_participant_owns() -> None:
    script = RUN_BMS.read_text()
    assert "65534" not in script and "chown" not in script and "vc-user" not in script
    build = script[script.index("sandbox build --source"):script.index("|| build_status=$?")]
    assert '--hide "$TRUSTED" --hide "$WORK"' in build and '"${protected[@]}"' in build
    assert "0777" not in (REPO / "docker/Dockerfile").read_text()
    entry = (REPO / "docker/scripts/entrypoint.sh").read_text()
    assert "/dev/urandom" not in entry and entry.index('chmod 0755 "$OUT"') < entry.index("tools/run_bms.sh\" ")


def results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> tuple[int, dict]:
    load_gen_resc()
    import lab_results

    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--dump", str(tmp_path / "none"), "--output",
                                      str(tmp_path / "out"), *args])
    code = lab_results.main()
    return code, json.loads((tmp_path / "out/results.json").read_text())


def test_a_red_build_writes_the_checks_as_not_run(tmp_path: Path, monkeypatch) -> None:
    code, doc = results(tmp_path, monkeypatch, "--build-failed", "x.c:1: error: made up", "--run-exit", "1")
    assert code == 1 and doc["verdict"] == "fail" and doc["score"]["possible"] == 34
    assert len(doc["checks"]) == 18 and all(c["not_run"] and c["passed"] is None for c in doc["checks"])
    assert "phase_us" not in doc["run"]


def test_a_changed_trusted_file_is_a_failed_run(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "changed").write_text("/workspace/harness/tools/check_bms.py changed\n")
    code, doc = results(tmp_path, monkeypatch, "--trusted-changed", str(tmp_path / "changed"), "--run-exit", "4")
    failed = [c for c in doc["checks"] if c["passed"] is False]
    assert code == 1 and [c["id"] for c in failed] == ["trusted-inputs"] and "check_bms.py" in failed[0]["detail"]


FAKE_PREBUILT = '''import os, sys
with open(os.environ["CALLS"], "a") as calls:
    calls.write("prebuilt " + " ".join(sys.argv[1:]) + "\\n")
open(sys.argv[sys.argv.index("--out") + 1], "wb").write(b"\\x7fELF")
sys.exit(int(os.environ.get("TAKE_EXIT", "0")))
'''


@pytest.mark.parametrize("take, code", [("0", 0), ("3", 3)])
def test_the_image_brings_the_trusted_nodes_along(tmp_path: Path, monkeypatch, take: str, code: int) -> None:
    """With a store no trusted node is built in the run; one that is not what was stored makes the run void."""
    shutil.copytree(REPO / "trusted", tmp_path / "harness")
    (tmp_path / "harness/prebuilt").mkdir()
    monkeypatch.setattr(sys.modules[__name__], "RUN_BMS", tmp_path / "harness/tools/run_bms.sh")
    got, calls, _work = run(tmp_path, TAKE_EXIT=take)
    assert got == code and calls[0] == "prebuilt take" and "west build" not in calls
    assert (calls[1] == "prebuilt take" and calls[-1] == "renode") if code == 0 else len(calls) == 1
    line = (tmp_path / "calls").read_text().splitlines()[0]
    assert "/harness/cmu" in line and "/harness/common" in line and "BOARD=stm32f4_disco" in line


def test_the_dockerfile_stores_what_the_run_asks_for() -> None:
    docker, script = (REPO / "docker/Dockerfile").read_text(), RUN_BMS.read_text()
    final = docker.split("\nFROM ")[-1]
    for text in ("for app in cmu pdu", "--define BOARD=stm32f4_disco", "harness/common"):
        assert text in final
    assert "--define BOARD=stm32f4_disco" in script
    assert final.index("labkit.prebuilt save") < final.index("ARG LAB_LEVEL"), "the harness must be the same at every level"


@pytest.mark.parametrize("env, void", [
    ({"BMS_SEED": "7"}, True), ({"BMS_PHASE_US": "0"}, True), ({"BMS_SEED": "7", "BMS_MATRIX": "0"}, True),
    ({"BMS_SEED": "7", "BMS_MATRIX": "1"}, False), ({}, False),
])
def test_a_graded_run_with_a_chosen_seed_is_void(tmp_path: Path, env: dict[str, str], void: bool) -> None:
    load_gen_resc()
    import labkit

    place = tmp_path / "workspace"
    (place / "firmware").mkdir(parents=True)
    (place / "firmware/CMakeLists.txt").touch()
    shutil.copytree(REPO / "trusted", place / "harness")
    (place / "harness/tools/run_bms.sh").write_text('touch "$(dirname "$2")/started"\nexit 1\n')
    entry = (REPO / "docker/scripts/entrypoint.sh").read_text().replace("/workspace", str(place)).replace("/tmp/vc", str(tmp_path / "vc"))
    done = subprocess.run(["bash", "-c", entry], capture_output=True, text=True, check=False, env={
        "PATH": os.environ["PATH"], "PYTHONPATH": str(Path(labkit.__file__).parents[1]), **env})
    doc = json.loads((place / "output/results.json").read_text())
    assert (tmp_path / "started").exists() is not void, done.stderr
    if void:
        assert done.returncode == 3 and doc["void"] is True and "BMS_SEED or BMS_PHASE_US is set" in doc["infrastructure_error"]["text"]
        assert not any(c["passed"] is not None for c in doc["checks"])
    else:
        assert doc["run"].get("matrix", False) is (env != {})
