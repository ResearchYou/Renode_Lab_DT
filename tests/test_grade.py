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
        "src/main.c": "given main\n", "src/cl_bench.c": "given bench\n",
        "include/cl.h": "given cl\n", "include/cl_pure.h": "given pure\n", "prj.conf": "CONFIG_MPU=y\n"})
    fw = tree(tmp_path / "fw", {
        "src/main.c": "given main\n", "src/cl_bench.c": "given bench\n",
        "include/cl.h": "given cl\n", "include/cl_pure.h": "given pure\n", "prj.conf": "CONFIG_MPU=y\n",
        "src/cl_pure.c": "pure\n", "src/cl_flash.c": "flash\n",
        "src/cl_flash.h": "flashh\n", "src/cl_ftl.c": "ftl\n", "tests/run.sh": "sample\n"})
    (tmp_path / "work").mkdir()
    (tmp_path / "out").mkdir()
    for name, value in (("GIVEN", given), ("FIRMWARE", fw), ("WORK", tmp_path / "work"), ("OUT", tmp_path / "out")):
        monkeypatch.setattr(grade, name, value)
    return fw, given, tmp_path


def test_the_tree_is_given_plus_four_files(dirs):
    fw, given, tmp = dirs
    tree(fw, {"src/cl.h": "#define mine\n", "Kconfig": "broken",
              "prj.conf": "CONFIG_MPU=n\n", "src/cl_bench.c": "changed\n"})
    app, problem = grade.assemble(tmp / "work")
    assert problem == ""
    got = {p.relative_to(app).as_posix(): p.read_text() for p in app.rglob("*") if p.is_file()}
    want = {p.relative_to(given).as_posix(): p.read_text() for p in given.rglob("*") if p.is_file()}
    assert got == {**want, "src/cl_pure.c": "pure\n", "src/cl_flash.c": "flash\n",
                   "src/cl_flash.h": "flashh\n", "src/cl_ftl.c": "ftl\n"}
    assert grade.not_used() == ["Kconfig", "prj.conf", "src/cl.h", "src/cl_bench.c"]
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
    (fw / "src/cl_ftl.c").unlink()
    monkeypatch.setattr(grade, "Sandbox", None)
    results = grade.Results("cargolog", "CargoLog")
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(results, app, problem, [], False) == "build"
    assert results.stop_after("build", grade.checks.table(1), tmp / "out") == 1
    rows = {r["id"]: r for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert rows["build"]["passed"] is False and "src/cl_ftl.c is missing" in rows["build"]["detail"]
    assert rows["build"]["hint"]


def test_level_limits_and_evidence(monkeypatch):
    assert grade.LEVEL in (1, 2)
    assert grade.CPU_BUDGET_S == {1: 70.0, 2: 230.0}
    assert grade.WALL_LIMIT_S == {1: 210.0, 2: 690.0}
    assert grade.NORMAL_S == {1: 1.8, 2: 6.0}
    assert grade.Results("cargolog", "CargoLog").to_dict()["evidence_files"] == ["cargo.log"]
    monkeypatch.setenv("CL_CPU_BUDGET_S", "12.5")
    monkeypatch.setenv("CL_WALL_LIMIT_S", "30")
    assert grade.cpu_budget(1) == 12.5 and grade.wall_limit(2) == 30.0
    monkeypatch.delenv("CL_CPU_BUDGET_S")
    monkeypatch.delenv("CL_WALL_LIMIT_S")
    assert grade.cpu_budget(1) == 70.0 and grade.wall_limit(1) == 210.0
    assert grade.wall_limit(2) == 3 * grade.cpu_budget(2)


@pytest.mark.parametrize("level, normal", ((1, "1.800000"), (2, "6.000000")))
def test_the_script_is_gen_rescs_with_this_harness_and_an_end_marker(tmp_path, level, normal):
    (tmp_path / "plan.txt").write_text(f"CLPLAN 1\nlevel {level}\nseed 1\nEND\n")
    text = grade.write_script(tmp_path / "fw.elf", tmp_path / "plan.txt", tmp_path, level).read_text()
    rows = text.splitlines()
    assert rows[0] == f"include @{grade.HARNESS / 'renode/CargoBench.cs'}"
    assert rows[-1] == "quit" and rows[-2].startswith('echo "LABKIT-END ') and rows[-2].endswith(f't={normal}"')
    own = grade.gen_resc.script(elf=tmp_path / "fw.elf", plan=tmp_path / "plan.txt", out=tmp_path,
                                level=level).splitlines()
    assert rows[1:-3] == own[1:-1]


def test_end_time_reads_only_complete_end_lines(tmp_path):
    p = tmp_path / "cargo.log"
    p.write_text("0 STAMP\n1800000 END\n")
    assert grade.end_time(p) == 1.8
    p.write_text("1800000 END")
    assert grade.end_time(p) is None
    p.write_text("0 MODEL cargolog 1 level=1 seed=1\n100000 STAMP\n200000 END\n")
    assert grade.end_time(p) == 0.2


def flight(dirs, monkeypatch, cut_us=None, renode_log="CARGO_BENCH_END t=1800000 requests=1\n", **ran):
    """emulate() of level 1, seed 1, with the flown log in Renode's place, cut after cut_us."""
    _, _, tmp = dirs
    with gzip.open(DATA / "plain.log.gz", "rt", encoding="ascii") as handle:
        lines = handle.read().splitlines()
    image = gzip.decompress((DATA / "plain.image.gz").read_bytes())
    if cut_us is not None:
        lines = [x for x in lines if int(x.split()[0]) <= cut_us]
    seen = {}

    def fake_run(script, log, **kwargs):
        seen.update(kwargs)
        (tmp / "work/cargo.log").write_text("".join(x + "\n" for x in lines))
        (tmp / "work/image.bin").write_bytes(image)
        (tmp / "work/trace.log").write_text("not evidence\n")
        log.write_text(renode_log)
        return {"exit_code": 0, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 1.0,
                "cpu_seconds": 34.0, "cpu_budget_seconds": None, **ran}

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    (tmp / "work/plan.txt").unlink(missing_ok=True)
    results = grade.Results("cargolog", "CargoLog")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1)
    rows = {r["id"]: r["passed"] for r in json.loads((tmp / "out/results.json").read_text())["checks"]}
    assert seen["hold_stdin"] is True and seen["timeout_s"] == 210.0 and seen["cpu_budget_s"] == 70.0
    assert seen["args"] == ("--disable-xwt", "--console", "--plain")
    return code, rows


