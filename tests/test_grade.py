"""grade.py: what is built, the order of the steps, the two flights and how a run ends. Sandbox and
Renode are not started: a flight is the flown logs of tests/data put where Renode would leave them."""
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path[:0] = [str(KIT), str(ROOT / "trusted" / "tools"), str(ROOT / "trusted" / "model"),
                str(ROOT / "trusted" / "native")]
import grade  # noqa: E402

MINE = {"src/hc_pure.c": "pure\n", "src/hc_pure.h": "pureh\n", "src/heliocharge.c": "charger\n"}
SHARED = {"src/main.c": "given main\n", "include/hc.h": "given hc\n", "prj.conf": "CONFIG_PRINTK=y\n"}
MARKER = "LABKIT-END 0123456789abcdef t=30.100000\n"


def tree(at: Path, files: dict) -> Path:
    for name, text in files.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        (at / name).write_text(text)
    return at


def flown(name: str) -> str:
    with gzip.open(ROOT / "tests" / "data" / f"{name}.log.gz", "rt", encoding="ascii") as f:
        return re.sub(r"(?m)^\d+ (?=STAMP )", "", f.read())


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    given = tree(tmp_path / "given", SHARED)
    fw = tree(tmp_path / "fw", {**SHARED, **MINE, "tests/run.sh": "sample\n"})
    (tmp_path / "work").mkdir()
    (tmp_path / "out").mkdir()
    (tmp_path / "work" / "fw.elf").write_bytes(b"\x7fELF")
    for name, value in (("GIVEN", given), ("FIRMWARE", fw), ("WORK", tmp_path / "work"),
                        ("OUT", tmp_path / "out"), ("LEVEL", 1)):
        monkeypatch.setattr(grade, name, value)
    return fw, given, tmp_path


def document(tmp):
    return json.loads((tmp / "out/results.json").read_text())


def rows(tmp):
    return {r["id"]: r for r in document(tmp)["checks"]}


def ran(**more):
    return {"exit_code": 0, "end_reached": True, "wall_seconds": 20.0, "cpu_seconds": 19.0,
            "cpu_budget_seconds": 200.0, **more}


def stub_flights(monkeypatch, logs: dict, runs: dict | None = None, console: str = "",
                 marker: str = MARKER):
    """grade.fly, without Renode: writes the given logs; returns the list of panels flown."""
    flew = []

    def fly(panel, plan_path):
        folder = plan_path.parent
        flew.append(panel)
        (folder / "solar.log").write_text(logs[panel])
        (folder / "renode.log").write_text(marker if (runs or {}).get(panel, {}).get("end_reached", True) else "")
        (folder / "console.log").write_text(console)
        (folder / "run.resc").write_text("quit\n")
        return ran(**(runs or {}).get(panel, {}))

    monkeypatch.setattr(grade, "fly", fly)
    return flew


def pair(kind: str) -> dict:
    return {panel: flown(f"l1s1_{kind}{panel}") for panel in "AB"}


def emulate(tmp) -> int:
    return grade.emulate(grade.Results("heliocharge", "HelioCharge"), 1)


def test_the_tree_is_given_plus_three_files(dirs):
    fw, _, tmp = dirs
    tree(fw, {"include/hc.h": "mine\n", "src/extra.c": "mine\n", "prj.conf": "broken\n",
              "src/main.c": "changed\n"})
    app, problem = grade.assemble(tmp / "work")
    assert problem == ""
    got = {p.relative_to(app).as_posix(): p.read_text() for p in app.rglob("*") if p.is_file()}
    assert got == {**SHARED, **MINE}
    assert grade.not_used() == ["include/hc.h", "prj.conf", "src/extra.c", "src/main.c"]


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
    assert "src is not a directory of your own" in grade.assemble(tmp / "work")[1]


