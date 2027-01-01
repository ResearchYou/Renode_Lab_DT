"""The grader's rules without Renode or a sandbox: the busy limit, the half rule, voids, links, the table.

The runs are the committed excerpts of seed 1 (tests/data) and cuts of them; the sandbox steps
are checked with a fake box, as in TurnKeeper's tests.
"""
import gzip
import json
import types
from pathlib import Path

import pytest

from conftest import ROOT

import grade
import motor
import table
from labkit import Results
from labkit.hostjudge import CaseResult, Verdict
from labkit.sandbox import Outcome

DATA = Path(__file__).parent / "data"


def excerpt(level, name=None):
    name = name or f"l{level}s1-reference"
    with gzip.open(DATA / f"{name}.motor.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = (DATA / f"{name}.plan.txt").read_text(encoding="ascii")
    return lines, plan


def done(**over):
    run = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "output_exceeded": "",
           "end_reached": True, "wall_seconds": 10.0, "cpu_seconds": 9.0, "cpu_budget_seconds": 40.0,
           "output_limit_mib": 64.0}
    run.update(over)
    return run


def cut_at(lines, us):
    return [x for x in lines if int(x.split(" ", 1)[0]) <= us]


def scale_load(lines, share):
    out = []
    for line in lines:
        w = line.split()
        if len(w) == 4 and w[1] == "LOAD":
            w[2] = str(int(int(w[0]) * 100 * share))
            out.append(" ".join(w))
        else:
            out.append(line)
    return out


@pytest.fixture
def fly(tmp_path, monkeypatch):
    """One evaluation's run with Renode replaced by a committed excerpt (or a variant of it)."""
    def go(level=1, *, log=None, plan=None, ended=None, marker="MOTOR_PLANT_FINISHED\n", elapsed=0.0):
        monkeypatch.setenv("SC_SEED", "1")
        out = tmp_path / "out"
        out.mkdir(exist_ok=True)
        monkeypatch.setattr(grade, "OUT", out)
        flown = []
        base_log, base_plan = excerpt(level)

        def fake(resc, renode_log, *, timeout_s, cpu_budget_s, outputs, busy_limit=None):
            lines = base_log if log is None else log
            text_plan = base_plan if plan is None else plan
            (Path(resc).parent / "plan.txt").write_text(text_plan)
            (Path(resc).parent / "motor.log").write_text("".join(line + "\n" for line in lines))
            Path(renode_log).write_text(marker)
            flown.append((timeout_s, busy_limit))
            more = dict(ended or {})
            more.setdefault("busy_limit", busy_limit)
            return done(cpu_budget_seconds=cpu_budget_s, **more)
        monkeypatch.setattr(grade, "run_renode", fake)
        results = Results("t", "t")
        code = grade.emulate(results, tmp_path / "work", {}, level, grade.time.monotonic() - elapsed)
        written = results.write(out)
        doc = json.loads((out / "results.json").read_text())
        return (written if code is None else code), {c["id"]: c for c in doc["checks"]}, doc, flown
    return go


@pytest.mark.parametrize("level", [1, 2])
def test_a_complete_run_of_the_reference_passes(fly, level):
    code, checks, _, flown = fly(level)
    assert code == 0
    assert {c for c, v in checks.items() if v["passed"]} == set(table.run_checks(level))
    assert flown[0][1] == grade.BUSY_LIMIT == 0.9


def test_a_failed_check_fails_the_run(fly):
    lines, plan = excerpt(1, "l1s1-commands_read_every_100ms")
    code, checks, doc, _ = fly(1, log=lines, plan=plan)
    assert code == 1 and not doc["void"]
    assert checks["stop"]["passed"] is False
    assert "time from a stop to the bridge off" in checks["stop"]["detail"]
    assert checks["run-completes"]["passed"] is True and checks["commutation"]["passed"] is True


def stopped(us, level=1, share=0.2):
    lines, _ = excerpt(level)
    return dict(log=scale_load(cut_at(lines, us), share),
                ended={"cpu_exceeded": True, "end_reached": False, "exit_code": 152,
                       "cpu_seconds": 50.0})


