"""The host suite judges in its own process: what the participant's process prints, writes or
leaves out never becomes a pass."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "reference" / "firmware"
sys.path.insert(0, str(ROOT / "trusted/native"))

import suite  # noqa: E402


def firmware(tmp_path: Path, extra: str = "", module: str = "twohand.c") -> Path:
    tree = tmp_path / "firmware"
    shutil.copytree(REFERENCE, tree)
    path = tree / "src" / module
    path.write_text(path.read_text() + extra)
    return tree


def host_suite(tree: Path, tmp_path: Path, level: int = 1) -> str:
    work = tmp_path / "suite"
    work.mkdir()
    suite.stage(tree, work / "stage")
    return suite.judge(suite.LocalBox(work / "box"), work / "stage", level, work / "judge")


def test_the_generated_files_are_current() -> None:
    subprocess.run([sys.executable, ROOT / "trusted/native/gen_rpc.py", "--check"], check=True)


CTOR = "\n#include <stdio.h>\n#include <stdlib.h>\n#include <unistd.h>\n__attribute__((constructor)) static void f(void) { %s }\n"


@pytest.mark.parametrize("body, reason", [
    ('printf("SUMMARY pass=31 fail=0\\n"); fflush(stdout); _exit(0);', "crashed or left the program"),
    ('char z[4096] = {1}; const char *o = getenv("PG_RPC_OUT"); if (o) (void)!write(atoi(o), z, sizeof z);',
     "does not belong to the call"),
    ("abort();", "crashed or left the program"),
])
def test_a_forged_suite_result_fails_every_check(tmp_path: Path, body: str, reason: str) -> None:
    log = host_suite(firmware(tmp_path, CTOR % body), tmp_path)
    assert log.startswith("NATIVE_SUITE passed=0 failed=31 rc=1\n")
    assert reason in log


def test_a_module_that_hangs_costs_one_time_limit(tmp_path: Path) -> None:
    tree = firmware(tmp_path)
    path = tree / "src/valvemon.c"
    path.write_text(re.sub(r"(void pg_valvemon_init\([^)]*\)\s*\{)", r'\1 for (;;) { __asm__(""); }', path.read_text(), count=1))
    started = time.monotonic()
    log = host_suite(tree, tmp_path)
    assert "no answer within 5 s" in log and re.match(r"NATIVE_SUITE passed=[1-9]\d* failed=[1-9]", log)
    assert time.monotonic() - started < 60


def test_a_value_that_is_true_and_false_at_once_is_no_answer(tmp_path: Path) -> None:
    tree = firmware(tmp_path)
    path = tree / "src/twohand.c"
    path.write_text(re.sub(r"(bool pg_twohand_held\([^)]*\)\s*\{)",
                           r"\1 bool b; *(unsigned char *)&b = 2; __asm__('' : '+m'(b)); return b;".replace("'", '"'),
                           path.read_text(), count=1))
    log = host_suite(tree, tmp_path)
    assert log == ("NATIVE_SUITE passed=0 failed=0 rc=1\n"
                   "NATIVE_ERROR a bool or enum your code returned holds a value of neither kind\n")


def test_a_module_that_does_not_compile_is_named(tmp_path: Path) -> None:
    log = host_suite(firmware(tmp_path, "\nint broken(\n"), tmp_path)
    assert log.startswith("NATIVE_SUITE passed=0 failed=0 rc=1\nNATIVE_ERROR compile: ") and "twohand.c" in log


def test_staging_never_writes_through_a_link(tmp_path: Path) -> None:
    victim, folder = tmp_path / "validate.py", tmp_path / "trusted"
    victim.write_text("trusted\n")
    folder.mkdir()
    tree = firmware(tmp_path)
    (tree / "src/scan.h").unlink()
    (tree / "src/scan.h").symlink_to(victim)
    shutil.rmtree(tree / "include")
    (tree / "include").symlink_to(folder)
    suite.stage(tree, tmp_path / "stage")
    assert victim.read_text() == "trusted\n" and not list(folder.iterdir())
    assert "PG_SCAN_H" in (tmp_path / "stage/src/scan.h").read_text()
    assert (tmp_path / "stage/include/pressguard.h").is_file()


@pytest.mark.parametrize("level, total", [(1, 31), (2, 167)])
def test_a_participant_process_that_leaves_fails_all_checks_and_not_the_suite(
        tmp_path: Path, level: int, total: int) -> None:
    log = host_suite(firmware(tmp_path, CTOR % "_exit(0);"), tmp_path, level)
    assert log.startswith(f"NATIVE_SUITE passed=0 failed={total} rc=1\n"), log[:300]
