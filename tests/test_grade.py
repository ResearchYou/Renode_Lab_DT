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
MINE = {"src/rl_pure.c": "pure\n", "src/rl_pure.h": "pureh\n", "src/raillock.c": "lock\n"}
SHARED = {"src/main.c": "given main\n", "src/rl_bench.c": "given bench\n",
          "include/rl.h": "given rl\n", "prj.conf": "CONFIG_REBOOT=y\n"}


def tree(at: Path, files: dict) -> Path:
    for name, text in files.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        (at / name).write_text(text)
    return at


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    given = tree(tmp_path / "given", SHARED)
    fw = tree(tmp_path / "fw", {**SHARED, **MINE, "tests/run.sh": "sample\n"})
    (tmp_path / "work").mkdir()
    (tmp_path / "out").mkdir()
    for name, value in (("GIVEN", given), ("FIRMWARE", fw), ("WORK", tmp_path / "work"),
                        ("OUT", tmp_path / "out")):
        monkeypatch.setattr(grade, name, value)
    return fw, given, tmp_path


def document(tmp):
    return json.loads((tmp / "out/results.json").read_text())


def test_the_tree_is_given_plus_three_files(dirs):
    fw, given, tmp = dirs
    tree(fw, {"src/rl.h": "mine\n", "src/rl_bench.c": "changed\n", "prj.conf": "CONFIG_REBOOT=n\n"})
    app, problem = grade.assemble(tmp / "work")
    assert problem == ""
    got = {p.relative_to(app).as_posix(): p.read_text() for p in app.rglob("*") if p.is_file()}
    assert got == {**SHARED, **MINE}
    assert grade.not_used() == ["prj.conf", "src/rl.h", "src/rl_bench.c"]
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
    (fw / "src/raillock.c").unlink()
    monkeypatch.setattr(grade, "Sandbox", None)
    results = grade.Results("raillock", "RailLock")
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(results, app, problem, [], False) == "build"
    assert results.stop_after("build", grade.checks.table(1), tmp / "out") == 1
    rows = {r["id"]: r for r in document(tmp)["checks"]}
    assert rows["build"]["passed"] is False and "src/raillock.c is missing" in rows["build"]["detail"]
    assert rows["build"]["hint"]


def test_the_build_gets_a_writable_cache_and_no_argument(dirs, monkeypatch):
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


def test_limits_and_evidence(monkeypatch):
    assert grade.LEVEL in (1, 2)
    assert (grade.MARK_SLICES, grade.BUSY_LIMIT) == (16, 0.6)
    # whole quanta: a slice that ends between two quanta gives another run
    assert round(grade.gen_resc.RUN_US / grade.MARK_SLICES) * grade.MARK_SLICES == grade.gen_resc.RUN_US
    assert grade.gen_resc.RUN_US // grade.MARK_SLICES % round(grade.QUANTUM_S * 1e6) == 0
    assert grade.Results("raillock", "RailLock").to_dict()["evidence_files"] == ["rail.log"]
    monkeypatch.delenv("RL_CPU_BUDGET_S", raising=False)
    monkeypatch.delenv("RL_WALL_LIMIT_S", raising=False)
    # three times the dearest accepted design (45.2 and 46.7 s), up to the next 10 s
    assert grade.CPU_BUDGET_S == {1: 140.0, 2: 150.0}
    for level in (1, 2):
        monkeypatch.setattr(grade, "LEVEL", level)
        budget = grade.CPU_BUDGET_S[level]
        assert grade.cpu_budget() == budget
        assert grade.wall_limit() == (3 * budget if budget else 900.0)
    monkeypatch.setenv("RL_CPU_BUDGET_S", "12.5")
    monkeypatch.setenv("RL_WALL_LIMIT_S", "30")
    assert grade.cpu_budget() == 12.5 and grade.wall_limit() == 30.0


@pytest.mark.parametrize("level, seed", ((1, 1), (2, 1)))
def test_the_usual_end_is_the_references_own(level, seed):
    """The host model ends within one stamp of the flown reference of the same draw."""
    flew = int(flown(f"l{level}s{seed}_reference")[-1].split()[0]) / 1e6
    assert abs(grade.usual_end(grade.yard.draw(level, seed)) - flew) < 0.2


