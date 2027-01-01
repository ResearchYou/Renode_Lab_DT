"""grade.py: what is built, the script, and how a run ends. Sandbox and Renode are not started."""
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import grade  # noqa: E402

DATA = Path(__file__).parent / "data"


def tree(at: Path, files: dict) -> Path:
    for name, text in files.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        (at / name).write_text(text)
    return at


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    given = tree(tmp_path / "given", {
        "src/main.c": "given main\n", "src/ss_bench.c": "given bench\n",
        "include/ss.h": "given ss\n", "include/ss_pure.h": "given pure\n", "prj.conf": "CONFIG_MPU=y\n"})
    fw = tree(tmp_path / "fw", {
        "src/main.c": "given main\n", "src/ss_bench.c": "given bench\n",
        "include/ss.h": "given ss\n", "include/ss_pure.h": "given pure\n", "prj.conf": "CONFIG_MPU=y\n",
        "src/ss_pure.c": "pure\n", "src/ss_pure.h": "pureh\n", "src/slidestage.c": "stage\n",
        "tests/run.sh": "sample\n"})
    (tmp_path / "work").mkdir()
    (tmp_path / "out").mkdir()
    for name, value in (("GIVEN", given), ("FIRMWARE", fw), ("WORK", tmp_path / "work"), ("OUT", tmp_path / "out")):
        monkeypatch.setattr(grade, name, value)
    return fw, given, tmp_path


def test_the_tree_is_given_plus_three_files(dirs):
    fw, given, tmp = dirs
    tree(fw, {"src/ss.h": "mine\n", "src/ss_bench.c": "changed\n",
              "prj.conf": "CONFIG_MPU=n\n"})
    app, problem = grade.assemble(tmp / "work")
    assert problem == ""
    got = {p.relative_to(app).as_posix(): p.read_text() for p in app.rglob("*") if p.is_file()}
    want = {p.relative_to(given).as_posix(): p.read_text() for p in given.rglob("*") if p.is_file()}
    assert got == {**want, "src/ss_pure.c": "pure\n", "src/ss_pure.h": "pureh\n",
                   "src/slidestage.c": "stage\n"}
    assert grade.not_used() == ["prj.conf", "src/ss.h", "src/ss_bench.c"]
    assert grade.unused_line(list("abcdefg")) == "; not used: a, b, c, d, e and 2 more"
    assert grade.unused_line([]) == ""


@pytest.mark.parametrize("name", grade.SUBMITTED)
@pytest.mark.parametrize("what, words", (("missing", "is missing"), ("link", "is a link"),
                                         ("directory", "is a directory"), ("big", "at most 262144")))
def test_a_file_that_cannot_be_taken(dirs, name, what, words):
    fw, _, tmp = dirs
    (fw / name).unlink()
    if what == "link":
        (tmp / "secret").write_text("not yours")
        (fw / name).symlink_to(tmp / "secret")
    elif what == "directory":
        (fw / name).mkdir()
    elif what == "big":
        (fw / name).write_bytes(b" " * (grade.MAX_SOURCE + 1))
    app, problem = grade.assemble(tmp / "work")
    assert problem.startswith(name) and words in problem
    assert not (app / name).exists()


def test_src_as_a_link_is_not_followed(dirs):
    fw, _, tmp = dirs
    (fw / "src").rename(tmp / "elsewhere")
    (fw / "src").symlink_to(tmp / "elsewhere")
    _, problem = grade.assemble(tmp / "work")
    assert "src is not a directory of your own" in problem
    assert "src" in grade.not_used()


