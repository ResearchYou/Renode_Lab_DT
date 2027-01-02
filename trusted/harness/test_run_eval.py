"""run_eval.sh from start to end on a host: the real script, with stand-ins for west, Renode and
labkit.sandbox (which needs root).

Only where the harness, the scratch directories and the memory limit are is changed in the copy of
the script. The stand-in for Renode writes a bus controller log; the stand-in for the sandbox
records its arguments, is a copy of the kit with sandbox.py replaced, and runs the build command
in a copy of the source.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LABKIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
sys.path.insert(0, str(HERE.parent / "tools" / "tests"))
from test_halo_check import frames, whole_log  # noqa: E402

pytestmark = pytest.mark.skipif(not (LABKIT / "labkit").is_dir(), reason="no labkit; set LABKIT_DIR")

FAKE_SANDBOX = '''import os, shutil, subprocess, sys, tempfile
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as calls:
    calls.write("sandbox " + " ".join(args) + "\\n")
command = args[0] if args else ""
if command == "build":
    log = args[args.index("--log") + 1]
    code = int(os.environ.get("BUILD_EXIT", "0"))
    if code == 1:
        open(log, "w").write("x.c:1:2: error: made up\\ny.c:3:4: error: \'z\' undeclared\\n")
        sys.exit(1)
    if code != 0:
        sys.exit(code)
    source = args[args.index("--source") + 1]
    rest = args[args.index("--") + 1:]
    work = tempfile.mkdtemp()
    try:
        shutil.copytree(source, os.path.join(work, "app"))
        with open(log, "wb") as handle:
            done = subprocess.run(rest, cwd=work, stdout=handle, stderr=subprocess.STDOUT)
        if done.returncode != 0:
            sys.exit(1)
        for item in [args[i + 1] for i, a in enumerate(args) if a == "--fetch"]:
            name, _, dest = item.partition("=")
            shutil.copyfile(os.path.join(work, name), dest)
        sys.exit(0)
    finally:
        shutil.rmtree(work, ignore_errors=True)
if command == "verify":
    code = int(os.environ.get("VERIFY_EXIT", "0"))
    print("/workspace/harness/tools/halo_check.py changed" if code == 1 else "trusted inputs unchanged")
    sys.exit(code)
sys.exit(0)
'''
WEST = """#!/bin/sh
echo "west $*" >> "$CALLS"
while [ "$1" != -d ]; do shift; done
case "$2" in *b-bc) stat -c %a "$(dirname "$2")" > "$(dirname "$2")/../work-mode" ;; esac
mkdir -p "$2/zephyr"; printf '\\177ELFHALOPHAS\\377\\377\\377\\377' > "$2/zephyr/zephyr.elf"
"""
RENODE = """#!/usr/bin/env python3
import os, re, sys, time
open(os.environ["CALLS"], "a").write("renode\\n")
assert "--plain" in sys.argv and "--console" in sys.argv
script = open(sys.argv[-1]).read()
log = re.search(r"CreateFileBackend @(\\S+bc-evidence\\.log)", script)[1]
lines = open(os.environ["FAKE_LOG"]).read().splitlines(True)
if os.environ.get("FAKE") == "behind":
    slices = [part.split(":") for part in re.findall(r'RunFor "(.*)"', script)]
    reached_us = (sum(float(seconds) for _, _, seconds in slices) - 0.2) * 1e6
    lines = [line for line in lines if int(re.search(r"t=(\\d+)", line)[1]) <= reached_us]
open(log, "w").write("".join(lines))
if os.environ.get("FAKE") == "fill":
    hog = []
    while True:
        hog.append(bytearray(b"x" * 2**24)); time.sleep(0.02)
if os.environ.get("FAKE") == "log":
    while True:
        print("[WARNING] sysbus: unhandled write " * 20000); time.sleep(0.01)
