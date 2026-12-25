"""run_eval.sh from start to end on a host: the real script, with stand-ins for west and Renode.

Only three things of the script are changed: where the harness and the scratch directories are, and
the change of user, which needs root. The stand-in for Renode writes a bus controller log.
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

WEST = """#!/bin/sh
while [ "$1" != -d ]; do shift; done
case "$2" in *b-bc) stat -c %a "$(dirname "$2")" > "$(dirname "$2")/../work-mode" ;; esac
mkdir -p "$2/zephyr"; printf '\\177ELFHALOPHAS\\377\\377\\377\\377' > "$2/zephyr/zephyr.elf"
"""
RENODE = """#!/usr/bin/env python3
import os, re, sys, time
assert "--plain" in sys.argv and "--console" in sys.argv
script = open(sys.argv[-1]).read()
log = re.search(r"CreateFileBackend @(\\S+bc-evidence\\.log)", script)[1]
lines = open(os.environ["FAKE_LOG"]).read().splitlines(True)
if os.environ.get("FAKE") == "behind":
    hours, minutes, seconds = re.search(r'RunFor "(.*)"', script)[1].split(":")
    reached_us = (float(seconds) - 0.2) * 1e6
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
    for name, text in (("west", WEST), ("renode", RENODE), ("pkill", "#!/bin/sh\n"),
                       ("pgrep", "#!/bin/sh\nexit 1\n"), ("chown", "#!/bin/sh\n")):
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    text = (HERE / "run_eval.sh").read_text()
    for old, new, count in (("HARNESS=/workspace/harness", f"HARNESS={harness}", 1),
                            ("/tmp/halo", f"{tmp_path}/halo", 3),
                            ("RENODE_MEMORY_MIB=1100", f"RENODE_MEMORY_MIB={memory}", 1)):
        assert text.count(old) == count, old
        text = text.replace(old, new)
    text, changed = re.subn(r"    setpriv .*--clear-groups \\\n", "", text)
    assert changed == 1 or changed == 2
    script = tmp_path / "run_eval.sh"
    script.write_text(text)
    (tmp_path / "bc.log").write_text(log)
    firmware = tmp_path / "firmware"
    firmware.mkdir(exist_ok=True)
    (firmware / "CMakeLists.txt").write_text("")
    out = tmp_path / "output"
    out.mkdir(exist_ok=True)
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "WEST_PYTHON": str(tools / "west"),
           "FAKE_LOG": str(tmp_path / "bc.log"), "FAKE": fake, "LABKIT_DIR": str(LABKIT), "HALO_LEVEL": "1",
           "PYTHONDONTWRITEBYTECODE": "1", "HALO_PHASE_US": "1250", **(extra or {})}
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
