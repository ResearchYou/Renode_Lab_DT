"""The C mutation rows: patches, names, pack, and the host suite of the pure functions."""
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "trusted" / "model"),
                str(ROOT / "trusted" / "native"), str(KIT)]

import pack  # noqa: E402
import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

import yard  # noqa: E402

STUDENT = {"src/rl_pure.c", "src/rl_pure.h", "src/raillock.c"}
SPECIAL = ["jump_to_nowhere", "idler", "look_1ms", "loop_counter", "loop_counter_tick",
           "loop_late", "loop_late_count", "never_sleeps", "poll_yield", "reset_loop_late"]
PURE = ["wrong_admits_without_point_section", "wrong_aspect_no_detection",
        "wrong_aspect_route0_green", "wrong_conflict_not_self", "wrong_need_swapped"]
TARGET_ONLY = ["arm_need_swapped"]     # the fault stands under __arm__: the host suite is green, the run is not
PACK_ONLY = {1: {"reference-graded", "starter", "starter_anyway", "silent"},
             2: {"reference-graded", "starter", "silent"}}
PATCHES = sorted((ROOT / "trusted/mutations").glob("l*/*.patch"))
EXPECTED = ROOT / "trusted/mutations/EXPECTED"


def patch_names(level):
    return sorted(list(yard.MUTANTS[level]) + list(yard.ALTERNATIVES[level])
                  + list(yard.RED_TEAM[level]) + SPECIAL + PURE + TARGET_ONLY)


def test_expected_is_what_its_generator_writes():
    import expected_rows
    assert EXPECTED.read_text(encoding="utf-8") == expected_rows.expected()


class NoBox:
    """hostjudge's sandbox without the sandbox: for a test, never for a verdict."""

    def __init__(self, work):
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        self.procs.append(subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env,
                                           **streams))
        return self.procs[-1]

    def kill(self, **_):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def applied(patch, tmp_path):
    level = int(patch.parent.name[1:])
    tree = tmp_path / "tree"
    shutil.copytree(ROOT / f"reference/firmware-l{level}", tree)
    done = subprocess.run(["git", "apply", str(patch)], cwd=tree, capture_output=True, text=True,
                          env={"GIT_CEILING_DIRECTORIES": str(tmp_path),
                               "PATH": "/usr/bin:/bin"})
    assert done.returncode == 0, done.stderr
    return tree


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_a_mutant_patch_applies_and_changes_student_files_only(patch, tmp_path):
    text = patch.read_text(encoding="ascii")
    files = re.findall(r"^\+\+\+ b/(\S+)", text, flags=re.M)
    assert files and set(files) <= STUDENT
    assert ("#if" in text) == (patch.stem == "arm_need_swapped"), "only the target's own fault uses #if"
    level = int(patch.parent.name[1:])
    for name in files:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(
            (ROOT / f"reference/firmware-l{level}" / name).read_bytes())
    # outside a repository, where git apply takes the paths as they are
    done = subprocess.run(["git", "apply", "--check", "-v", str(patch)], cwd=tmp_path,
                          capture_output=True, text=True,
                          env={"GIT_CEILING_DIRECTORIES": str(tmp_path.parent),
                               "PATH": "/usr/bin:/bin"})
    assert done.returncode == 0 and "Skipped" not in done.stderr, done.stderr


@pytest.mark.parametrize("level", (1, 2))
def test_every_mutant_of_a_level_has_a_patch_and_an_expected_line(level):
    names = patch_names(level)
    assert sorted(p.stem for p in (ROOT / f"trusted/mutations/l{level}").glob("*.patch")) == names
    expected = parse_expected(EXPECTED.read_text(), str(level))
    assert set(names) <= set(expected.mutants)
    assert set(expected.mutants) - set(names) == PACK_ONLY[level]


@pytest.mark.parametrize("level", (1, 2))
def test_the_pack_holds_every_row_of_expected(level, tmp_path):
    out = tmp_path / "pack"
    count = pack.write_pack(level, out, (3,))
    lines = (out / "ROWS.tsv").read_text().splitlines()
    rows = [line.split("\t") for line in lines]
    assert len(rows) == count and all(len(r) == 3 for r in rows)
    assert all((out / tree / "src" / name).is_file() for _, tree, _ in rows
               for name in ("rl_pure.c", "rl_pure.h", "raillock.c"))
    assert [label for label, _, _ in rows] == sorted(label for label, _, _ in rows)
    by_label = {label: (tree, env) for label, tree, env in rows}
    assert by_label["reference@s1"] == by_label["reference@s1-again"]
    assert by_label["reference-graded"][1] == ""
    assert by_label["reference@s3"] == ("reference", "RL_SEED=3")
    expected = parse_expected(EXPECTED.read_text(), str(level))
    assert {label.split("@")[0] for label, _, _ in rows} == set(expected.mutants) | {"reference"}
    for label, _, env in rows:
        if label.startswith(("silent@", "starter_anyway@")):
            assert "RL_RUN_ANYWAY=1" in env.split()
        elif label.startswith(("reference@", "reference-graded", "starter@")):
            assert "RL_RUN_ANYWAY=1" not in env.split()
    for name in patch_names(level):
        pure = name in PURE
        assert pure == pack.pure_patch(ROOT / f"trusted/mutations/l{level}" / f"{name}.patch"), name
        for s in (1, 2):
            env = by_label[f"{name}@s{s}"][1].split()
            assert f"RL_SEED={s}" in env
            assert ("RL_RUN_ANYWAY=1" in env) == pure


@pytest.mark.parametrize("level", (1, 2))
def test_two_pack_writes_are_byte_equal(level, tmp_path):
    pack.write_pack(level, tmp_path / "a", (3,))
    pack.write_pack(level, tmp_path / "b", (3,))
    a, b = tmp_path / "a", tmp_path / "b"
    files_a = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
    files_b = sorted(p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file())
    assert files_a == files_b
    assert all((a / name).read_bytes() == (b / name).read_bytes() for name in files_a)


def test_every_pure_function_row_fails_the_host_suite_and_the_others_pass(tmp_path):
    for patch in PATCHES:
        level = int(patch.parent.name[1:])
        tree = applied(patch, tmp_path / f"{level}-{patch.stem}")
        pure = tree / "src" / "rl_pure.c"
        touched = "+++ b/src/rl_pure.c" in patch.read_text(encoding="ascii")
        if not touched:
            assert pure.read_bytes() == (
                ROOT / f"reference/firmware-l{level}/src/rl_pure.c").read_bytes()
        built = tmp_path / f"{level}-{patch.stem}" / "producer"
        build = subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", "-Werror",
                                f"-I{ROOT / 'firmware' / 'include'}",
                                f"-I{ROOT / 'firmware' / 'src'}",
                                f"-I{KIT / 'labkit' / 'native'}", "-o", str(built),
                                str(ROOT / "trusted/native/driver.c"), str(pure)],
                               capture_output=True, text=True)
        assert build.returncode == 0, (patch.stem, build.stderr)
        failed = []
        for draw in range(2):
            cases = suite.cases(random.Random(7000 + draw), level)
            failed += list(hostjudge.judge(NoBox(built.parent), cases).failed)
        if touched and "__arm__" not in patch.read_text(encoding="ascii"):
            assert failed, f"{patch.parent.name}/{patch.stem} changes rl_pure.c and passes the host suite"
        else:
            assert not failed, [(patch.stem, r.id, r.detail) for r in failed[:5]]