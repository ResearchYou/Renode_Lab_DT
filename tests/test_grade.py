"""The grader's own rules, without a sandbox or Renode: what fails, what voids, what is taken."""
import json
import os
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.pop("LABKIT_DIR", None)
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/native"), str(ROOT / "trusted/model")]
import gen_plan  # noqa: E402
import grade  # noqa: E402
import suite  # noqa: E402
import table  # noqa: E402
import watch  # noqa: E402


def evaluate(tmp_path, monkeypatch, level=1, *, keep=1.0, cpu=False, timed_out=False, elapsed=0.0, cut_line=False, cpu_abort=None):
    """One emulate() with Renode replaced: the model's log of seed 1, cut at `keep` of its plan."""
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    (tmp_path / "out").mkdir()
    plan = watch.draw(1, level)
    lines, dumps = watch.run(plan, watch.Ref)
    stamps = []

    def fake_script(**kw):
        return "quit\n"

    def fake_run(resc, log, **kw):
        planned = float(Path(resc).read_text().split(" t=")[1].split()[0].strip('"'))
        end = int(planned * keep * 1e6)
        kept = [x for x in lines if keep == 1.0 or int(x.split()[0]) <= end]
        kept += [f"{t} STAMP" for t in range(100_000, end, 100_000)]
        kept.sort(key=lambda x: int(x.split()[0]))
        text = "".join(x + "\n" for x in kept)
        (Path(resc).parent / "bench.log").write_text(text[:-1] if cut_line else text)
        (Path(resc).parent / "store.txt").write_text(watch.dump_text(dumps))
        stamps.append(kw)
        return {"exit_code": 154 if cpu_abort else (-9 if cpu or timed_out else 0), "cpu_exceeded": cpu,
                "timed_out": timed_out, "output_exceeded": "", "end_reached": not (cpu or timed_out or cpu_abort),
                "cpu_seconds": 30.0, "cpu_budget_seconds": 30.0, "wall_seconds": 5.0,
                "cpu_abort": cpu_abort}

    monkeypatch.setattr(grade.gen_resc, "script", fake_script)
    monkeypatch.setattr(grade.gen_resc, "symbols", lambda elf: {})
    monkeypatch.setattr(grade, "run_renode", fake_run)
    monkeypatch.setenv("SW_SEED", "1")
    results = grade.Results(grade.SCENARIO, "t", variant="t")
    work = tmp_path / "work"
    work.mkdir()
    grade.emulate(results, work, {}, level, grade.time.monotonic() - elapsed)
    code = results.write(tmp_path / "out")
    data = json.loads((tmp_path / "out/results.json").read_text())
    return code, {c["id"]: c for c in data["checks"]}, stamps


def test_a_complete_run_of_the_reference_passes(tmp_path, monkeypatch):
    code, checks, ran = evaluate(tmp_path, monkeypatch)
    assert code == 0 and all(checks[c]["passed"] for c in table.run_checks(1)), checks
    assert ran[0]["cpu_budget_s"] == grade.CPU_BUDGET_S[1] < ran[0]["timeout_s"]


def test_stopped_by_the_budget_before_half_of_the_plan_fails(tmp_path, monkeypatch):
    code, checks, _ = evaluate(tmp_path, monkeypatch, keep=0.2, cpu=True)
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert "bench.log ends at the line '" in checks["run-completes"]["detail"]


def test_stopped_by_the_budget_past_half_of_the_plan_is_void(tmp_path, monkeypatch):
    code, checks, _ = evaluate(tmp_path, monkeypatch, keep=0.7, cpu=True)
    assert code == 3 and checks["run-completes"]["passed"] is not False


def test_a_wall_limit_voids(tmp_path, monkeypatch):
    assert evaluate(tmp_path, monkeypatch, keep=0.2, timed_out=True)[0] == 3


def test_a_run_without_room_for_its_budget_is_not_started(tmp_path, monkeypatch):
    code, _, ran = evaluate(tmp_path, monkeypatch, elapsed=grade.EVAL_LIMIT_S - grade.CPU_BUDGET_S[1] / 2)
    assert code == 3 and not ran


def test_a_truncated_log_voids(tmp_path, monkeypatch):
    assert evaluate(tmp_path, monkeypatch, cut_line=True)[0] == 3


