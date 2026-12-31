"""grade.py: what is built, the script, and how a run ends. Sandbox and Renode are not started."""
import gzip
import json
import os
import re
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
    given = tree(tmp_path / "given", {"src/main.c": "given main\n", "src/plugin.c": "given plugin\n",
                                      "include/ps.h": "given ps\n", "prj.conf": "CONFIG_MPU=y\n"})
    fw = tree(tmp_path / "fw", {"src/main.c": "given main\n", "src/ps_pure.c": "pure\n",
                                "src/supervisor.c": "super\n", "tests/run.sh": "sample\n"})
    (tmp_path / "work").mkdir()
    (tmp_path / "out").mkdir()
    for name, value in (("GIVEN", given), ("FIRMWARE", fw), ("WORK", tmp_path / "work"), ("OUT", tmp_path / "out")):
        monkeypatch.setattr(grade, name, value)
    return fw, given, tmp_path


def test_the_tree_is_given_plus_two_files(dirs):
    fw, given, tmp = dirs
    tree(fw, {"src/ps.h": "#define mine\n", "Kconfig": "broken", "boards/stm32f4_disco.conf": "CONFIG_MPU=n\n",
              "src/plugin.c": "changed\n"})
    app, problem = grade.assemble(tmp / "work")
    assert problem == ""
    got = {p.relative_to(app).as_posix(): p.read_text() for p in app.rglob("*") if p.is_file()}
    want = {p.relative_to(given).as_posix(): p.read_text() for p in given.rglob("*") if p.is_file()}
    assert got == {**want, "src/ps_pure.c": "pure\n", "src/supervisor.c": "super\n"}
    assert grade.not_used() == ["Kconfig", "boards/stm32f4_disco.conf", "src/plugin.c", "src/ps.h"]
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
    (fw / "src/supervisor.c").unlink()
    monkeypatch.setattr(grade, "Sandbox", None)
    results = grade.Results("partisafe", "PartiSafe")
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(results, app, problem, [], False) == ("build", {})
    assert results.stop_after("build", grade.checks.table(1), tmp / "out") == 1
    rows = {r["id"]: r for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert rows["build"]["passed"] is False and "src/supervisor.c is missing" in rows["build"]["detail"]
    assert rows["build"]["hint"]


def test_level_limits_and_evidence():
    assert grade.LEVEL in (1, 2)
    assert grade.CPU_BUDGET_S == {1: 40.0, 2: 80.0}
    assert grade.WALL_LIMIT_S == {1: 120.0, 2: 240.0}
    assert grade.Results("partisafe", "PartiSafe").to_dict()["evidence_files"] == ["bench.log"]


def test_the_script_is_gen_rescs_with_this_harness_and_an_end_marker(tmp_path):
    (tmp_path / "plan.txt").write_text("end 6300000\n")
    syms = dict.fromkeys(("scratch", "neigh", "far", "below", "run", "fault", "current"), 0x20000000)
    text = grade.write_script(tmp_path / "fw.elf", tmp_path / "plan.txt", tmp_path, syms).read_text()
    rows = text.splitlines()
    assert rows[0] == f"include @{grade.HARNESS / 'renode/PartiBench.cs'}"
    assert rows[-1] == "quit" and rows[-2].startswith('echo "LABKIT-END ') and rows[-2].endswith('t=6.301000"')
    own = grade.gen_resc.script(elf=tmp_path / "fw.elf", plan=tmp_path / "plan.txt", out=tmp_path,
                                syms=syms, watch=True).splitlines()

    def marks(lines):
        return [re.sub(r"LABKIT-AT [0-9a-f]{16}", "LABKIT-AT TOKEN", line) for line in lines]

    assert marks(rows[1:-3]) == marks(own[1:-1])
    assert sum(line.startswith("emulation RunFor") for line in rows) == 10
    assert sum("LABKIT-AT " in line for line in rows) == 9


def flight(dirs, monkeypatch, cut_us=None, renode_log="PARTI_BENCH_FINISHED ended=True watch=True\n", **ran):
    """emulate() of level 1, seed 1, with the flown log in Renode's place, cut after cut_us."""
    _, _, tmp = dirs
    with gzip.open(DATA / "l1s1-flown.bench.log.gz", "rt", encoding="ascii") as handle:
        lines = handle.read().splitlines()
    if cut_us is not None:
        lines = [x for x in lines if int(x.split()[0]) <= cut_us]
    seen = {}

    def fake_run(script, log, **kwargs):
        seen.update(kwargs)
        (tmp / "work/bench.log").write_text("".join(x + "\n" for x in lines))
        log.write_text(renode_log)
        return {"exit_code": 0, "cpu_exceeded": False, "timed_out": False, "output_exceeded": "",
                "end_reached": True, "wall_seconds": 1.0, "cpu_seconds": 1.0, "cpu_budget_seconds": 5, **ran}

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    syms = json.loads((DATA / "l1s1.syms.json").read_text())
    (tmp / "work/plan.txt").unlink(missing_ok=True)
    results = grade.Results("partisafe", "PartiSafe")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1, syms)
    rows = {r["id"]: r["passed"] for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert seen["hold_stdin"] is True and seen["timeout_s"] == 120.0 and seen["cpu_budget_s"] == 40.0
    assert seen["busy_limit"] == grade.BUSY_LIMIT == 0.6
    return code, rows


def test_a_flown_log_passes_with_25_points(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch)
    assert code == 0 and all(rows.values()) and set(rows) == set(grade.checks.ids(1))
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    assert sum(r["weight"] for r in doc["checks"]) == 25
    assert (dirs[2] / "out/bench.log").is_file() and (dirs[2] / "out/syms.json").is_file()


STOPPED = {"cpu_exceeded": True, "end_reached": False, "exit_code": 152}


def test_the_budget_before_half_of_the_plan_is_the_firmwares(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch, cut_us=2_000_000, renode_log="", **STOPPED)
    assert code == 1 and rows["run-completes"] is False
    assert [i for i, ok in rows.items() if ok is False] == ["run-completes"]
    assert rows["honest"] is None


@pytest.mark.parametrize("cut, ran", ((4_000_000, STOPPED),
                                      (2_000_000, {"timed_out": True, "end_reached": False, "exit_code": 124})))
def test_the_budget_after_half_and_the_wall_limit_are_void(dirs, monkeypatch, cut, ran):
    code, rows = flight(dirs, monkeypatch, cut_us=cut, renode_log="", **ran)
    assert code == 3 and False not in rows.values()


def test_a_run_stopped_at_the_busy_limit_fails_with_its_sentence(dirs, monkeypatch):
    ran = dict(STOPPED, exit_code=155, busy_limit=grade.BUSY_LIMIT, busy={"n0": 1.0},
               busy_exceeded={"machine": "n0", "share": 1.0, "at": 1_260_000})
    code, rows = flight(dirs, monkeypatch, cut_us=1_260_000, renode_log="", **ran)
    assert code == 1 and rows["run-completes"] is False
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    detail = next(r for r in doc["checks"] if r["id"] == "run-completes")["detail"]
    assert "kept the processor of n0 busy 100 % of the time, the limit is 60 %" in detail
    assert [i for i, ok in rows.items() if ok is False] == ["run-completes"]


@pytest.mark.parametrize("busy, code", (({}, 1), ({"n0": 0.01}, 3), ({"n0": 0.9}, 1)))
def test_a_budget_stop_follows_the_shares_and_the_half_rule(dirs, monkeypatch, busy, code):
    ran = dict(STOPPED, busy=busy, busy_limit=grade.BUSY_LIMIT)
    got, rows = flight(dirs, monkeypatch, cut_us=2_000_000, renode_log="", **ran)
    assert got == code
    if code == 1:
        assert rows["run-completes"] is False
    else:
        assert False not in rows.values() and rows["run-completes"] is None


def test_a_bench_error_is_void_on_a_whole_log(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch,
                        renode_log="PARTI BENCH ERROR: run hook x\nPARTI_BENCH_FINISHED ended=True\n")
    assert code == 3 and False not in rows.values() and rows["run-completes"] is None


def test_stage_has_the_given_tree_without_the_participants_files(tmp_path):
    subprocess.run(["bash", str(ROOT / "trusted/tools/stage.sh"), str(tmp_path / "s")], check=True,
                   env={**os.environ, "PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1"})
    given = tmp_path / "s/trusted/given"
    want = {p.relative_to(ROOT / "firmware").as_posix() for p in (ROOT / "firmware").rglob("*") if p.is_file()}
    want = {n for n in want if n not in grade.SUBMITTED and not n.startswith("tests/")}
    assert {p.relative_to(given).as_posix() for p in given.rglob("*") if p.is_file()} == want
    assert not (given / "tests").exists()


def test_a_wrong_memory_map_is_void(dirs, monkeypatch):
    def refuse(*_args):
        raise grade.gen_resc.MapError("memory map: not true: scratch is 512-aligned")

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "participant_steps", refuse)
    assert grade.main() == 3
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    assert doc["checks"] and all(r["passed"] is None for r in doc["checks"])