def test_a_missing_file_fails_the_build_without_a_sandbox(dirs, monkeypatch):
    fw, _, tmp = dirs
    (fw / "src/heliocharge.c").unlink()
    monkeypatch.setattr(grade, "Sandbox", None)
    results = grade.Results("heliocharge", "HelioCharge")
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(results, app, problem, [], False) == "build"
    assert results.stop_after("build", grade.checks.table(1), tmp / "out") == 1
    assert "src/heliocharge.c is missing" in rows(tmp)["build"]["detail"]


def test_the_build_takes_no_argument_and_names_every_error(dirs, monkeypatch):
    _, _, tmp = dirs
    calls = []
    text = ("a/src/heliocharge.c:3:5: error: 'x' undeclared\n"
            "a/src/heliocharge.c:9:1: error: expected ';'\n")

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
            return type("Run", (), {"ok": False, "output": text.encode(), "seconds": 0.0,
                                    "text": text, "why": lambda self: "exit code 1"})()

    monkeypatch.setattr(grade, "Sandbox", Box)
    app, problem = grade.assemble(tmp / "work")
    results = grade.Results("heliocharge", "HelioCharge")
    assert grade.participant_steps(results, app, problem, [], False) == "build"
    argv, env = calls[1]
    assert argv == ["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app"]
    assert env == {"XDG_CACHE_HOME": f"{tmp / 'box'}/home/zcache"}
    results.stop_after("build", grade.checks.table(1), tmp / "out")
    assert "'x' undeclared" in rows(tmp)["build"]["detail"]
    assert "expected ';'" in rows(tmp)["build"]["detail"]


def test_the_seed_is_drawn_after_the_participants_code(dirs, monkeypatch):
    _, _, tmp = dirs
    order = []
    monkeypatch.setattr(grade, "participant_steps", lambda *a: order.append("participant") or "")
    monkeypatch.setattr(grade.secrets, "randbelow", lambda n: order.append("draw") or 4)
    monkeypatch.setattr(grade, "emulate", lambda results, seed: order.append(f"fly {seed}") or 0)
    monkeypatch.delenv("HC_SEED", raising=False)
    monkeypatch.setattr(grade, "WORK", tmp / "work2")

    class Trusted:
        @staticmethod
        def take(*a, **k):
            return Trusted()

        def check(self, results):
            return True

    monkeypatch.setattr(grade, "Manifest", Trusted)
    monkeypatch.setattr(grade, "assemble", lambda work: (work.mkdir(exist_ok=True) or work, ""))
    real_firmware = grade.Results.firmware
    monkeypatch.setattr(grade.Results, "firmware", lambda self, path: None)
    assert grade.main() == 0 and real_firmware
    assert order == ["participant", "draw", "fly 5"]


def test_the_flown_reference_passes_with_both_logs_as_evidence(dirs, monkeypatch):
    _, _, tmp = dirs
    flew = stub_flights(monkeypatch, pair("ref"))
    assert emulate(tmp) == 0 and flew == ["A", "B"]
    doc = document(tmp)
    found = rows(tmp)
    assert doc["verdict"] == "pass" and found["run-completes"]["passed"]
    assert doc["evidence_files"] == ["solar_A.log", "solar_B.log"]
    assert set(doc["run"]["flights"]) == {"A", "B"} and doc["run"]["seed"] == 1
    assert doc["run"]["flights"]["B"]["end_ms"] == 30000
    assert (tmp / "out/plan_A.txt").read_text() != (tmp / "out/plan_B.txt").read_text()


def test_a_wrong_chargers_failed_checks_reach_the_results(dirs, monkeypatch):
    _, _, tmp = dirs
    stub_flights(monkeypatch, pair("silent"))
    assert emulate(tmp) == 1
    assert {i for i, r in rows(tmp).items() if r["passed"] is False} == {"harvest", "charge-held"}


