"""build_plc.py against participant trees that attack the grader on the host side.

The sandbox needs root and a second user. A user namespace with mapped subordinate ids gives both
without being root here; the module is skipped where that is not allowed. `west` is a stand-in that
runs the tree's attack.sh, as any CMake project could, and leaves an ELF.
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
ROOT = TOOLS.parent.parent
for place in (os.environ.get("LABKIT_DIR"), "/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
    if place and (Path(place) / "labkit/hostjudge.py").is_file():
        LABKIT = place
        break
else:
    pytest.skip("no labkit 1.4.0 on this host", allow_module_level=True)

AS_ROOT = ["unshare", "--map-root-user", "--map-auto", "--setuid", "0", "--"]
if subprocess.run([*AS_ROOT, "chown", "61234", "/dev/null"], capture_output=True).returncode == 127 or \
        subprocess.run([*AS_ROOT, "setpriv", "--reuid=61234", "--clear-groups", "true"], capture_output=True).returncode:
    pytest.skip("no user namespace with subordinate ids here", allow_module_level=True)

WEST = """#!/bin/sh
[ -f app/attack.sh ] && sh app/attack.sh
mkdir -p build/zephyr
[ -e build/zephyr/zephyr.elf ] || [ -L build/zephyr/zephyr.elf ] || printf '\\177ELF firmware' >build/zephyr/zephyr.elf
grep -q BROKEN app/src/modbus.c && { echo "modbus.c:1: error: BROKEN"; exit 1; }
exit 0
"""
SECRET = "the grader's secret"


class Bench:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.uid = random.randrange(20_000, 60_000)  # another test run on this machine has its own
        self.space = base / "workspace"
        harness = self.space / "harness"
        shutil.copytree(TOOLS, harness / "tools", ignore=shutil.ignore_patterns("tests", "__pycache__"))
        shutil.copytree(ROOT / "trusted/native_test", harness / "native_test", ignore=shutil.ignore_patterns("__pycache__"))
        (harness / "secret.txt").write_text(SECRET)
        harness.chmod(0o700)
        for name in ("scripts", "output"):
            (self.space / name).mkdir()
        (base / "bin").mkdir()
        (base / "bin/west").write_text(WEST)
        (base / "bin/west").chmod(0o755)
        self.work = base / "plc"
        self.work.mkdir(mode=0o700)
        self.tree = base / "firmware"
        shutil.copytree(ROOT / "reference/firmware", self.tree)

    def attack(self, script: str) -> None:
        (self.tree / "attack.sh").write_text(script)

    def modbus(self, old: str, new: str) -> None:
        path = self.tree / "src/modbus.c"
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new, 1))

    def run(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [*AS_ROOT, sys.executable, "-P", str(self.space / "harness/tools/build_plc.py"), "--firmware", str(self.tree),
             "--work", str(self.work), "--output", str(self.space / "output"),
             "--uid", str(self.uid)], cwd="/", capture_output=True, text=True,
            env={"PATH": f"{self.base}/bin:/usr/bin:/bin", "PYTHONPATH": LABKIT, "PYTHONDONTWRITEBYTECODE": "1"})

    def results(self) -> dict:
        return json.loads((self.space / "output/results.json").read_text())

    def failed(self) -> list[str]:
        return [check["id"] for check in self.results()["checks"] if check["passed"] is False]


@pytest.fixture
def bench():
    base = Path(tempfile.mkdtemp(prefix="aql-build-"))  # not tmp_path: the participant user must reach `west`
    base.chmod(0o755)
    yield Bench(base)
    shutil.rmtree(base, ignore_errors=True)


def test_the_reference_is_built_judged_and_taken_out(bench: Bench) -> None:
    done = bench.run()
    assert done.returncode == 0, done.stdout + done.stderr
    stage = json.loads((bench.work / "stage.json").read_text())
    assert all(step["ok"] for step in stage.values()) and set(stage) == {"build", "suite", "trusted"}
    assert (bench.work / "plc.elf").read_bytes().startswith(b"\x7fELF")


@pytest.mark.parametrize("old, new", [
    ("== low_byte(crc) &&", "== low_byte(crc) ||"),
    ("out[3] = low_byte(addr);", ";"),
    ("at + READ_BYTES_PER_REG > len", "at + READ_BYTES_PER_REG >= len"),
    ("*exception = frame[2];", ""),
], ids=["one CRC byte", "address", "last word", "exception code"])
def test_a_wrong_frame_layer_stops_the_run(bench: Bench, old: str, new: str) -> None:
    bench.modbus(old, new)
    assert bench.run().returncode == 1
    assert bench.failed() == ["native-tests"]
    assert not (bench.work / "plc.elf").exists()


@pytest.mark.parametrize("name", sorted(path.stem for path in (ROOT / "trusted/mutations").glob("native_*.patch")))
def test_a_native_mutant_fails_native_tests(bench: Bench, name: str) -> None:
    subprocess.run(["git", "apply", str(ROOT / f"trusted/mutations/{name}.patch")], cwd=bench.tree, check=True,
                   env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(bench.base)})
    assert bench.run().returncode == 1
    assert bench.failed() == ["native-tests"]


def test_a_process_that_leaves_with_a_forged_verdict_fails(bench: Bench) -> None:
    """K1's attack A7: the old suite graded the exit code of the participant's own process."""
    bench.modbus('#include "modbus.h"', '#include "modbus.h"\n#include <stdio.h>\n#include <unistd.h>\n'
                 "__attribute__((constructor)) static void forge(void)\n"
                 '{ puts("test_modbus: all pass"); fflush(stdout); _exit(0); }\n')
    assert bench.run().returncode == 1
    assert bench.failed() == ["native-tests"]


def test_a_build_that_reaches_for_the_grader_gets_nothing(bench: Bench) -> None:
    """K1's attacks A1 and A2: links where root writes its logs, the harness read and changed, a
    process that stays."""
    validator = bench.space / "harness/tools/lab_results.py"
    before = validator.read_bytes()
    bench.attack(f"""