def test_the_script_is_gen_rescs_with_this_harness_marks_and_an_end_marker(tmp_path):
    text = grade.write_script(tmp_path / "fw.elf", tmp_path / "plan.txt", tmp_path, 56.9).read_text()
    rows = text.splitlines()
    assert rows[0] == f"include @{grade.HARNESS / 'renode/InterlockingPlant.cs'}"
    assert rows[-1] == "quit" and rows[-2].startswith('echo "LABKIT-END ') and rows[-2].endswith('t=56.900000"')
    own = grade.gen_resc.script(elf=tmp_path / "fw.elf", plan=tmp_path / "plan.txt", out=tmp_path).splitlines()
    runs = [r for r in rows if r.startswith('emulation RunFor "')]
    assert runs == ['emulation RunFor "00:00:07.625000"'] * 16
    marks = [r for r in rows if "LABKIT-AT " in r]
    assert len(marks) == 15 and "'raillock:'" in marks[0]
    plain = [r for r in rows if "LABKIT-AT " not in r and not r.startswith("emulation RunFor")]
    assert plain[1:-3] == [r for r in own if not r.startswith("emulation RunFor")][1:-1]


def test_end_time_reads_only_complete_end_lines(tmp_path):
    p = tmp_path / "rail.log"
    p.write_text("0 STAMP\n2400000 END\n")
    assert grade.end_time(p) == 2.4
    p.write_text("2400000 END")
    assert grade.end_time(p) is None


def flown(name):
    with gzip.open(DATA / f"{name}.log.gz", "rt", encoding="ascii") as handle:
        return handle.read().splitlines()


def flight(dirs, monkeypatch, lines, level=1, renode_log="RAIL_PLANT_END t=1 requests=1\n", **ran):
    """emulate() of seed 1 with these log lines in Renode's place: (exit code, rows, document)."""
    _, _, tmp = dirs
    seen = {}

    def fake_run(script, log, **kwargs):
        seen.update(kwargs)
        (tmp / "work/rail.log").write_text("".join(x + "\n" for x in lines))
        (tmp / "work/console.log").write_text("boot\n")
        (tmp / "work/trace.log").write_text("not evidence\n")
        log.write_text(renode_log)
        return {"exit_code": 0, "cpu_abort": None, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 50.0, "cpu_seconds": 40.0,
                "cpu_budget_seconds": None, "busy_limit": 0.6, "busy": {"raillock": 0.01},
                "slice_busy": {"raillock": [0.02, 0.01]}, "busy_exceeded": None, **ran}

    monkeypatch.setattr(grade, "LEVEL", level)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    monkeypatch.delenv("RL_CPU_BUDGET_S", raising=False)
    monkeypatch.delenv("RL_WALL_LIMIT_S", raising=False)
    results = grade.Results("raillock", "RailLock")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1)
    assert (seen["hold_stdin"] is True and seen["timeout_s"] == grade.wall_limit()
            and seen["cpu_budget_s"] == grade.cpu_budget()
            and seen["busy_limit"] == 0.6 and seen["args"] == ("--disable-xwt", "--console", "--plain"))
    doc = document(tmp)
    return code, {r["id"]: r["passed"] for r in doc["checks"]}, doc


def failed(rows):
    return [i for i, ok in rows.items() if ok is False]


@pytest.mark.parametrize("level, points", ((1, 24), (2, 30)))
def test_the_reference_log_passes(dirs, monkeypatch, level, points):
    code, rows, doc = flight(dirs, monkeypatch, flown(f"l{level}s1_reference"), level)
    assert code == 0 and failed(rows) == [] and set(rows) == set(grade.checks.ids(level))
    assert sum(r["weight"] for r in doc["checks"]) == points
    assert doc["evidence_files"] == ["rail.log"]
    assert doc["run"]["seed"] == 1 and doc["run"]["virtual_seconds"] == {1: 56.9, 2: 71.3}[level]
    assert doc["run"]["renode_cpu_seconds"] == 40.0 and doc["run"]["renode_wall_seconds"] == 50.0
    assert doc["run"]["renode_busy_largest_slice"] == 0.02
    out = dirs[2] / "out"
    for name in ("rail.log", "plan.txt", "run.resc", "renode.log", "console.log"):
        assert (out / name).is_file()
    assert not (out / "trace.log").exists()


def test_a_wrong_rows_failed_checks_reach_the_results(dirs, monkeypatch):
    code, rows, _ = flight(dirs, monkeypatch, flown("l1s1_no_point_stop"))
    assert code == 1 and failed(rows) == ["points"]


def test_a_check_without_its_situation_earns_nothing(dirs, monkeypatch):
    """The host model's log of a cancel that is ignored: no flicker under a train, no point driven to its detection."""
    lines = grade.yard.fly(grade.yard.draw(2, 1), "cancel_ignored")
    code, rows, doc = flight(dirs, monkeypatch, lines, 2)
    assert code == 1 and rows["cancel"] is False and rows["debounce"] is None and rows["points"] is None
    texts = {r["id"]: r["detail"] for r in doc["checks"]}
    assert texts["debounce"] == "in this run no circuit flickered under a train"


