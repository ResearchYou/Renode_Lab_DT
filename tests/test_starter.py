"""Starter trees and starter patches agree; every variant patch applies to its reference."""
from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from labkit import hostjudge
from labkit.matrix import parse_expected

import suite

ROOT = Path(__file__).resolve().parents[1]
MUT = ROOT / "trusted" / "mutations"
APPLY = ROOT / "trusted" / "tools" / "apply_patch.py"


def _apply(name: str, level: int, tmp_path: Path) -> Path:
    tree = tmp_path / f"l{level}-{name}"
    shutil.copytree(ROOT / "reference" / f"firmware-l{level}", tree)
    done = subprocess.run([sys.executable, str(APPLY), str(MUT / f"l{level}" / f"{name}.patch"),
                           str(tree)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr + done.stdout
    return tree


def _tree_files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_starter_patches_rebuild_the_starter_trees(tmp_path):
    for name, level, starter in (("starter_l1", 1, ROOT / "firmware"),
                                 ("starter_l2", 2, ROOT / "levels/2/firmware")):
        built = _apply(name, level, tmp_path)
        assert _tree_files(built) == _tree_files(starter), name


# Rows of EXPECTED with no patch of their own: the pack makes their trees.
NO_PATCH = {"silent", "polling", "starter_l1_anyway", "starter_l2_anyway"}


def _rows(level: int):
    return parse_expected((MUT / "EXPECTED").read_text(encoding="utf-8"), str(level)).mutants


@pytest.mark.parametrize("level", [1, 2])
def test_every_expected_row_of_a_level_has_a_patch_of_its_driver_alone(tmp_path, level):
    names = sorted(set(_rows(level)) - NO_PATCH)
    assert names == sorted(p.stem for p in (MUT / f"l{level}").glob("*.patch"))
    reference = _tree_files(ROOT / "reference" / f"firmware-l{level}")
    for name in names:
        patch = (MUT / f"l{level}" / f"{name}.patch").read_text(encoding="utf-8")
        assert patch.startswith(f"Level: {level}\n"), name
        built = _tree_files(_apply(name, level, tmp_path))
        assert set(built) == set(reference), name
        assert [f for f in built if built[f] != reference[f]] == ["src/tm24.c"], name


@pytest.mark.parametrize("level", [1, 2])
def test_each_patched_driver_compiles_and_the_host_suite_sees_what_its_row_says(tmp_path, level):
    """The pure rows' patches fail the graded host suite's cases; every other row's pass them,
    the two __arm__ rows among them (they are right on the host)."""
    for name, row in _rows(level).items():
        if name in NO_PATCH:
            continue
        tree = _apply(name, level, tmp_path)
        assert bool(_graded_cases_wrong(tree, level, tmp_path)) == ("host-tests" in row.always), name
        if name.endswith("_on_target"):
            subprocess.run(["cc", "-std=c11", "-D__arm__", f"-I{tree}/include", "-c",
                            str(tree / "src/tm24.c"), "-o", str(tmp_path / f"{name}.o")], check=True)
            assert "#ifdef __arm__" in (tree / "src/tm24.c").read_text(encoding="utf-8")


def _graded_cases_wrong(tree: Path, level: int, tmp_path: Path) -> set[str]:
    """The judged suite's driver and cases, with plain cc and pipes instead of the sandbox."""
    exe = tmp_path / f"producer-{tree.name}"
    native = ROOT / "trusted" / "native"
    subprocess.run(["cc", "-std=gnu11", "-O2", f"-I{tree}/include",
                    f"-I{Path(hostjudge.__file__).parent / 'native'}", "-o", str(exe),
                    str(native / "driver.c"), str(tree / "src/tm24.c"),
                    str(tree / "tests/host_stubs.c")], check=True)
    cases = suite.cases(random.Random(1), level)
    lines = "".join(" ".join(["CALL", str(i), c.call, *(hostjudge._encode(a) for a in c.args)]) + "\n"
                    for i, c in enumerate(cases, 1))
    out = subprocess.run([str(exe)], input=lines.encode(), capture_output=True, timeout=30,
                         env={**os.environ, "LABKIT_REPLY_FD": "1"}).stdout.decode().splitlines()
    wrong = set()
    for i, case in enumerate(cases):
        want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
        if i >= len(out) or tuple(int(w) for w in out[i].split()[2:]) != want:
            wrong.add(case.id)
    return wrong


def _host_suite(tree: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(tree / "tests" / "run.sh")], capture_output=True, text=True)


def test_host_suite_passes_on_the_references_and_fails_on_the_starters():
    for level in (1, 2):
        done = _host_suite(ROOT / "reference" / f"firmware-l{level}")
        assert done.returncode == 0, done.stdout + done.stderr
    # level 1: 39 (CRC and compensation, no FIFO times); level 2: 21 (the FIFO times alone)
    for starter, failures in ((ROOT / "firmware", 39), (ROOT / "levels/2/firmware", 21)):
        done = _host_suite(starter)
        # a failed check, not a compile error
        assert done.returncode == 1, done.stdout + done.stderr
        assert done.stdout.splitlines()[-1] == f"{failures} failure(s)", done.stdout


def test_the_level_1_quick_check_does_not_ask_for_level_2_work(tmp_path):
    """A correct level 1 driver that leaves tm24_fifo_times empty passes the level 1 tests."""
    tree = tmp_path / "l1"
    shutil.copytree(ROOT / "reference" / "firmware-l1", tree)
    source = (tree / "src/tm24.c").read_text(encoding="utf-8")
    start = source.index("void tm24_fifo_times(")
    end = source.index("static int read_reg(")
    empty = ("void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16])\n"
             "{\n\t(void)t_wm_ms;\n\t(void)n_samples;\n\t(void)out_ms;\n}\n\n")
    (tree / "src/tm24.c").write_text(source[:start] + empty + source[end:], encoding="utf-8")
    done = _host_suite(tree)
    assert done.returncode == 0, done.stdout + done.stderr