print(re.search(r'^echo "(.*)"$', script, re.M)[1])
"""


def run_eval(tmp_path: Path, log: str, fake: str = "", memory: str = "1100",
             harness: Path = HERE.parent, extra: dict[str, str] | None = None) -> tuple[int, Path, str]:
    tools = tmp_path / "bin"
    tools.mkdir()
    for name, text in (("west", WEST), ("renode", RENODE)):
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    kit = tmp_path / "kit"
    if not (kit / "labkit").is_dir():
        shutil.copytree(LABKIT / "labkit", kit / "labkit", ignore=shutil.ignore_patterns("__pycache__"))
    (kit / "labkit/sandbox.py").write_text(FAKE_SANDBOX)
    text = (HERE / "run_eval.sh").read_text()
    for old, new, count in (("HARNESS=/workspace/harness", f"HARNESS={harness}", 1),
                            ("/tmp/halo", f"{tmp_path}/halo", 1),
                            ("RENODE_MEMORY_MIB=1100", f"RENODE_MEMORY_MIB={memory}", 1)):
        assert text.count(old) == count, old
        text = text.replace(old, new)
    script = tmp_path / "run_eval.sh"
    script.write_text(text)
    (tmp_path / "bc.log").write_text(log)
    firmware = tmp_path / "firmware"
    firmware.mkdir(exist_ok=True)
    (firmware / "CMakeLists.txt").write_text("")
    out = tmp_path / "output"
    out.mkdir(exist_ok=True)
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "WEST_PYTHON": str(tools / "west"),
           "FAKE_LOG": str(tmp_path / "bc.log"), "FAKE": fake, "LABKIT_DIR": str(kit), "HALO_LEVEL": "1",
           "PYTHONDONTWRITEBYTECODE": "1", "HALO_PHASE_US": "1250", "CALLS": str(tmp_path / "calls"),
           **(extra or {})}
    done = subprocess.run(["bash", str(script), str(firmware), str(out)], env=env, text=True,
                          capture_output=True, check=False, timeout=120)
    return done.returncode, out, done.stdout + done.stderr


def test_a_run_leaves_everything_it_did_not_write(tmp_path: Path) -> None:
    """`lab batch` keeps the earlier rows in output/batch/ while the next row runs."""
    old = tmp_path / "output/batch/reference@p0/results.json"
    old.parent.mkdir(parents=True)
    old.write_text("earlier row")
    (tmp_path / "output/results.json").write_text("stale")
    (tmp_path / "output/notes.txt").write_text("not ours")
    code, out, text = run_eval(tmp_path, frames(whole_log()))
    assert code == 1, text  # a dead flight computer: judged, and failed
    results = json.loads((out / "results.json").read_text())
    assert results["run"]["renode_peak_mib"] >= 0
    assert {c["id"]: c["passed"] for c in results["checks"]}["run-completes"] is True, text
    assert old.read_text() == "earlier row" and (out / "notes.txt").read_text() == "not ours"


def test_the_run_waits_for_a_bus_controller_whose_clock_is_behind(tmp_path: Path) -> None:
    """Its clock stands still in long interrupts: 0.16 s in all with raw science blocks (hc21-exp-raw).

    Such a run ends: the science check says what is wrong with it, not run-completes.
    """
    code, out, text = run_eval(tmp_path, frames(whole_log()), fake="behind")
    results = json.loads((out / "results.json").read_text())
    assert {c["id"]: c["passed"] for c in results["checks"]}["run-completes"] is True, text
    assert results["run"]["virtual_seconds"] == 10.6 and results["run"]["matrix_only"] == ""


def test_firmware_that_fills_the_memory_ends_the_run(tmp_path: Path) -> None:
    code, out, text = run_eval(tmp_path, frames(whole_log()[:900]), fake="fill", memory="150")
    results = json.loads((out / "results.json").read_text())
    failed = [c["id"] for c in results["checks"] if c["passed"] is False]
    assert code == 1 and failed == ["run-completes"], text
    assert results["verdict"] == "fail" and "150 MiB" in text


def test_firmware_that_fills_the_log_ends_the_run(tmp_path: Path) -> None:
    code, out, text = run_eval(tmp_path, frames(whole_log()[:900]), fake="log")
    results = json.loads((out / "results.json").read_text())
    failed = [c["id"] for c in results["checks"] if c["passed"] is False]
    assert code == 1 and failed == ["run-completes"], text
    assert "64 MiB of log, most of it renode.log" in text
    assert (out / "renode.log").stat().st_size < 400 * 2**20


def test_the_participants_build_cannot_read_the_phase(tmp_path: Path) -> None:
    run_eval(tmp_path, frames(whole_log()))
    assert (tmp_path / "work-mode").read_text().strip() == "700"
    assert stat.S_IMODE((tmp_path / "halo").stat().st_mode) == 0o700


def test_the_phase_of_the_run_is_in_the_bus_controller(tmp_path: Path) -> None:
    run_eval(tmp_path, frames(whole_log()))
    assert (tmp_path / "halo/bc.elf").read_bytes().endswith(b"HALOPHAS" + (1250).to_bytes(4, "little"))


@pytest.mark.parametrize("changed", [False, True])
def test_the_ready_built_bus_controller_is_taken_or_the_run_is_void(tmp_path: Path, changed: bool) -> None:
    """The store as the Dockerfile makes it, with a stand-in for the toolchain."""
    harness = tmp_path / "trusted"
    shutil.copytree(HERE.parent, harness, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    zephyr, sdk = tmp_path / "zephyr", tmp_path / "sdk"
    (sdk / "bin").mkdir(parents=True)
    zephyr.mkdir()
    (zephyr / "VERSION").write_text("4.4.1")
    (sdk / "bin/arm-zephyr-eabi-gcc").write_text("gcc")
    tools = {"ZEPHYR_BASE": str(zephyr), "ZEPHYR_SDK_INSTALL_DIR": str(sdk)}
    (tmp_path / "built.elf").write_bytes(b"\177ELF stored HALOPHAS\xff\xff\xff\xff")
    dockerfile = (HERE.parents[1] / "docker/Dockerfile").read_text().replace("\\\n", " ")
    options = re.search(r"labkit\.prebuilt save \S+ bc-l\$level (.*?) \|\|", dockerfile)
    assert options is not None
    words = options[1].replace("$level", "1").replace("/workspace/harness", str(harness)).replace(
        "/tmp/bc/zephyr/zephyr.elf", str(tmp_path / "built.elf")).split()
    subprocess.run([sys.executable, "-P", "-m", "labkit.prebuilt", "save", str(harness / "prebuilt"), "bc-l1", *words],
                   env={**os.environ, "PYTHONPATH": str(LABKIT), **tools}, check=True, capture_output=True)
    if changed:
        with (harness / "bc/src/plan.c").open("a") as plan:
            plan.write("/* newer than the image */")
    code, out, text = run_eval(tmp_path, frames(whole_log()), harness=harness, extra=tools)
    if changed:
        assert code == 3 and json.loads((out / "results.json").read_text())["verdict"] == "void", text
    else:
        assert code == 1, text
        assert (tmp_path / "halo/bc.elf").read_bytes() == b"\177ELF stored HALOPHAS\xe2\x04\x00\x00"


def test_the_sandbox_steps_come_before_renode(tmp_path: Path) -> None:
    code, out, text = run_eval(tmp_path, frames(whole_log()))
    calls = [line if line == "renode" else " ".join(line.split()[:2])
             for line in (tmp_path / "calls").read_text().splitlines()
             if line.startswith(("sandbox ", "renode"))]
    assert calls == ["sandbox snapshot", "sandbox build", "sandbox verify", "renode"], text
    assert code == 1, text


def test_the_script_has_no_user_change_of_its_own() -> None:
    script = (HERE / "run_eval.sh").read_text()
    for word in ("setpriv", "pkill", "pgrep", "65534"):
        assert word not in script, word


def test_a_red_build_stops_before_renode(tmp_path: Path) -> None:
    code, out, text = run_eval(tmp_path, frames(whole_log()), extra={"BUILD_EXIT": "1"})
    results = json.loads((out / "results.json").read_text())
    failed = [c["id"] for c in results["checks"] if c["passed"] is False]
    assert code == 1 and failed == ["build"] and results["verdict"] == "fail", text
    detail = next(c["detail"] for c in results["checks"] if c["id"] == "build")
    assert detail == "x.c:1:2: made up; y.c:3:4: 'z' undeclared", text  # every error, each once (labkit 1.16.0)
    assert "renode" not in (tmp_path / "calls").read_text().splitlines()


def test_a_sandbox_that_cannot_hold_is_void(tmp_path: Path) -> None:
    code, out, text = run_eval(tmp_path, frames(whole_log()), extra={"BUILD_EXIT": "3"})
    results = json.loads((out / "results.json").read_text())
    assert code == 3 and results["verdict"] == "void" and results["void"] is True, text
    assert all(c["passed"] is None for c in results["checks"])
    assert "renode" not in (tmp_path / "calls").read_text().splitlines()


def test_a_changed_trusted_file_stops_before_renode(tmp_path: Path) -> None:
    code, out, text = run_eval(tmp_path, frames(whole_log()), extra={"VERIFY_EXIT": "1"})
    results = json.loads((out / "results.json").read_text())
    failed = [c for c in results["checks"] if c["passed"] is False]
    assert code == 1 and results["verdict"] == "fail" and [c["id"] for c in failed] == ["trusted-inputs"], text
    assert "halo_check.py" in failed[0]["detail"]
    assert "renode" not in (tmp_path / "calls").read_text().splitlines()


def test_the_dockerfile_closes_the_harness() -> None:
    docker = (HERE.parents[1] / "docker/Dockerfile").read_text()
    assert "chmod -R go-rwx /workspace/harness" in docker
    assert "chmod 0700 /workspace/harness" in docker


def test_the_build_hides_the_harness_and_the_work_directory(tmp_path: Path) -> None:
    run_eval(tmp_path, frames(whole_log()))
    build = [line for line in (tmp_path / "calls").read_text().splitlines()
             if line.startswith("sandbox build ")][0]
    assert f"--hide {HERE.parent}" in build
    assert f"--hide {tmp_path / 'halo'}" in build