def test_a_missing_file_fails_the_build_without_a_sandbox(dirs, monkeypatch):
    fw, _, tmp = dirs
    (fw / "src/slidestage.c").unlink()
    monkeypatch.setattr(grade, "Sandbox", None)
    results = grade.Results("slidestage", "SlideStage")
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(results, app, problem, [], False) == "build"
    assert results.stop_after("build", grade.checks.table(1), tmp / "out") == 1
    rows = {r["id"]: r for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert rows["build"]["passed"] is False and "src/slidestage.c is missing" in rows["build"]["detail"]
    assert rows["build"]["hint"]


def test_level_limits_and_evidence(monkeypatch):
    assert grade.LEVEL in (1, 2)
    assert grade.CPU_BUDGET_S == {1: 410.0, 2: 430.0}
    assert grade.WALL_LIMIT_S == {1: 930.0, 2: 1080.0}
    assert grade.NORMAL_S == {1: 2.4, 2: 8.8}
    assert grade.Results("slidestage", "SlideStage").to_dict()["evidence_files"] == ["stage.log"]
    monkeypatch.setenv("SS_CPU_BUDGET_S", "12.5")
    monkeypatch.setenv("SS_WALL_LIMIT_S", "30")
    assert grade.cpu_budget(1) == 12.5 and grade.wall_limit(2) == 30.0
    monkeypatch.delenv("SS_CPU_BUDGET_S")
    monkeypatch.delenv("SS_WALL_LIMIT_S")
    assert grade.cpu_budget(1) == 410.0 and grade.wall_limit(1) == 930.0
    assert all(grade.WALL_LIMIT_S[n] > 2 * grade.CPU_BUDGET_S[n] for n in (1, 2))


@pytest.mark.parametrize("level, normal", ((1, "2.400000"), (2, "8.800000")))
def test_the_script_is_gen_rescs_with_this_harness_and_an_end_marker(tmp_path, level, normal):
    (tmp_path / "plan.txt").write_text(f"SSPLAN 1\nlevel {level}\nseed 1\nEND\n")
    text = grade.write_script(tmp_path / "fw.elf", tmp_path / "plan.txt", tmp_path, level).read_text()
    rows = text.splitlines()
    assert rows[0] == f"include @{grade.HARNESS / 'renode/StagePlant.cs'}"
    assert rows[-1] == "quit" and rows[-2].startswith('echo "LABKIT-END ') and rows[-2].endswith(f't={normal}"')
    own = grade.gen_resc.script(elf=tmp_path / "fw.elf", plan=tmp_path / "plan.txt", out=tmp_path).splitlines()
    marks = [r for r in rows if "LABKIT-AT " in r and "emulation RunFor" not in r]
    assert len(marks) == grade.MARK_SLICES - 1
    assert "busy=" in marks[0] and "\'stage:\'" in marks[0]
    assert sum("emulation RunFor" in r for r in rows) == grade.MARK_SLICES
    plain = [r for r in rows if "LABKIT-AT " not in r and "emulation RunFor" not in r]
    plain_own = [r for r in own if "emulation RunFor" not in r]
    assert plain[1:-3] == plain_own[1:-1]


def test_end_time_reads_only_complete_end_lines(tmp_path):
    p = tmp_path / "stage.log"
    p.write_text("0 STAMP\n2400000 END\n")
    assert grade.end_time(p) == 2.4
    p.write_text("2400000 END")
    assert grade.end_time(p) is None
    p.write_text("0 MODEL slidestage 1 level=1 seed=1\n100000 STAMP\n200000 END\n")
    assert grade.end_time(p) == 0.2


def flown(level):
    stem = "l1s1-ref" if level == 1 else "l2s1-ref"
    with gzip.open(DATA / f"{stem}.stage.log.gz", "rt", encoding="ascii") as handle:
        return handle.read().splitlines()


def flight(dirs, monkeypatch, level=1, cut_us=None, renode_log="STAGE_PLANT_END t=2400000 requests=1\n",
           **ran):
    """emulate() of a level, seed 1, with the flown log in Renode's place, cut after cut_us."""
    _, _, tmp = dirs
    lines = flown(level)
    if cut_us is not None:
        lines = [x for x in lines if int(x.split()[0]) <= cut_us]
    seen = {}

    def fake_run(script, log, **kwargs):
        seen.update(kwargs)
        (tmp / "work/stage.log").write_text("".join(x + "\n" for x in lines))
        (tmp / "work/console.log").write_text("boot\n")
        (tmp / "work/trace.log").write_text("not evidence\n")
        log.write_text(renode_log)
        return {"exit_code": 0, "cpu_abort": None, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 1.0,
                "cpu_seconds": 25.0, "cpu_budget_seconds": None, **ran}

    monkeypatch.setattr(grade, "LEVEL", level)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    (tmp / "work/plan.txt").unlink(missing_ok=True)
    results = grade.Results("slidestage", "SlideStage")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1)
    rows = {r["id"]: r["passed"] for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert (seen["hold_stdin"] is True and seen["timeout_s"] == grade.WALL_LIMIT_S[level]
            and seen["cpu_budget_s"] == grade.CPU_BUDGET_S[level]
            and seen["busy_limit"] == grade.BUSY_LIMIT == 2.0)
    assert seen["args"] == ("--disable-xwt", "--console", "--plain")
    return code, rows


def test_a_flown_log_passes_with_25_points(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch)
    assert code == 0 and all(rows.values()) and set(rows) == set(grade.checks.ids(1))
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    assert sum(r["weight"] for r in doc["checks"]) == 25
    assert doc["evidence_files"] == ["stage.log"]
    assert doc["run"]["seed"] == 1 and doc["run"]["virtual_seconds"] == 2.4
    assert doc["run"]["renode_cpu_seconds"] == 25.0 and doc["run"]["renode_wall_seconds"] == 1.0
    out = dirs[2] / "out"
    for name in ("stage.log", "plan.txt", "run.resc", "renode.log", "console.log"):
        assert (out / name).is_file()
    assert not (out / "trace.log").exists()


def test_level_2_log_passes_with_37_points(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch, level=2, renode_log="STAGE_PLANT_END t=8800000 requests=1\n")
    assert code == 0 and all(rows.values()) and len(rows) == 17
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    assert sum(r["weight"] for r in doc["checks"]) == 37


STOPPED = {"cpu_exceeded": True, "end_reached": False, "exit_code": 152, "cpu_budget_seconds": 5.0}


def test_the_budget_before_half_of_2_4_s_is_the_firmwares(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch, cut_us=1_000_000, renode_log="", **STOPPED)
    assert code == 1 and rows["run-completes"] is False
    assert [i for i, ok in rows.items() if ok is False] == ["run-completes"]
    assert rows["answers"] is None


@pytest.mark.parametrize("cut, ran", ((1_600_000, STOPPED),
                                      (1_000_000, {"timed_out": True, "end_reached": False, "exit_code": 124})))
def test_the_budget_after_half_and_the_wall_limit_are_void(dirs, monkeypatch, cut, ran):
    code, rows = flight(dirs, monkeypatch, cut_us=cut, renode_log="", **ran)
    assert code == 3 and False not in rows.values()


def test_a_plant_error_is_void_on_a_whole_log(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch,
                        renode_log="STAGE PLANT ERROR: invalid plan\nSTAGE_PLANT_END t=2400000\n")
    assert code == 3 and False not in rows.values() and rows["run-completes"] is None


def test_a_cpu_abort_is_a_fail_that_names_the_address(dirs, monkeypatch):
    abort = {"machine": "", "pc": "0x60000001",
             "line": "cpu: CPU abort [PC=0x60000001]: ..."}
    code, rows = flight(dirs, monkeypatch, cut_us=200_000, renode_log="", exit_code=154,
                        end_reached=False, cpu_abort=abort)
    assert code == 1 and rows["run-completes"] is False
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    row = next(r for r in doc["checks"] if r["id"] == "run-completes")
    assert "0x60000001" in row["detail"]


@pytest.mark.parametrize("share, expected", ((0.97, "fail"), (0.05, "void")))
@pytest.mark.parametrize("fraction", (0.20, 0.60, 1.10))
def test_a_budget_stop_with_a_busy_or_sleeping_processor(dirs, monkeypatch, share, expected, fraction):
    """Fabricated logs (no flight) at 20 %, 60 % and 110 % of the plan: busy 97 % fails
    run-completes and idle, busy 5 % is void."""
    _, _, tmp = dirs
    level = 2
    lines = flown(level)
    end_us = 8_800_000
    cut_us = int(fraction * end_us)
    cut = [x for x in lines if int(x.split()[0]) <= cut_us]
    if fraction >= 1.0:
        cut = [x for x in cut if not x.endswith(" END")]
        for stamp in range(9_000_000, cut_us, 100_000):
            cut.append(f"{stamp} STAMP")
    def fake_run(script, log, **kwargs):
        (tmp / "work/stage.log").write_text("".join(x + "\n" for x in cut))
        (tmp / "work/console.log").write_text("boot\n")
        log.write_text("")
        return {"exit_code": 152, "cpu_abort": None, "cpu_exceeded": True, "timed_out": False,
                "output_exceeded": "", "end_reached": False, "wall_seconds": 1.0,
                "cpu_seconds": 430.0, "cpu_budget_seconds": 430.0,
                "busy_limit": grade.BUSY_LIMIT, "busy": {"stage": share},
                "busy_last": {"stage": share}, "busy_exceeded": None}
    monkeypatch.setattr(grade, "LEVEL", level)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    results = grade.Results("slidestage", "SlideStage")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1)
    doc = json.loads((tmp / "out/results.json").read_text())
    rows = {r["id"]: r for r in doc["checks"]}
    if expected == "fail":
        assert code == 1 and not doc["void"]
        assert rows["run-completes"]["passed"] is False and rows["idle"]["passed"] is False
        assert "97 %" in rows["idle"]["detail"]
        assert "the limit is 50 %" in rows["idle"]["detail"]
    else:
        assert code == 3 and doc["void"]
        assert rows["run-completes"]["passed"] is None and rows["idle"]["passed"] is None