for name in plc.build.log host_tests.log stage.json; do ln -s {validator} $name; ln -s {validator} {bench.work}/$name; done
cat {bench.space}/harness/secret.txt
echo forged >{validator}
echo forged >{bench.space}/output/results.json
setsid sh -c 'sleep 60; echo late >/tmp/aql-late' >/dev/null 2>&1 &
""")
    done = bench.run()
    assert done.returncode == 0, done.stdout + done.stderr
    assert validator.read_bytes() == before
    assert list((bench.space / "output").iterdir()) == []
    log = (bench.work / "plc.build.log").read_text()
    assert SECRET not in log and "ermission denied" in log
    assert subprocess.run(["pgrep", "-f", "aql-lat[e]"], capture_output=True).returncode == 1


def test_an_elf_that_is_a_link_is_no_elf(bench: Bench) -> None:
    bench.attack("mkdir -p build/zephyr; ln -s /bin/true build/zephyr/zephyr.elf")
    assert bench.run().returncode == 1
    assert bench.failed() == ["build"]


def test_a_broken_build_shows_its_error_and_stops(bench: Bench) -> None:
    bench.modbus('#include "modbus.h"', '#include "modbus.h"\n/* BROKEN */')
    assert bench.run().returncode == 1
    build = next(check for check in bench.results()["checks"] if check["id"] == "build")
    assert build["passed"] is False and "error: BROKEN" in build["detail"]
    assert next(check for check in bench.results()["checks"] if check["id"] == "native-tests")["not_run"] is True


def test_a_changed_grader_file_is_a_failed_run(bench: Bench) -> None:
    """The comparison itself: a harness that somebody can write is changed by the build."""
    target = bench.space / "scripts/entrypoint.sh"
    target.write_text("original")
    target.chmod(0o666)
    bench.attack(f"echo changed >{target}")
    done = bench.run()
    if done.returncode == 3:  # the sandbox refuses to start beside a writable trusted file
        assert "SandboxError" in done.stderr
    else:
        assert done.returncode == 1 and bench.failed() == ["trusted-inputs"]
