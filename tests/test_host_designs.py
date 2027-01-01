"""The host suite on whole files, compiled with this machine's cc: the accepted designs and the
smoke's file pass every draw, each wrong one fails, and only in the groups of the functions its
change reaches. The grader runs the same driver and cases in a Sandbox."""
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
PURE = ROOT / "tests" / "data" / "pure"
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"), str(KIT)]

import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402

DRAWS = 20
RIGHT = sorted(PURE.glob("right_*.c"))
SMOKE = ROOT / "trusted/smoke/smoke/rl_pure.c"
ALL = {"conflict", "points_need", "admits", "aspect"}
WRONG = {
    "wrong_conflict_signal_only": {"conflict"},
    "wrong_conflict_not_self": {"conflict"},
    "wrong_conflict_misses_point_section": {"conflict"},
    "wrong_conflict_not_symmetric": {"conflict"},
    "wrong_need_swapped": {"points_need", "aspect"},    # its rl_aspect asks rl_points_need
    "wrong_need_exit_point": {"points_need"},
    "wrong_need_zero_one": {"points_need"},
    "wrong_admits_without_point_section": {"admits", "aspect"},  # these three: aspect asks admits
    "wrong_admits_or": {"admits", "aspect"},
    "wrong_admits_any_section": {"admits", "aspect"},
    "wrong_aspect_no_detection": {"aspect"},
    "wrong_aspect_either_bit": {"aspect"},
    "wrong_aspect_p1_only": {"aspect"},
    "wrong_aspect_both_points": {"aspect"},
    "wrong_aspect_no_sections": {"aspect"},
    "wrong_aspect_route0_green": {"aspect"},
}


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


def build(tmp_path, source, flags=("-Wextra", "-Werror")):
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", *flags,
                    f"-I{ROOT}/firmware/include", f"-I{ROOT}/firmware/src",
                    f"-I{KIT}/labkit/native",
                    "-o", str(tmp_path / "producer"), str(ROOT / "trusted/native/driver.c"),
                    str(source)], check=True, capture_output=True, text=True)


def draws(tmp_path, level, count=DRAWS):
    """The failed groups' functions of each draw of the suite on the built producer."""
    for draw in range(count):
        cases = suite.cases(random.Random(7000 + draw), level)
        call = {c.id: c.call for c in cases}
        yield {call[r.id] for r in hostjudge.judge(NoBox(tmp_path), cases).failed}


@pytest.mark.parametrize("design", [*RIGHT, SMOKE], ids=lambda p: p.stem)
def test_right_designs_and_the_smoke_pass_twenty_of_twenty(tmp_path, design):
    build(tmp_path, design)
    # both levels have the same cases: ten draws each
    assert [bad for level in (1, 2) for bad in draws(tmp_path, level, DRAWS // 2) if bad] == []


@pytest.mark.parametrize("name", WRONG)
def test_wrong_designs_fail_twenty_of_twenty_in_their_own_functions(tmp_path, name):
    build(tmp_path, PURE / f"{name}.c")
    assert list(draws(tmp_path, 1)) == [WRONG[name]] * DRAWS


@pytest.mark.parametrize("level", (1, 2))
def test_the_starter_fails(tmp_path, level):
    build(tmp_path, ROOT / "firmware/src/rl_pure.c")
    assert list(draws(tmp_path, level)) == [ALL] * DRAWS


def test_the_named_designs_are_present():
    assert {p.stem for p in PURE.glob("wrong_*.c")} == set(WRONG)
    assert len(RIGHT) == 5


def sample(*args):
    return subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"), *args],
                          capture_output=True, text=True, check=False)


@pytest.mark.parametrize("design", [*RIGHT, SMOKE], ids=lambda p: p.stem)
def test_the_participants_sample_suite_accepts_every_right_design(design):
    ran = sample(str(design), "-Wextra", "-Werror")
    assert ran.returncode == 0 and "24 passed, 0 failed" in ran.stdout, ran.stdout + ran.stderr


def test_the_participants_sample_suite_fails_the_starter():
    ran = sample()
    assert ran.returncode == 1 and "FAIL" in ran.stdout, ran.stdout + ran.stderr


def test_the_sample_suite_has_at_most_24_cases_and_not_the_route_table():
    text = (ROOT / "firmware/tests/test_pure.c").read_text()
    ran = sample(str(RIGHT[0]))
    assert len([x for x in ran.stdout.splitlines() if x.startswith(("ok ", "FAIL "))]) == 24
    routes = {int(r) for r in __import__("re").findall(r"rl_points_need\((\d)", text)}
    assert routes == {1, 4, 6, 7}