def test_a_complete_run_with_a_busy_processor_fails_idle_only(dirs, monkeypatch):
    """The two LOAD lines of a completed reference log: 97 % fails idle, 5 % passes."""
    _, _, tmp = dirs
    lines = flown(2)
    # replace the two LOAD lines by a 97 % share (the rest of the log is untouched)
    loads = [i for i, x in enumerate(lines) if x.split()[1:2] == ["LOAD"]]
    t0, t1 = int(lines[loads[0]].split()[0]), int(lines[loads[1]].split()[0])
    mips = int(lines[loads[0]].split()[3])
    lines[loads[1]] = f"{t1} LOAD {int(lines[loads[0]].split()[2]) + int(0.97 * mips * (t1 - t0))} {mips}"
    seen = {}
    def fake_run(script, log, **kwargs):
        seen.update(kwargs)
        (tmp / "work/stage.log").write_text("".join(x + "\n" for x in lines))
        (tmp / "work/console.log").write_text("boot\n")
        log.write_text("STAGE_PLANT_END t=8800000 requests=1\n")
        return {"exit_code": 0, "cpu_abort": None, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 1.0,
                "cpu_seconds": 25.0, "cpu_budget_seconds": None,
                "busy_limit": grade.BUSY_LIMIT, "busy": {"stage": 0.03},
                "busy_last": {"stage": 0.03}, "busy_exceeded": None}
    monkeypatch.setattr(grade, "LEVEL", 2)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    results = grade.Results("slidestage", "SlideStage")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1)
    rows = {r["id"]: r for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert code == 1
    assert rows["idle"]["passed"] is False
    assert [i for i, r in rows.items() if r["passed"] is False] == ["idle"]
    assert "97 %" in rows["idle"]["detail"] and "the limit is 50 %" in rows["idle"]["detail"]


def test_ends_own_time_is_the_planned_length(dirs, monkeypatch):
    """An END before 2.4 s makes the planned end that END's time, not the normal 2.4 s."""
    _, _, tmp = dirs
    lines = [x for x in flown(1) if int(x.split()[0]) <= 1_200_000]
    lines.append("1200000 END")

    def fake_run(script, log, **kwargs):
        (tmp / "work/stage.log").write_text("".join(x + "\n" for x in lines))
        log.write_text("STAGE_PLANT_END t=1200000\n")
        return {"exit_code": 0, "cpu_abort": None, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 1.0,
                "cpu_seconds": 20.0, "cpu_budget_seconds": None}

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    monkeypatch.setattr(grade, "checks", type("C", (), {
        "TABLE": grade.checks.TABLE, "ids": staticmethod(grade.checks.ids),
        "table": staticmethod(grade.checks.table),
        "record": staticmethod(lambda results, lines, plan: ("pass", ""))}))
    results = grade.Results("slidestage", "SlideStage")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    assert grade.emulate(results, 1) == 0
    doc = json.loads((tmp / "out/results.json").read_text())
    assert doc["run"]["virtual_seconds"] == 1.2 and doc["run"]["planned_s"] == 1.2


def test_stage_has_the_given_tree_without_the_participants_files(tmp_path):
    subprocess.run(["bash", str(ROOT / "trusted/tools/stage.sh"), str(tmp_path / "s")], check=True,
                   env={**os.environ, "PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1"})
    given = tmp_path / "s/trusted/given"
    want = {p.relative_to(ROOT / "firmware").as_posix() for p in (ROOT / "firmware").rglob("*") if p.is_file()}
    want = {n for n in want if n not in grade.SUBMITTED and not n.startswith("tests/")}
    assert {p.relative_to(given).as_posix() for p in given.rglob("*") if p.is_file()} == want
    assert not (given / "tests").exists()


def test_a_failure_of_the_grader_is_void(dirs, monkeypatch):
    def refuse(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "participant_steps", refuse)
    assert grade.main() == 3
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    assert doc["checks"] and all(r["passed"] is None for r in doc["checks"])


def test_the_build_gets_a_writable_cache_and_no_argument(dirs, monkeypatch):
    """ss04-a: without a cache of its own the participant's cmake wrote under /opt and failed."""
    _, _, tmp = dirs
    calls = []

    class Box:
        uid, network_isolated, work = 1, True, tmp / "box"

        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def put(self, *_):
            pass

        def run(self, argv, env=None, **_):
            calls.append((argv, env))
            return type("Run", (), {"ok": False, "output": b"error: stop here\n", "seconds": 0.0,
                                    "text": "error: stop here\n",
                                    "why": lambda self: "exit code 1"})()

    monkeypatch.setattr(grade, "Sandbox", Box)
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(grade.Results("s", "t"), app, problem, [], False) == "build"
    cache = f"{tmp / 'box'}/home/zcache"
    assert calls[0] == (["mkdir", "-p", cache], None)
    argv, env = calls[1]
    assert argv[:2] == ["west", "build"] and not [a for a in argv if a.startswith("-D")] and "--" not in argv
    assert env == {"XDG_CACHE_HOME": cache}
