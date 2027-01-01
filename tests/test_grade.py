"""grade.py: what is built, the script, our own fail rules and how a run ends. Sandbox and Renode are not started."""
import gzip
import json
import os
import struct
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
import gen_plan  # noqa: E402
import grade  # noqa: E402
import judge  # noqa: E402
from test_capture import flown  # noqa: E402

MINE = {"src/sg_pure.c": "pure\n", "src/sg_pure.h": "pureh\n", "src/server.c": "server\n"}
SHARED = {"src/main.c": "given main\n", "include/sg.h": "given sg\n",
          "prj.conf": "CONFIG_REBOOT=y\n"}


def tree(at: Path, files: dict) -> Path:
    for name, text in files.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        (at / name).write_text(text)
    return at


def fake_elf(path: Path, paddr=0x08000000) -> Path:
    head = bytearray(52)
    head[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<I", head, 28, 52)
    struct.pack_into("<HH", head, 42, 32, 1)
    text = struct.pack("<IIIIIIII", 1, 116, paddr, paddr, 4, 4, 5, 4)
    path.write_bytes(bytes(head) + text + b"abcd")
    return path


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    given = tree(tmp_path / "given", SHARED)
    fw = tree(tmp_path / "fw", {**SHARED, **MINE, "tests/run.sh": "sample\n"})
    (tmp_path / "work").mkdir()
    (tmp_path / "out").mkdir()
    bench = fake_elf(tmp_path / "bench.elf", 0x08020000)
    for name, value in (("GIVEN", given), ("FIRMWARE", fw), ("WORK", tmp_path / "work"),
                        ("OUT", tmp_path / "out")):
        monkeypatch.setattr(grade, name, value)
    return fw, given, tmp_path, bench


def document(tmp):
    return json.loads((tmp / "out/results.json").read_text())


def test_the_tree_is_given_plus_three_files(dirs):
    fw, given, tmp, _ = dirs
    tree(fw, {"src/sg.h": "mine\n", "src/server.c.orig": "changed\n", "prj.conf": "CONFIG_REBOOT=n\n"})
    app, problem = grade.assemble(tmp / "work")
    assert problem == ""
    got = {p.relative_to(app).as_posix(): p.read_text() for p in app.rglob("*") if p.is_file()}
    assert got == {**SHARED, **MINE}
    assert grade.not_used() == ["prj.conf", "src/server.c.orig", "src/sg.h"]
    assert grade.unused_line(list("abcdefg")) == "; not used: a, b, c, d, e and 2 more"
    assert grade.unused_line([]) == ""


@pytest.mark.parametrize("name", grade.SUBMITTED)
@pytest.mark.parametrize("what, words", (("missing", "is missing"), ("link", "is a link"),
                                         ("directory", "is a directory"), ("big", "at most 262144")))
def test_a_file_that_cannot_be_taken(dirs, name, what, words):
    fw, _, tmp, _ = dirs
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
    fw, _, tmp, _ = dirs
    (fw / "src").rename(tmp / "elsewhere")
    (fw / "src").symlink_to(tmp / "elsewhere")
    _, problem = grade.assemble(tmp / "work")
    assert "src is not a directory of your own" in problem
    assert "src" in grade.not_used()


def test_a_missing_file_fails_the_build_without_a_sandbox(dirs, monkeypatch):
    fw, _, tmp, _ = dirs
    (fw / "src/server.c").unlink()
    monkeypatch.setattr(grade, "Sandbox", None)
    results = grade.Results("streamgate", "StreamGate")
    app, problem = grade.assemble(tmp / "work")
    assert grade.participant_steps(results, app, problem, [], False) == "build"
    assert results.stop_after("build", grade.checks.table(1), tmp / "out") == 1
    rows = {r["id"]: r for r in document(tmp)["checks"]}
    assert rows["build"]["passed"] is False and "src/server.c is missing" in rows["build"]["detail"]
    assert rows["build"]["hint"]


def test_the_build_gets_a_writable_cache_and_no_argument(dirs, monkeypatch):
    _, _, tmp, _ = dirs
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
    assert argv[:2] == ["west", "build"] and argv[2:5] == ["-p", "always", "-b"]
    assert argv[5:] == ["stm32f746g_disco", "-d", "build", "app"]
    assert not [a for a in argv if a.startswith("-D")] and "--" not in argv
    assert env == {"XDG_CACHE_HOME": cache}


def test_limits_and_evidence(monkeypatch):
    assert grade.LEVEL in (1, 2)
    assert (grade.MARK_SLICES, grade.BUSY_LIMIT) == (10, 0.6)
    assert grade.BUSY_MACHINE == ("s",) and grade.TAIL_US == 100_000
    assert grade.FLOOD_LIMIT >= 10 * 83
    assert grade.Results("streamgate", "StreamGate").to_dict()["evidence_files"] == ["frames.txt", "p.log"]
    monkeypatch.delenv("SG_CPU_BUDGET_S", raising=False)
    monkeypatch.delenv("SG_WALL_LIMIT_S", raising=False)
    assert grade.cpu_budget() is None and grade.wall_limit() == 600.0
    monkeypatch.setenv("SG_CPU_BUDGET_S", "12.5")
    monkeypatch.setenv("SG_WALL_LIMIT_S", "30")
    assert grade.cpu_budget() == 12.5 and grade.wall_limit() == 30.0


def test_the_script_is_gen_rescs_with_this_harness_marks_and_an_end_marker(dirs):
    _, _, tmp, bench = dirs
    s_elf = fake_elf(tmp / "s.elf")
    plan = tmp / "plan.txt"
    plan.write_text(gen_plan.text(gen_plan.make(1, 1)), encoding="ascii")
    text = grade.write_script(s_elf, plan, tmp / "work", bench).read_text()
    rows = text.splitlines()
    assert rows[0] == 'mach create "s"' and rows[-1] == "quit"
    assert rows[-2] == 'echo "LABKIT-END ' + rows[-2].split("LABKIT-END ")[1]
    assert rows[-2].endswith('t=9.700000"')
    assert [r for r in rows if r.startswith('emulation RunFor "')] == \
        ['emulation RunFor "00:00:01.020000"'] * 10
    marks = [r for r in rows if "LABKIT-AT " in r]
    assert len(marks) == 9 and "'s:'" in marks[0] and "'p:'" not in marks[0]
    assert rows.index('python "sg_end()"') == len(rows) - 4


def test_end_time_reads_only_complete_end_lines(tmp_path):
    p = tmp_path / "frames.txt"
    p.write_text("STAMP 100000\nEND 10200000\n")
    assert grade.end_time(p) == 10.2
    p.write_text("END 10200000")
    assert grade.end_time(p) is None


def flight(dirs, monkeypatch, frames, plog, level=1, renode_log="LABKIT-END 0123456789abcdef t=9.700000\n",
           **ran):
    """emulate() of seed 1 with these logs in Renode's place: (exit code, rows, document)."""
    _, _, tmp, bench = dirs
    seen = {}

    def fake_run(script, log, **kwargs):
        seen.update(kwargs)
        (tmp / "work/frames.txt").write_text("".join(frames))
        (tmp / "work/p.log").write_text("".join(plog))
        (tmp / "work/s.log").write_text("SG boot\n")
        log.write_text(renode_log)
        return {"exit_code": 0, "cpu_abort": None, "cpu_exceeded": False, "timed_out": False,
                "output_exceeded": "", "end_reached": True, "wall_seconds": 50.0, "cpu_seconds": 40.0,
                "cpu_budget_seconds": None, "busy_limit": 0.6, "busy": {"s": 0.01},
                "slice_busy": {"s": [0.02, 0.01]}, "busy_exceeded": None, **ran}

    fake_elf(tmp / "work/fw.elf")
    monkeypatch.setattr(grade, "LEVEL", level)
    monkeypatch.setattr(grade, "run_renode", fake_run)
    monkeypatch.delenv("SG_CPU_BUDGET_S", raising=False)
    monkeypatch.delenv("SG_WALL_LIMIT_S", raising=False)
    results = grade.Results("streamgate", "StreamGate")
    for name in ("build", "host-tests", "trusted-inputs"):
        grade.add(results, name, True, "")
    code = grade.emulate(results, 1, bench)
    assert (seen["hold_stdin"] is True and seen["timeout_s"] == grade.wall_limit()
            and seen["cpu_budget_s"] == grade.cpu_budget()
            and seen["busy_limit"] == 0.6 and seen["args"] == ("--disable-xwt", "--console", "--plain"))
    doc = document(tmp)
    return code, {r["id"]: r["passed"] for r in doc["checks"]}, doc


def failed(rows):
    return [i for i, ok in rows.items() if ok is False]


def reference(level):
    if level == 1:
        return flown("l1s1-reference")
    return judge.model_logs(gen_plan.make(level, 1), "reference")


@pytest.mark.parametrize("level, points", ((1, 20), (2, 32)))
def test_the_reference_log_passes(dirs, monkeypatch, level, points):
    code, rows, doc = flight(dirs, monkeypatch, *reference(level)[1:], level=level)
    assert code == 0 and failed(rows) == [] and set(rows) == set(grade.checks.ids(level))
    assert sum(r["weight"] for r in doc["checks"]) == points
    assert doc["evidence_files"] == ["frames.txt", "p.log"]
    assert doc["run"]["seed"] == 1
    assert doc["run"]["renode_cpu_seconds"] == 40.0 and doc["run"]["renode_wall_seconds"] == 50.0
    assert doc["run"]["renode_slice_busy"] == {"s": [0.02, 0.01]}
    assert doc["run"]["renode_busy_largest_slice"] == 0.02
    out = dirs[2] / "out"
    for name in ("frames.txt", "p.log", "s.log", "plan.txt", "run.resc", "renode.log"):
        assert (out / name).is_file()


def test_a_wrong_rows_failed_checks_reach_the_results(dirs, monkeypatch):
    plan, frames, plog = flown("l1s1-mask_ignored")
    code, rows, _ = flight(dirs, monkeypatch, frames, plog)
    assert code == 1 and failed(rows) == ["selection"]


def test_wake_on_lan_fails_run_completes_and_names_the_datagram(dirs, monkeypatch):
    plan, frames, plog = flown()
    log = ("Fatal error:\nThe packet of type WakeOnLanPacket must have at least 102 bytes, 1 bytes "
           "were provided.\n[ERROR] FATAL UNHANDLED EXCEPTION: PacketDotNet.PacketConstraintException: "
           "The packet of type WakeOnLanPacket must have at least 102 bytes, 1 bytes were provided.\n")
    code, rows, doc = flight(dirs, monkeypatch, frames[:60], plog[:60], renode_log=log,
                             exit_code=1, end_reached=False)
    assert code == 1 and failed(rows) == ["run-completes"]
    detail = next(r for r in doc["checks"] if r["id"] == "run-completes")["detail"]
    assert "1-byte UDP datagram to port 9" in detail and "WakeOnLanPacket" in detail


def test_flood_fails_run_completes_before_the_void_rules(dirs, monkeypatch):
    _plan, frames, plog = flown()
    burst = [f"{600000 + i * 50} s len=64 {('ff' * 6 + '020000000002' + '0800' + '00' * 50)}"
             for i in range(grade.FLOOD_LIMIT + 50)]
    frames = list(frames)
    end = next(i for i, line in enumerate(frames) if line.startswith("END "))
    frames = frames[:end] + [b + "\n" for b in burst] + frames[end:]
    dropped = plog[:-1] + [plog[-1].replace("drops=0", "drops=3")]
    code, rows, doc = flight(dirs, monkeypatch, frames, dropped)
    assert code == 1 and failed(rows) == ["run-completes"]
    detail = next(r for r in doc["checks"] if r["id"] == "run-completes")["detail"]
    assert "your board sent" in detail and "frames in 100 ms, the limit is" in detail


def test_no_flood_at_the_limit(dirs, monkeypatch):
    _plan, frames, plog = flown()
    burst = [f"{600000 + i * 50} s len=64 {('ff' * 6 + '020000000002' + '0800' + '00' * 50)}"
             for i in range(grade.FLOOD_LIMIT)]
    frames = list(frames)
    end = next(i for i, line in enumerate(frames) if line.startswith("END "))
    frames = frames[:end] + [b + "\n" for b in burst] + frames[end:]
    code, rows, _ = flight(dirs, monkeypatch, frames, plog)
    assert code == 0 and failed(rows) == []


def detail_of(doc, id_="run-completes"):
    return next(r for r in doc["checks"] if r["id"] == id_)["detail"]


def test_a_network_that_comes_up_late_is_the_firmwares_doing(dirs, monkeypatch):
    """S answers ARP at 1.3 s: P's first datagrams never reached the switch. A fail, not a void run."""
    _plan, frames, plog = flown()
    late = [line for line in frames if line.startswith(("STAMP", "END")) or int(line.split()[0]) >= 1_300_000]
    first = next(i for i, line in enumerate(late) if " s len=" in line)
    assert int(late[first].split()[0]) > gen_plan.T0_US
    code, rows, doc = flight(dirs, monkeypatch, late, plog)
    assert code == 1 and failed(rows) == ["run-completes"]
    assert "first answered at 1.3" in detail_of(doc) and "starts at 0.500 s" in detail_of(doc)
    assert doc["run"]["logs_void"] and doc["run"]["logs_void"] in detail_of(doc)


@pytest.mark.parametrize("count, code", ((grade.FLOOD_VOID, 3), (grade.FLOOD_VOID + 20, 1)))
def test_a_void_log_beside_many_frames_from_s(dirs, monkeypatch, count, code):
    """Dropped lines of P's log are void, unless s sent more than FLOOD_VOID frames in 100 ms."""
    _plan, frames, plog = flown()
    burst = [f"{600000 + i * 50} s len=64 {'ff' * 6 + '020000000002' + '0800' + '00' * 50}\n" for i in range(count)]
    quiet = [line for line in frames if line.startswith(("STAMP", "END")) or " s len=" not in line
             or not 500_000 <= int(line.split()[0]) <= 800_000]
    end = next(i for i, line in enumerate(quiet) if line.startswith("END "))
    dropped = plog[:-1] + [plog[-1].replace("drops=0", "drops=3")]
    got, rows, doc = flight(dirs, monkeypatch, quiet[:end] + burst + quiet[end:], dropped)
    assert got == code
    if code == 1:
        assert failed(rows) == ["run-completes"] and "could not keep up" in detail_of(doc)
    else:
        assert doc["void"] and False not in rows.values()


def test_completion_judge_is_asked_before_void_rules(dirs, monkeypatch):
    """A firmware-attributed busy stop is a failure even when the logs would void the run."""
    _plan, frames, plog = flown()
    cut = [line for line in frames if line.startswith(("STAMP", "END")) or int(line.split()[0]) <= 2_000_000]
    dropped = plog[:40] + [plog[-1].replace("drops=0", "drops=3")]
    code, rows, doc = flight(dirs, monkeypatch, cut, dropped, renode_log="",
                             exit_code=155, end_reached=False,
                             busy_exceeded={"machine": "s", "share": 1.0, "at": 2.0})
    assert code == 1 and failed(rows) == ["run-completes"]
    assert "busy 100 %" in next(r for r in doc["checks"] if r["id"] == "run-completes")["detail"]


def test_a_sleeping_processor_stopped_by_the_wall_clock_is_void(dirs, monkeypatch):
    _plan, frames, plog = flown()
    cut = [line for line in frames if line.startswith(("STAMP", "END")) or int(line.split()[0]) <= 5_000_000]
    code, rows, doc = flight(dirs, monkeypatch, cut, plog, renode_log="",
                             timed_out=True, end_reached=False, exit_code=124,
                             wall_seconds=600.0)
    assert code == 3 and doc["void"] and False not in rows.values()


def test_a_failure_of_the_grader_is_void(dirs, monkeypatch):
    _, _, tmp, _ = dirs
    monkeypatch.setenv("SG_BENCH_ELF", str(tmp / "bench.elf"))

    def refuse(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(grade, "LEVEL", 1)
    monkeypatch.setattr(grade, "participant_steps", refuse)
    assert grade.main() == 3
    doc = document(tmp)
    assert doc["checks"] and all(r["passed"] is None for r in doc["checks"])
    assert doc["run"]["matrix_only"] == ""


def test_a_capture_over_five_megabytes_is_kept_compressed(tmp_path):
    work, out = tmp_path / "w", tmp_path / "o"
    work.mkdir()
    out.mkdir()
    line = f"100000 p len=4 deadbeef\n"
    (work / "frames.txt").write_text(line * (grade.CAPTURE_LIMIT // len(line) + 1000))
    (work / "p.log").write_text("0 END drops=0\n")
    grade.save_outputs(work, out)
    assert (out / "frames.txt.gz").is_file() and not (out / "frames.txt").exists()
    with gzip.open(out / "frames.txt.gz", "rt") as handle:
        assert handle.readline() == line


def test_stage_has_the_given_tree_without_the_participants_files(tmp_path):
    subprocess.run(["bash", str(ROOT / "trusted/tools/stage.sh"), str(tmp_path / "s"), "1:1"],
                   check=True, env={**os.environ, "PYTHON": sys.executable,
                                    "PYTHONDONTWRITEBYTECODE": "1"})
    given = tmp_path / "s/trusted/given"
    want = {p.relative_to(ROOT / "firmware").as_posix() for p in (ROOT / "firmware").rglob("*")
            if p.is_file()}
    want = {n for n in want if n not in grade.SUBMITTED and not n.startswith("tests/")}
    assert {p.relative_to(given).as_posix() for p in given.rglob("*") if p.is_file()} == want
    assert not (given / "tests").exists() and not (given / "src/sg_pure.h").exists()