def test_a_firmware_stop_in_the_first_flight_ends_the_evaluation(dirs, monkeypatch):
    _, _, tmp = dirs
    cut = flown("l1s1_refA")[:3000]  # no END, a line cut in the middle
    stopped = ran(exit_code=152, end_reached=False, cpu_exceeded=True, cpu_seconds=200.0)
    flew = stub_flights(monkeypatch, {"A": cut, "B": flown("l1s1_refB")}, runs={"A": stopped})
    assert emulate(tmp) == 1 and flew == ["A"]
    detail = rows(tmp)["run-completes"]["detail"]
    assert rows(tmp)["run-completes"]["passed"] is False
    assert detail.startswith("run A (flight 1 of 2) ended early:")
    assert document(tmp)["verdict"] == "fail"


def test_a_firmware_stop_in_the_second_flight_names_it(dirs, monkeypatch):
    _, _, tmp = dirs
    stopped = ran(exit_code=153, end_reached=False, output_exceeded="renode.log", output_limit_mib=64)
    stub_flights(monkeypatch, {"A": flown("l1s1_refA"), "B": "MODEL 1 B\n"}, runs={"B": stopped})
    assert emulate(tmp) == 1
    assert rows(tmp)["run-completes"]["detail"].startswith("run B (flight 2 of 2) ended early:")
    assert document(tmp)["evidence_files"] == ["solar_A.log", "solar_B.log"]


def test_completion_judge_speaks_before_the_void_rules(dirs, monkeypatch):
    """A cut log is void for the judge; a run the budget stopped is judged by completion first."""
    _, _, tmp = dirs
    asked = []
    real = grade.completion.judge
    monkeypatch.setattr(grade.completion, "judge", lambda *a, **k: asked.append(1) or real(*a, **k))
    monkeypatch.setattr(grade.checks, "rows", lambda *a: pytest.fail("the logs were judged first"))
    stub_flights(monkeypatch, {"A": "MODEL 1 A\nSTAMP 100\nBIN 0 1 1", "B": ""},
                 runs={"A": ran(exit_code=152, end_reached=False, cpu_exceeded=True, cpu_seconds=200.0)})
    assert emulate(tmp) == 1 and asked == [1]
    assert not document(tmp)["void"]


def test_the_platform_ending_a_flight_is_void(dirs, monkeypatch):
    _, _, tmp = dirs
    stub_flights(monkeypatch, pair("ref"),
                 runs={"A": ran(exit_code=124, end_reached=False, timed_out=True)})
    assert emulate(tmp) == 3
    doc = document(tmp)
    assert doc["void"] and "run A (flight 1 of 2)" in doc["infrastructure_error"]["text"]
    assert not [r for r in doc["checks"] if r["passed"] is False]


def test_pin_changes_beyond_the_plants_limit_fail_the_run(dirs, monkeypatch):
    _, _, tmp = dirs
    flooded = flown("l1s1_refA").replace("END 30000", "OUTDROPPED 7\nEND 30000")
    flew = stub_flights(monkeypatch, {"A": flooded, "B": flown("l1s1_refB")})
    assert emulate(tmp) == 1 and flew == ["A"]
    assert "100007 times" in rows(tmp)["run-completes"]["detail"]


def test_a_zephyr_fault_is_named_and_does_not_decide(dirs, monkeypatch):
    _, _, tmp = dirs
    stub_flights(monkeypatch, pair("ref"), console="***** USAGE FAULT *****\nFaulting instruction address (r15/pc): 0x080008b2\n")
    assert emulate(tmp) == 0
    assert "Zephyr fault" in rows(tmp)["run-completes"]["detail"]


def test_a_failure_of_the_grader_is_void(dirs, monkeypatch):
    _, _, tmp = dirs
    monkeypatch.setattr(grade, "assemble", lambda work: (_ for _ in ()).throw(OSError("disk")))
    monkeypatch.setattr(grade, "WORK", tmp / "work3")
    assert grade.main() == 3
    assert "disk" in document(tmp)["infrastructure_error"]["text"]