def test_stopped_by_the_budget_before_half_of_the_plan_fails(fly):
    code, checks, doc, _ = fly(1, **stopped(3_800_000))
    assert code == 1 and not doc["void"] and checks["run-completes"]["passed"] is False
    assert f"limit is {grade.CPU_BUDGET_S[1]:g} s" in checks["run-completes"]["detail"]
    assert "motor.log ends at the line '3800000 STAMP'" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is True
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


@pytest.mark.parametrize("us", [4_100_000, 7_000_000])
def test_stopped_by_the_budget_past_half_of_the_plan_is_void(fly, us):
    code, _, doc, _ = fly(1, **stopped(us))
    assert code == 3 and doc["void"]


@pytest.mark.parametrize("us", [3_000_000, 7_000_000])
def test_stopped_by_the_budget_with_more_load_than_idle_allows_fails_both(fly, us):
    """60 % is under the busy limit, but a firmware awake for more than half of the time used the budget itself."""
    run = stopped(us, share=0.6)
    run["ended"].update(busy={"n0": 0.6}, busy_last={"n0": 0.6})
    code, checks, doc, _ = fly(1, **run)
    assert code == 1 and not doc["void"] and checks["idle"]["passed"] is False
    assert checks["run-completes"]["passed"] is False and "was awake and used the budget itself" in checks["run-completes"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


def stopped_at_budget_with_shares(us, level=1, shares=0.0, busy=None):
    run = stopped(us, level=level, share=shares)
    run["ended"].update(busy_limit=grade.BUSY_LIMIT,
                        busy={} if busy is None else busy,
                        busy_last={} if busy is None else busy)
    return run


def test_a_budget_stop_with_shares_at_or_under_the_limit_voids_at_any_time(fly):
    code, checks, doc, _ = fly(1, **stopped_at_budget_with_shares(3_000_000, shares=0.02, busy={"n0": 0.02}))
    assert code == 3 and doc["void"]
    assert "Every share of the processor at the pace marks was at or under 90 %" in doc["infrastructure_error"]["text"]


def test_a_budget_stop_with_no_mark_before_half_of_the_plan_fails(fly):
    lines, _ = excerpt(1)
    code, checks, doc, _ = fly(1, log=scale_load(cut_at(lines, 1_100_000), 1.0),
                              ended={"cpu_exceeded": True, "end_reached": False, "exit_code": 152,
                                     "cpu_seconds": 60.0, "busy_limit": grade.BUSY_LIMIT, "busy": {}, "busy_last": {}})
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "Firmware that never sleeps makes a simulation this slow" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is False


@pytest.mark.parametrize("level", [1, 2])
def test_a_busy_limit_stop_fails_run_completes_and_idle_with_its_share(fly, level):
    ended = {"exit_code": 155, "end_reached": False,
             "busy": {"n0": 1.0}, "busy_last": {},
             "busy_exceeded": {"machine": "n0", "share": 1.0, "at": 1.602}}
    code, checks, doc, _ = fly(level, ended=ended)
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "the limit is 90 %." in checks["run-completes"]["detail"]
    assert "kept the processor of n0 busy 100 % of the time" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is False
    assert "busy 100 % of the first 1.6 s" in checks["idle"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(level)
               if c not in ("run-completes", "idle"))


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(fly):
    ended = {"exit_code": 154, "end_reached": False,
             "cpu_abort": {"machine": "", "pc": "0x60000001", "line": "n0/cpu: CPU abort [PC=0x60000001]"}}
    code, checks, doc, _ = fly(1, ended=ended)
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "0x60000001" in checks["run-completes"]["detail"]
    assert "neither RAM nor flash" in checks["run-completes"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


def test_a_complete_run_with_a_busy_processor_fails_on_idle_alone(fly):
    lines, _ = excerpt(1)
    code, checks, _, _ = fly(1, log=scale_load(lines, 0.9))
    assert code == 1 and [c for c, v in checks.items() if v["passed"] is False] == ["idle"]
    detail = checks["idle"]["detail"]
    assert "the limit is half: wait in a blocking call or a sleep, not in a loop" in detail
    assert "of the" in detail and "instructions a never-idle processor" in detail


def test_stopped_early_with_a_busy_processor_fails_both(fly):
    code, checks, _, _ = fly(1, **stopped(3_000_000, share=1.0))
    assert code == 1 and checks["run-completes"]["passed"] is False and checks["idle"]["passed"] is False


def test_under_half_a_second_simulated_idle_is_not_run(fly):
    code, checks, _, _ = fly(1, **stopped(500_000, share=1.0))
    assert code == 1 and checks["run-completes"]["passed"] is False and checks["idle"]["passed"] is None


def test_a_complete_run_without_instruction_counts_voids(fly):
    lines, _ = excerpt(1)
    code, _, doc, _ = fly(1, log=[x for x in lines if " LOAD " not in x])
    assert code == 3 and doc["void"]


def test_a_wall_limit_voids(fly):
    code, _, doc, _ = fly(1, ended={"timed_out": True, "end_reached": False, "exit_code": 124})
    assert code == 3 and doc["void"]


@pytest.mark.parametrize("level", [1, 2])
def test_a_run_without_room_for_its_budget_is_not_started(fly, level):
    code, _, doc, flown = fly(level, elapsed=grade.EVAL_LIMIT_S - grade.CPU_BUDGET_S[level] + 1)
    assert code == 3 and doc["void"] and flown == []


def test_a_truncated_log_voids(fly):
    lines, _ = excerpt(1)
    code, checks, doc, _ = fly(1, log=cut_at(lines, 5_000_000))
    assert code == 3 and doc["void"] and not any(c["passed"] for c in checks.values())


def test_without_the_plant_finishing_line_void(fly):
    code, _, doc, _ = fly(1, marker="error CS0103\n")
    assert code == 3 and doc["void"]


def test_an_empty_log_voids(fly):
    code, _, doc, _ = fly(1, log=[])
    assert code == 3 and doc["void"]


def test_a_missing_planned_event_voids(fly):
    lines, _ = excerpt(2)
    code, _, doc, _ = fly(2, log=[x for x in lines if " C cmd " not in x])
    assert code == 3 and doc["void"]


def test_a_failing_check_names_the_log(fly):
    lines, plan = excerpt(1, "l1s1-commands_read_every_100ms")
    code, checks, doc, _ = fly(1, log=lines, plan=plan)
    assert code == 1 and checks["stop"]["passed"] is False
    stop = next(int(line.split()[0]) for line in plan.splitlines() if line.endswith(" cmd 0"))
    assert f"for the stop at t = {stop} us. Look at motor.log." in checks["stop"]["detail"]
    assert next(c for c in doc["checks"] if c["id"] == "stop")["at"] == [stop / 1e6]


@pytest.mark.parametrize("level", [1, 2])
def test_only_the_two_files_are_taken(tmp_path, level):
    mine = tmp_path / "fw"
    for name in (*grade.STUDENT_FILES, "src/main.c", "prj.conf"):
        (mine / name).parent.mkdir(parents=True, exist_ok=True)
        (mine / name).write_text("/* mine */\n")
    app, why = grade.assemble(ROOT / "firmware", mine, tmp_path / "work")
    assert why == ""
    assert (app / "src/steadycut.c").read_text() == "/* mine */\n"
    assert (app / "src/main.c").read_bytes() == (ROOT / "firmware/src/main.c").read_bytes()
    assert (app / "prj.conf").read_bytes() == (ROOT / "firmware/prj.conf").read_bytes()


@pytest.mark.parametrize("what", ["file", "folder"])
def test_links_are_refused(tmp_path, what):
    real = tmp_path / "real"
    (real / "src").mkdir(parents=True)
    (real / "src/steadycut.c").write_text("/* real */\n")
    mine = tmp_path / "fw"
    mine.mkdir(parents=True)
    if what == "file":
        (mine / "src").mkdir()
        (mine / "src/sc_pure.c").write_text("/* mine */\n")
        (mine / "src/steadycut.c").symlink_to(real / "src/steadycut.c")
    else:
        (mine / "src").symlink_to(real / "src")
    _, why = grade.assemble(ROOT / "firmware", mine, tmp_path / "work")
    assert "is a link" in why


def test_a_file_that_is_too_large_is_refused(tmp_path):
    mine = tmp_path / "fw"
    for name in grade.STUDENT_FILES:
        (mine / name).parent.mkdir(parents=True, exist_ok=True)
        (mine / name).write_text("/* mine */\n")
    (mine / "src/sc_pure.c").write_bytes(b" " * (grade.MAX_FILE_BYTES + 1))
    assert grade.assemble(ROOT / "firmware", mine, tmp_path / "work")[1]


@pytest.mark.parametrize("level", [1, 2])
def test_the_table_is_the_models(level):
    checks = motor.CHECKS_1 + (motor.CHECKS_2 if level >= 2 else ())
    assert set(table.run_checks(level)) == set(checks) | {"idle", "run-completes"}
    assert sum(r.weight for r in table.rows(level)) == (16 if level == 1 else 30)
    assert [r.id for r in table.rows(level)] == [
        "build", "host-tests", "trusted-inputs", "run-completes",
        *[c for c in motor.ORDER if c in checks]]


@pytest.mark.parametrize("level", [1, 2])
def test_scenario_yaml_lists_the_tables_checks(level):
    import re
    text = (ROOT / "scenario.yaml").read_text()
    listed = re.findall(r"  - ([a-z-]+)", re.search(rf"checks_level{level}:\n((?:  - [a-z-]+\n)+)", text)[1])
    assert listed == [r.id for r in table.rows(level)]


def test_the_first_four_checks_are_the_harness_ones():
    rows = [r.id for r in table.rows(2)]
    assert rows[:4] == ["build", "host-tests", "trusted-inputs", "run-completes"]
    assert rows[4:] == [c for c in motor.ORDER if c in motor.CHECKS_2 or c == "idle"]


class _Box:
    def __init__(self, work):
        self.work = work

    def put(self, app, name):
        pass

    def run(self, argv, limits=None):
        return Outcome(0, None, False, b"built ok", False, 0, 1.0)

    def fetch(self, src, dest, magic=None):
        Path(dest).write_bytes(b"\x7fELF")


class _Ctx:
    def __init__(self, box):
        self.box = box

    def __enter__(self):
        return self.box

    def __exit__(self, *exc):
        return False


@pytest.mark.parametrize("run_anyway,red", [(False, True), (True, False)])
def test_a_red_host_suite_ends_the_run_unless_SC_RUN_ANYWAY(tmp_path, monkeypatch, run_anyway, red):
    out = tmp_path / "out"
    out.mkdir()
    box = _Box(tmp_path / "box")
    box.work.mkdir()
    (tmp_path / "work").mkdir()
    monkeypatch.setattr(grade, "OUT", out)
    monkeypatch.setattr(grade, "SCRIPTS", tmp_path / "scripts")
    monkeypatch.setattr(grade, "HARNESS_ROOT", tmp_path / "harness")
    monkeypatch.setattr(grade, "Sandbox", lambda **kw: _Ctx(box))
    monkeypatch.setattr(grade, "build_producer", lambda *a, **kw: Outcome(0, None, False, b"", False, 0, 0.5))
    monkeypatch.setattr(grade, "judge", lambda box, cases: Verdict(
        [CaseResult("commutate code 5 dir 1", False, "commutate returned 0, -1, -1")]))
    results = Results("t", "t")
    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    (app / "src/sc_pure.c").write_text("/* mine */\n")
    red_stage = grade.participant_steps(results, app, tmp_path / "work",
                                        [object()], run_anyway, {}, 1)
    results.write(out)
    doc = json.loads((out / "results.json").read_text())
    checks = {c["id"]: c for c in doc["checks"]}
    assert checks["host-tests"]["passed"] is False
    assert checks["build"]["passed"] is True
    assert red_stage == ("" if run_anyway else "host suite")
