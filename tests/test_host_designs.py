"""The host suite on whole files, compiled with this machine's cc: the accepted designs pass every
draw at both levels, each wrong one fails, and only in the cases of its own function. The grader
runs the same driver and cases in a Sandbox."""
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
SMOKE = ROOT / "trusted/smoke/smoke/ps_pure.c"
# file -> (the level its function is judged at, the case prefix of that function)
WRONG = {
    "wrong_size_no_minimum": (1, "size"),
    "wrong_size_le": (1, "size"),
    "wrong_size_multiple_of_32": (2, "size"),
    "wrong_legal_ignores_base": (1, "legal"),
    "wrong_legal_takes_48": (2, "legal"),
    "wrong_layout_ignores_legality": (1, "layout"),
    "wrong_layout_touching_overlaps": (2, "layout"),
    "wrong_layout_first_kept_only": (1, "layout"),
    "wrong_layout_kept_base_only": (2, "layout"),
    "wrong_classify_22_memory": (1, "classify"),
    "wrong_classify_16_to_20": (2, "classify"),
    "wrong_classify_3_other": (1, "classify"),
    "wrong_fault_window_lt": (2, "fault"),
    "wrong_fault_window_does_not_slide": (2, "fault"),
    "wrong_fault_release_does_nothing": (2, "fault"),
    "wrong_fault_quarantine_at_second": (2, "fault"),
    "wrong_fault_wait_0": (2, "fault"),
    "wrong_fault_quarantine_at_level_1": (1, "fault"),
}


class NoBox:
    """hostjudge's sandbox without the sandbox: for a test, never for a verdict."""

    def __init__(self, work):
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        self.procs.append(subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env, **streams))
        return self.procs[-1]

    def kill(self, **_):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def build(tmp_path, source, level, flags=("-Werror",)):
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", *flags, f"-DPS_LEVEL={level}",
                    f"-I{ROOT}/firmware/include", f"-I{KIT}/labkit/native",
                    "-o", str(tmp_path / "producer"), str(ROOT / "trusted/native/driver.c"),
                    str(source)], check=True, capture_output=True, text=True)


def draws(tmp_path, level, count=DRAWS):
    """The failed case ids of each draw of the suite on the built producer."""
    for draw in range(count):
        cases = suite.cases(random.Random(7000 + draw), level)
        yield {r.id for r in hostjudge.judge(NoBox(tmp_path), cases).failed}


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("design", RIGHT, ids=lambda p: p.stem)
def test_accepted_designs_pass_twenty_of_twenty(tmp_path, design, level):
    build(tmp_path, design, level)
    assert [bad for bad in draws(tmp_path, level) if bad] == []


@pytest.mark.parametrize("level", (1, 2))
def test_the_smoke_file_passes(tmp_path, level):
    build(tmp_path, SMOKE, level)
    assert [bad for bad in draws(tmp_path, level) if bad] == []


@pytest.mark.parametrize("name", WRONG)
def test_wrong_designs_fail_twenty_of_twenty_in_their_own_function(tmp_path, name):
    level, function = WRONG[name]
    build(tmp_path, PURE / f"{name}.c", level)
    for bad in draws(tmp_path, level):
        assert bad, name
        assert {case.split("-")[0] for case in bad} == {function}, sorted(bad)


@pytest.mark.parametrize("level", (1, 2))
def test_the_starter_fails(tmp_path, level):
    build(tmp_path, ROOT / "firmware/src/ps_pure.c", level, flags=())
    for bad in draws(tmp_path, level):
        # the stub's 0 is a legal wait at level 1, so there its ps_after_fault is not caught
        want = {"size", "legal", "layout", "classify"} | ({"fault"} if level == 2 else set())
        assert {case.split("-")[0] for case in bad} == want


def test_the_named_designs_are_present():
    assert {p.stem for p in PURE.glob("wrong_*.c")} == set(WRONG)
    assert len(list(PURE.glob("right_*.c"))) == 5