def test_limits(monkeypatch):
    monkeypatch.delenv("HC_CPU_BUDGET_S", raising=False)
    monkeypatch.delenv("HC_WALL_LIMIT_S", raising=False)
    assert grade.cpu_budget() == grade.CPU_BUDGET_S < grade.wall_limit() == 600.0
    monkeypatch.setenv("HC_CPU_BUDGET_S", "7")
    monkeypatch.setenv("HC_WALL_LIMIT_S", "9")
    assert (grade.cpu_budget(), grade.wall_limit()) == (7.0, 9.0)


@pytest.mark.parametrize("wall, budget", (("5", None), ("600", grade.CPU_BUDGET_S)))
def test_a_wall_limit_below_the_budget_is_alone(dirs, monkeypatch, wall, budget):
    _, _, tmp = dirs
    seen = {}
    monkeypatch.setattr(grade, "run_renode", lambda *a, **k: seen.update(k) or ran())
    monkeypatch.delenv("HC_CPU_BUDGET_S", raising=False)
    monkeypatch.setenv("HC_WALL_LIMIT_S", wall)
    (tmp / "work" / "A").mkdir()
    grade.fly("A", tmp / "work" / "A" / "plan.txt")
    assert seen["cpu_budget_s"] == budget and seen["timeout_s"] == float(wall)


def test_a_log_over_five_megabytes_is_kept_compressed(tmp_path, monkeypatch):
    monkeypatch.setattr(grade, "OUT", tmp_path)
    source = tmp_path / "big"
    source.write_bytes(b"OUT 1 0 0\n" * 600_000)
    assert grade.keep(source, "solar_A.log") == "solar_A.log.gz"
    with gzip.open(tmp_path / "solar_A.log.gz", "rb") as f:
        assert f.read() == source.read_bytes()
    assert grade.keep(tmp_path / "none", "x.log") == ""


def test_the_script_is_paced_for_the_one_machine(tmp_path):
    (tmp_path / "e").write_bytes(b"")
    grade.gen_resc.main(["--elf", str(tmp_path / "e"), "--plan", str(tmp_path / "p"), "--out", str(tmp_path / "o")])
    text = (tmp_path / "o" / "run.resc").read_text()
    assert text.count("emulation RunFor") == grade.gen_resc.MARK_SLICES
    assert "busy.append" not in text and "helio:" in text
    assert "LABKIT-END" in text and text.rstrip().endswith("quit")


def test_the_staged_given_tree_lacks_the_participants_files(tmp_path):
    subprocess.run(["bash", str(ROOT / "trusted/tools/stage.sh"), str(tmp_path / "s"),
                    "--level", "1", "--seeds", "1-1"], check=True,
                   env={**os.environ, "PYTHON": sys.executable}, capture_output=True)
    given = tmp_path / "s" / "trusted" / "given"
    got = {p.relative_to(given).as_posix() for p in given.rglob("*") if p.is_file()}
    assert got == {"CMakeLists.txt", "prj.conf", "boards/stm32f4_disco.overlay", "include/hc.h",
                   "src/main.c", "src/hc_bench.c"}
    for name in ("tools/grade.py", "native/driver.c", "native/suite.py", "renode/SolarPlant.cs",
                 "smoke/charger/heliocharge.c"):
        assert (tmp_path / "s" / "trusted" / name).is_file(), name


def test_the_same_program_imports_from_an_images_harness_folder(tmp_path):
    """/workspace/harness/{tools,model,native,renode}: the plant and the model are found there."""
    for part in ("tools", "model", "native", "renode"):
        shutil.copytree(ROOT / "trusted" / part, tmp_path / "harness" / part)
    code = ("import grade, gen_plan, gen_resc; print(gen_resc.MODEL); "
            "print(gen_plan.solar.__file__); print(grade.HARNESS)")
    done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, cwd="/",
                          env={**os.environ, "LABKIT_DIR": str(KIT),
                               "PYTHONPATH": str(tmp_path / "harness" / "tools")})
    assert done.returncode == 0, done.stderr
    at = str(tmp_path / "harness")
    assert [line.startswith(at) for line in done.stdout.split()] == [True, True, True]