def test_level_1_is_built_without_the_students_hooks():
    assert "-DSW_JOB_HOOKS=0" in grade.build_command(1, "/w")
    assert not any("SW_JOB_HOOKS" in a for a in grade.build_command(2, "/w"))
    assert "SW_NO_JOB_HOOKS" in (ROOT / "firmware/CMakeLists.txt").read_text()
    jobs = (ROOT / "firmware/src/jobs.c").read_text()
    assert "JOB_HOOK(sw_job_begin, id);" in jobs and "JOB_HOOK(sw_job_end, id);" in jobs


def test_the_host_suite_is_given_the_level():
    ids = [{c.id for c in suite.cases(random.Random(1), level)} for level in (1, 2)]
    assert ids[0] < ids[1]
    assert "suite.cases(random.Random(secrets.randbits(64)), level)" in Path(grade.__file__).read_text()


def student(tmp_path):
    firmware = tmp_path / "fw"
    (firmware / "src").mkdir(parents=True)
    for name in grade.STUDENT_FILES:
        (firmware / name).write_text("/* mine */\n")
    (firmware / "src/jobs.c").write_text("/* not taken */\n")
    return firmware


def test_only_the_two_files_are_taken(tmp_path):
    app, why = grade.assemble(ROOT / "firmware", student(tmp_path), tmp_path / "w")
    assert not why and (app / "src/watch.c").read_text() == "/* mine */\n"
    assert (app / "src/jobs.c").read_text() == (ROOT / "firmware/src/jobs.c").read_text()


@pytest.mark.parametrize("what", ["file", "folder"])
def test_links_are_refused(tmp_path, what):
    firmware = student(tmp_path)
    if what == "file":
        (firmware / "src/watch.c").unlink()
        (firmware / "src/watch.c").symlink_to("/etc/passwd")
    else:
        (firmware / "src").rename(firmware / "real")
        (firmware / "src").symlink_to("real")
    assert "link" in grade.assemble(ROOT / "firmware", firmware, tmp_path / "w")[1]


def test_a_second_definition_of_a_harness_name_is_seen():
    one = "08000100 T sw_udf0\n08000200 t sw_panic_here\n"
    assert grade.doubled_names(one) == []
    assert grade.doubled_names(one + "08000300 t sw_panic_here\n") == ["sw_panic_here"]


def test_the_table_is_the_models():
    for level in (1, 2):
        assert set(table.run_checks(level)) == set(watch.checks(level))
        assert all(table.BY_ID[c].weight == watch.WEIGHTS[c] for c in watch.checks(level))
    assert [sum(r.weight for r in table.rows(level)) for level in (1, 2)] == [24, 36]


ABORT = {"machine": "", "pc": "0x60000001",
         "line": "[ERROR] cpu: CPU abort [PC=0x60000001]: Trying to execute code outside RAM or ROM at 0x60000001."}


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(tmp_path, monkeypatch):
    code, checks, _ = evaluate(tmp_path, monkeypatch, cpu_abort=ABORT)
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert "0x60000001" in checks["run-completes"]["detail"]
    assert "neither RAM nor flash" in checks["run-completes"]["detail"]


@pytest.mark.parametrize("machine, participants, cause, code", [
    ("pump", r"pump", "firmware", 1),
    ("bench", r"pump", "platform", 3),
])
def test_with_several_machines_a_jump_to_nowhere_is_the_firmwares_only_on_its_own(tmp_path, machine,
                                                                                   participants, cause, code):
    from labkit import Results, completion
    log = tmp_path / "bench.log"
    log.write_text("0 BOOT 0\n100000 STAMP\n200000 END lives=1\n")
    trusted = completion.TrustedLog("bench log", log, stamp=r"(\d+) STAMP", reached=False)
    run = {"planned_seconds": 0.4, "exit_code": 154, "end_reached": False, "cpu_exceeded": False,
           "timed_out": False, "output_exceeded": "", "cpu_abort": {**ABORT, "machine": machine}}
    ending = completion.judge(run, [trusted], participants=participants)
    assert ending.cause == cause and "0x60000001" in ending.text
    results = Results("stm32f4-stackwatch", "t", variant="t")
    got = ending.stop(results, grade.table.table(1), tmp_path)
    assert got == code
    data = json.loads((tmp_path / "results.json").read_text())
    assert data["verdict"] == ("fail" if code == 1 else "void")
    if cause == "platform":
        assert machine in data["infrastructure_error"]["text"]