def test_ends_own_time_is_the_planned_length(dirs, monkeypatch):
    """An END long before the reference's: completion takes the run as complete (the yard
    then misses its planned requests) and does not call the yard silent."""
    lines = [x for x in flown("l1s1_reference") if int(x.split()[0]) <= 30_000_000]
    assert not lines[-1].endswith(" END")
    lines.append("30000000 END")
    code, _, doc = flight(dirs, monkeypatch, lines)
    assert code == 3 and "planned request" in doc["infrastructure_error"]["text"]


def test_the_cap_fails_run_completes_with_the_yards_reason(dirs, monkeypatch):
    lines = [x for x in flown("l1s1_reference") if not x.endswith(" END")]
    last = int(lines[-1].split()[0])
    lines += [f"{t} STAMP" for t in range((last // 100_000 + 1) * 100_000, 120_100_001, 100_000)]
    lines.append("120100000 END")
    code, rows, doc = flight(dirs, monkeypatch, lines)
    assert code == 1 and rows["run-completes"] is False
    found = [r for r in doc["checks"] if r["id"] == "run-completes"]
    assert len(found) == 1 and "cap" in found[0]["detail"]
    assert doc["run"]["planned_s"] == 120.1


STOPPED = {"cpu_exceeded": True, "end_reached": False, "exit_code": 152, "cpu_budget_seconds": 5.0}


def cut(until_s):
    return [x for x in flown("l1s1_reference") if int(x.split()[0]) <= until_s * 1_000_000]


def test_a_busy_processor_at_the_budget_is_the_firmwares_by_completion(dirs, monkeypatch):
    """Even past half of the plan: only completion.judge knows it was awake."""
    code, rows, _ = flight(dirs, monkeypatch, cut(40), renode_log="",
                           **{**STOPPED, "busy": {"raillock": 0.97}, "busy_last": {"raillock": 0.97}})
    assert code == 1 and rows["run-completes"] is False
    assert failed(rows) == ["run-completes"] and rows["answers"] is None


def test_the_busy_limit_stop_is_the_firmwares(dirs, monkeypatch):
    code, rows, doc = flight(dirs, monkeypatch, cut(2), renode_log="", exit_code=155, end_reached=False,
                             busy_exceeded={"machine": "raillock", "share": 1.0, "at": 2.0})
    assert code == 1 and failed(rows) == ["run-completes"]
    assert "busy 100 %" in next(r for r in doc["checks"] if r["id"] == "run-completes")["detail"]


@pytest.mark.parametrize("ran", ({**STOPPED, "busy_last": {"raillock": 0.01}},
                                 {"timed_out": True, "end_reached": False, "exit_code": 124}))
def test_a_sleeping_processor_stopped_by_a_limit_is_void(dirs, monkeypatch, ran):
    code, rows, doc = flight(dirs, monkeypatch, cut(20), renode_log="", **ran)
    assert code == 3 and doc["void"] and False not in rows.values()


def test_a_model_error_is_void_on_a_whole_log(dirs, monkeypatch):
    code, rows, _ = flight(dirs, monkeypatch, flown("l1s1_reference"),
                           renode_log="RAIL PLANT ERROR x\nRAIL_PLANT_END t=1\n")
    assert code == 3 and False not in rows.values() and rows["run-completes"] is None


def test_a_cpu_abort_is_a_fail_that_names_the_address(dirs, monkeypatch):
    abort = {"machine": "", "pc": "0x60000000", "line": "cpu: CPU abort [PC=0x60000000]: ..."}
    code, rows, doc = flight(dirs, monkeypatch, cut(0), renode_log="", exit_code=154, end_reached=False,
                             cpu_abort=abort)
    assert code == 1 and failed(rows) == ["run-completes"]
    assert "0x60000000" in next(r for r in doc["checks"] if r["id"] == "run-completes")["detail"]


def test_a_failure_of_the_grader_is_void(dirs, monkeypatch):
    def refuse(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "participant_steps", refuse)
    assert grade.main() == 3
    doc = document(dirs[2])
    assert doc["checks"] and all(r["passed"] is None for r in doc["checks"])
    assert doc["run"]["matrix_only"] == ""


def test_stage_has_the_given_tree_without_the_participants_files(tmp_path):
    subprocess.run(["bash", str(ROOT / "trusted/tools/stage.sh"), str(tmp_path / "s")], check=True,
                   env={**os.environ, "PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1"})
    given = tmp_path / "s/trusted/given"
    want = {p.relative_to(ROOT / "firmware").as_posix() for p in (ROOT / "firmware").rglob("*") if p.is_file()}
    want = {n for n in want if n not in grade.SUBMITTED and not n.startswith("tests/")}
    assert {p.relative_to(given).as_posix() for p in given.rglob("*") if p.is_file()} == want
    assert not (given / "tests").exists()
