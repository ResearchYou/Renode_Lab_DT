"""validate.py on small hand-written level 1 logs: what each check accepts and rejects."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
import gen_plan  # noqa: E402
import validate  # noqa: E402
import cage  # noqa: E402

# four jobs, deadline order 0,1,2,3; job 3 is long enough to be pre-empted by job 0 at 10 ms
TABLE = cage.Table(period=[20, 80, 80, 80], deadline=[20, 40, 60, 70], budget=[4, 4, 4, 300],
                   emerg=[20, 160, 80, 0], critical=2)
PLAN = cage.Plan(seed=1, level=1, tables=[TABLE], ids=[0, 1, 2, 3],
                 need=[[4] * 8, [4] * 4, [4] * 4, [300] * 4])
T0 = 2000                                     # START at 1000, the grid two ticks later
END = 60_000


def runs():
    """(first step's end, job, release, first step number, steps): job 0 every 10 ms, the
    others once, job 3 pre-empted by job 0 at 10 ms."""
    out = [(T0 + 50, 0, 0, 0, 4), (T0 + 250, 1, 0, 0, 4), (T0 + 450, 2, 0, 0, 4),
           (T0 + 650, 3, 0, 0, 188), (T0 + 10_050, 0, 1, 0, 4), (T0 + 10_250, 3, 0, 188, 112),
           (T0 + 20_050, 0, 2, 0, 4), (T0 + 30_050, 0, 3, 0, 4)]
    return out


def log(steps=None, *, resp=(200, 400, 600, 15_800), extra=()):
    steps = runs() if steps is None else steps
    lines = [(0, "MODEL timecage 1 step_us=50"), (0, "TABLE 0"),
             (200, f"AN 0 order=0,1,2,3 r={','.join(map(str, resp))} ok=1"), (1000, "START")]
    begun = set()
    for first, j, n, k, count in steps:
        if (j, n) not in begun:
            begun.add((j, n))
            lines.append((first - 50, f"B {j} {n}"))
        lines += [(first + i * 50, f"S {j} {n} {k + i}") for i in range(count)]
    lines += list(extra) + [(END, "END")]
    lines.sort(key=lambda x: x[0])
    return [f"{t} {rest}" for t, rest in lines]


def judged(tmp_path, lines, plan=PLAN):
    path = tmp_path / "oven.log"
    path.write_text("\n".join(lines) + "\n")
    plan_path = tmp_path / "plan.txt"
    plan_path.write_text("\n".join(gen_plan.plan_lines(plan, iters=1000, end_us=END,
                                                       step_us=cage.STEP_US)) + "\n")
    return validate.judge(path, validate.read_plan(plan_path))["checks"]


def failed(checks):
    return {c for c, v in checks.items() if v != "pass"}


def test_the_hand_values_of_the_analysis():
    d = TABLE.us(TABLE.deadline)
    assert cage.response_times(TABLE.cost(), TABLE.us(TABLE.period), d, [0, 1, 2, 3]) == [200, 400, 600, 15_800]


def test_a_correct_log_passes(tmp_path):
    assert failed(judged(tmp_path, log())) == set()


def test_one_release_missing(tmp_path):
    steps = [r for r in runs() if r[1:3] != (0, 2)]
    assert "release-once" in failed(judged(tmp_path, log(steps)))


def test_one_step_twice(tmp_path):
    again = (T0 + 20_250, "S 0 2 3")
    assert "release-once" in failed(judged(tmp_path, log(extra=[again])))


def test_a_lower_step_while_a_higher_release_is_due(tmp_path):
    # job 3 goes on for 40 steps past job 0's grid time at 10 ms before job 0 runs
    steps = runs()
    steps[3] = (T0 + 650, 3, 0, 0, 228)
    steps[4] = (T0 + 12_050, 0, 1, 0, 4)
    steps[5] = (T0 + 12_250, 3, 0, 228, 72)
    assert failed(judged(tmp_path, log(steps))) == {"priority"}


def test_a_release_600_us_late(tmp_path):
    steps = runs()
    steps[6] = (T0 + 20_650, 0, 2, 0, 4)
    assert failed(judged(tmp_path, log(steps))) == {"release-latency"}


def test_a_wrong_analysis(tmp_path):
    assert failed(judged(tmp_path, log(resp=(200, 400, 600, 15_000)))) == {"analysis"}


def test_a_flooded_log(tmp_path):
    assert failed(judged(tmp_path, log(extra=[(59_000, "FLOOD")]))) == {"run-completes"}


def test_a_truncated_log_is_void(tmp_path):
    assert set(judged(tmp_path, log()[:-1]).values()) == {"void"}


def test_a_log_cut_inside_a_line_is_void(tmp_path):
    lines = log()[:-1] + ["59000 S 0"]
    assert set(judged(tmp_path, lines).values()) == {"void"}


def test_commands_that_differ_from_the_plan_are_void(tmp_path):
    assert set(judged(tmp_path, log(extra=[(5000, "CMD 1")])).values()) == {"void"}


@pytest.mark.parametrize("level", [2, 3])
def test_a_plan_file_reads_back_as_the_draw(tmp_path, level):
    plan = cage.draw(3, level)
    path = tmp_path / "plan.txt"
    path.write_text("\n".join(gen_plan.plan_lines(plan, iters=1000, end_us=cage.RUN_US,
                                                  step_us=cage.STEP_US)) + "\n")
    got = validate.read_plan(path)
    for name in ("level", "tables", "need", "over", "block", "stuck", "k", "window_us"):
        assert getattr(got, name) == getattr(plan, name), name
    assert got.commands == sorted(plan.commands)


HARNESS = ("src/main.c", "src/cage.c", "include/cage.h", "include/sched.h", "prj.conf", "CMakeLists.txt")


@pytest.mark.parametrize("name", HARNESS)
def test_the_harness_files_are_the_same_in_the_three_references(name):
    one, two, three = ((ROOT / f"reference/firmware-l{n}" / name).read_bytes() for n in (1, 2, 3))
    assert one == two == three