def test_a_flown_log_passes_with_24_points(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch)
    assert code == 0 and all(rows.values()) and set(rows) == set(grade.checks.ids(1))
    doc = json.loads((dirs[2] / "out/results.json").read_text())
    assert sum(r["weight"] for r in doc["checks"]) == 24
    assert doc["evidence_files"] == ["cargo.log"]
    assert doc["run"]["seed"] == 1 and doc["run"]["virtual_seconds"] == 1.8
    assert doc["run"]["renode_cpu_seconds"] == 34.0 and doc["run"]["renode_wall_seconds"] == 1.0
    out = dirs[2] / "out"
    for name in ("cargo.log", "plan.txt", "run.resc", "renode.log", "image.bin"):
        assert (out / name).is_file()
    assert not (out / "trace.log").exists()
    assert not list(out.glob("fill_*.bin"))


STOPPED = {"cpu_exceeded": True, "end_reached": False, "exit_code": 152, "cpu_budget_seconds": 5.0}


def test_the_budget_before_half_of_1_8_s_is_the_firmwares(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch, cut_us=800_000, renode_log="", **STOPPED)
    assert code == 1 and rows["run-completes"] is False
    assert [i for i, ok in rows.items() if ok is False] == ["run-completes"]
    assert rows["answers"] is None


@pytest.mark.parametrize("cut, ran", ((1_200_000, STOPPED),
                                      (800_000, {"timed_out": True, "end_reached": False, "exit_code": 124})))
def test_the_budget_after_half_and_the_wall_limit_are_void(dirs, monkeypatch, cut, ran):
    code, rows = flight(dirs, monkeypatch, cut_us=cut, renode_log="", **ran)
    assert code == 3 and False not in rows.values()


def test_a_bench_error_is_void_on_a_whole_log(dirs, monkeypatch):
    code, rows = flight(dirs, monkeypatch,
                        renode_log="CARGO BENCH ERROR: run hook x\nCARGO_BENCH_END t=1800000\n")
    assert code == 3 and False not in rows.values() and rows["run-completes"] is None


def test_ends_own_time_is_the_planned_length(dirs, monkeypatch):
    """An END before 1.8 s makes the planned end that END's time, not the normal 1.8 s."""
    _, _, tmp = dirs
    with gzip.open(DATA / "plain.log.gz", "rt", encoding="ascii") as handle:
        lines = [x for x in handle.read().splitlines() if int(x.split()[0]) <= 1_200_000]
    lines.append("1200000 END")

    def fake_run(script, log, **kwargs):
        (tmp / "work/cargo.log").write_text("".join(x + "\n" for x in lines))
        log.write_text("CARGO_BENCH_END t=1200000\n")
        return {"exit_code": 0, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 1.0,
                "cpu_seconds": 20.0, "cpu_budget_seconds": None}

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    monkeypatch.setattr(grade, "checks", type("C", (), {
        "TABLE": grade.checks.TABLE, "ids": staticmethod(grade.checks.ids),
        "table": staticmethod(grade.checks.table),
        "record": staticmethod(lambda results, work: ("pass", ""))}))
    results = grade.Results("cargolog", "CargoLog")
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