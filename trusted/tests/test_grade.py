"""From Renode's ending to the exit code (grade.judge_shift), on logs of the host twin."""
import contextlib
import json

import grade
import lab_results
import pytest
from labkit.sandbox import FetchError  # noqa: F401 - the kit in use has the sandbox

NODES = ("n0", "n1", "n3", "n4")


@pytest.fixture
def work(shift, tmp_path):
    """What run_shift leaves: the twin does not write the nodes' first line, the trusted ELF does."""
    for name in NODES:
        path = shift / f"{name}.log"
        path.write_text(f"{name.upper()} BOOT t=0 role=0 seed=1 level=3 can_rc=0\n" + path.read_text())
    return tmp_path


def ended(**changes):
    return {"exit_code": 0, "wall_seconds": 90.0, "cpu_seconds": 90.0, "cpu_budget_seconds": 240.0, "timed_out": False,
            "cpu_exceeded": False, "end_reached": True, "planned_seconds": 30.0, **changes}


def judge(work, run):
    results = lab_results.new_results(3)
    for cid in ("build", "native-tests", "trusted-inputs"):
        lab_results.record(results, 3, cid, True, "")
    code = grade.judge_shift(results, run, work, work / "out", 3, "seed line")
    doc = json.loads((work / "out/results.json").read_text())
    return code, {c["id"]: c["passed"] for c in doc["checks"]}


def cut(work, node, share):
    path = work / "logs" / f"{node}.log"
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(lines[:int(len(lines) * share)]))


def test_a_whole_run_passes(work):
    (work / "out").mkdir()
    code, checks = judge(work, ended())
    assert code == 0 and all(checks.values()) and set(checks) == set(lab_results.ids(3))
    assert (work / "out/uds_transcript.txt").read_text()


@pytest.mark.parametrize("node", NODES)
def test_a_node_that_went_silent_fails_the_run(work, node):
    """It booted, and the gateway's frames reach it: with other firmware it ends."""
    cut(work, node, 0.9)
    code, checks = judge(work, ended())
    assert code == 1 and checks["run-completes"] is False and checks["cluster-period"] is None


@pytest.mark.parametrize("node", NODES)
def test_a_node_that_never_booted_voids_the_run(work, node):
    (work / "logs" / f"{node}.log").write_text("")
    assert judge(work, ended())[0] == 3


@pytest.mark.parametrize("run, code", [
    ({"end_reached": False}, 3), ({"exit_code": 134}, 3), ({"timed_out": True, "exit_code": 124}, 3),
    ({"cpu_exceeded": True, "end_reached": False, "exit_code": 152, "cpu_seconds": 301.0}, 1)])
def test_who_ended_the_run(work, run, code):
    if code == 1:  # stopped for its processor time early in the plan
        for node in NODES:
            cut(work, node, 0.4)
    got, checks = judge(work, ended(**run))
    assert got == code and checks["run-completes"] is (False if code == 1 else None)


def test_the_starters_end_the_run_like_the_reference(shifts):
    """run-completes does not depend on the task: every node stamps its log to the end."""
    for level, tree in ((1, "firmware"), (2, "firmware-l2"), (3, "firmware-l3"), (3, None)):
        for log in grade.trusted_logs(shifts(level, tree)):
            text = log.path.read_text()
            assert float(grade.re.findall(log.stamp, text)[-1]) > 28.95e6, (tree, log.name)


def test_a_grader_that_cannot_judge_is_void(monkeypatch, tmp_path):
    monkeypatch.setattr(grade, "read_key_constant", lambda: (_ for _ in ()).throw(OSError("no header")))
    assert grade.grade(tmp_path, tmp_path / "out", 3, tmp_path) == 3


def test_no_firmware_is_a_failed_build(monkeypatch, tmp_path):
    """The old entrypoint graded the starter instead."""
    monkeypatch.setattr(grade, "read_key_constant", lambda: None)
    monkeypatch.setattr(grade.Manifest, "take", classmethod(lambda cls, *a, **k: cls([], [])))
    (tmp_path / "firmware").mkdir()
    assert grade.grade(tmp_path / "firmware", tmp_path / "out", 3, tmp_path) == 1
    doc = json.loads((tmp_path / "out/results.json").read_text())
    assert [c["id"] for c in doc["checks"] if c["passed"] is False] == ["build"]


@pytest.mark.parametrize("full", ["", "1"])
def test_the_results_name_a_matrix_run(monkeypatch, tmp_path, full):
    """run.matrix_only is empty in a graded run and names VG_FULL in a run of a mutant pack."""
    monkeypatch.setenv("VG_FULL", full)
    monkeypatch.setattr(grade, "read_key_constant", lambda: None)
    monkeypatch.setattr(grade.Manifest, "take", classmethod(lambda cls, *a, **k: cls([], [])))
    monkeypatch.setattr(grade, "Sandbox", lambda **k: contextlib.nullcontext())
    monkeypatch.setattr(grade, "build_and_suite", lambda *a: (True, True))
    monkeypatch.setattr(grade, "run_shift", lambda *a: ended())
    monkeypatch.setattr(grade, "judge_shift", lambda results, run, work, out, level, line: results.write(out))
    (tmp_path / "firmware").mkdir()
    (tmp_path / "firmware/CMakeLists.txt").write_text("")
    grade.grade(tmp_path / "firmware", tmp_path / "out", 3, tmp_path)
    said = json.loads((tmp_path / "out/results.json").read_text())["run"]["matrix_only"]
    assert said.startswith("VG_FULL=1") if full else said == ""


def test_the_budget_is_below_the_wall_limit():
    assert grade.CPU_BUDGET_S < grade.WALL_LIMIT_S


def test_the_budget_holds_the_reference_and_stops_a_spinning_firmware_before_half_of_its_plan():
    """vg11: the reference took at most 124.7 s; never_sleeps came 0.50 of its plan after 300 s, under 0.45 at 240 s."""
    assert grade.CPU_BUDGET_S == 240.0
    assert grade.CPU_BUDGET_S / 124.7 > 1.9 and 0.50 * grade.CPU_BUDGET_S / 300 < 0.45


@pytest.mark.parametrize("machine, code", [("n2", 1), ("n0", 3)])
def test_a_jump_to_nowhere_is_the_firmwares_on_the_gateway_only(work, machine, code):
    """The gateway n2 runs the participant's firmware; a trusted node's jump is the platform's."""
    run = ended(exit_code=154, end_reached=False,
                cpu_abort={"machine": machine, "pc": "0x60000000",
                           "line": f"[ERROR] {machine}/cpu: CPU abort [PC=060000000]"})
    got, checks = judge(work, run)
    text = (work / "out/results.json").read_text()
    assert got == code and "0x60000000" in text
    assert checks["run-completes"] is (False if code == 1 else None)


def test_the_script_takes_away_the_memory_the_board_does_not_have(tmp_path):
    import gen_resc
    script = gen_resc.build_script(1, 30.0, tmp_path / "node.elf", tmp_path / "gw.elf", tmp_path,
                                   tmp_path / "board.repl", tmp_path / "model.cs", 1)
    lines = script.splitlines()
    loads = [i for i, line in enumerate(lines) if line.startswith("machine LoadPlatformDescription ")]
    assert len(loads) == 5
    for i in loads:
        assert lines[i + 1:i + 4] == ["sysbus Unregister sysbus.fsmcBank1",
                                      "sysbus Unregister sysbus.rom1",
                                      "sysbus Unregister sysbus.rom2"]
