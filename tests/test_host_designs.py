"""The host suite on whole files, compiled with this machine's cc: the four right designs pass
every draw, each wrong one fails 20 of 20 draws and only in its own function's groups, the stubs
fail.  The grader runs the same driver and cases in a Sandbox."""
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
PURE = ROOT / "tests" / "data" / "pure"
sys.path[:0] = [str(ROOT / "trusted" / "native"), str(KIT)]

import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402

DRAWS = 20
RIGHT = sorted(PURE.glob("right_*.c"))
STEP = {"track", "ends"}
WRONG = {
    "wrong_counts_truncated": {"counts"},
    "wrong_counts_over_4096": {"counts"},
    "wrong_power_truncated": {"power"},
    "wrong_power_in_uw": {"power"},
    "wrong_mean_truncated_powers": {"mean"},
    "wrong_mean_overflows": {"mean"},
    "wrong_mean_over_n_minus_1": {"mean"},
    "wrong_step_ignores_direction": STEP,
    "wrong_step_turned_round": STEP,
    "wrong_step_forgets_dir": STEP,
    "wrong_step_not_clamped": STEP,
    "wrong_step_stuck_at_end": STEP,
    "wrong_stage_14400_exclusive": {"stage"},
    "wrong_stage_ends_at_14200": {"stage"},
    "wrong_stage_no_hysteresis": {"stage"},
    "wrong_stage_never_ends": {"stage"},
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
    work = tmp_path / Path(source).stem
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", *flags, f"-I{KIT}/labkit/native",
                    f"-I{ROOT}/firmware/include", f"-I{ROOT}/firmware/src",
                    "-o", str(work / "producer"), str(ROOT / "trusted/native/driver.c"),
                    str(source)], check=True, capture_output=True, text=True)
    return work


def judged(work, cases):
    return hostjudge.judge(NoBox(work), cases)


def draws(work, level, count=DRAWS):
    for seed in range(count):
        yield judged(work, suite.cases(random.Random(seed), level))


def test_every_file_is_listed():
    assert len(RIGHT) == 4
    assert {p.stem for p in PURE.glob("wrong_*.c")} == set(WRONG)


@pytest.mark.parametrize("source", RIGHT, ids=lambda p: p.stem)
def test_a_right_design_passes_every_draw(tmp_path, source):
    work = build(tmp_path, source)
    for level in (1, 2):
        for verdict in draws(work, level, DRAWS if level == 1 else 2):
            assert verdict.ok, verdict.failed[:3]


@pytest.mark.parametrize("name", WRONG)
def test_a_wrong_design_fails_every_draw_in_its_own_groups(tmp_path, name):
    work = build(tmp_path, PURE / f"{name}.c", flags=())
    seen = set()
    for verdict in draws(work, 1):
        groups = {r.id.split("-")[0] for r in verdict.failed}
        assert groups and groups <= WRONG[name], groups
        seen |= groups
    print(f"{name}: {DRAWS} of {DRAWS} draws failed, groups {sorted(seen)}")


def test_the_stubs_fail_every_group(tmp_path):
    work = build(tmp_path, ROOT / "firmware/src/hc_pure.c")
    for verdict in draws(work, 1):
        assert {r.id.split("-")[0] for r in verdict.failed} == set(suite.GROUPS)


@pytest.mark.parametrize("source", RIGHT, ids=lambda p: p.stem)
def test_the_sample_suite_passes_a_right_design(source):
    done = subprocess.run([str(ROOT / "firmware/tests/run.sh"), str(source), "-Wextra",
                           "-Werror"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[-1] == "20 passed, 0 failed"


@pytest.mark.parametrize("name", WRONG)
def test_the_sample_suite_fails_a_wrong_design(name):
    done = subprocess.run([str(ROOT / "firmware/tests/run.sh"), str(PURE / f"{name}.c")],
                          capture_output=True, text=True)
    assert done.returncode != 0 and "FAIL" in done.stdout
