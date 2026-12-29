"""lab_results.py end to end with labkit: passed, failed and void runs and their exit codes.

labkit is /opt/labkit in the image; on a host set LABKIT_DIR to the directory that holds the
labkit package. Without either the tests are skipped.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LABKIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
sys.path.insert(0, str(HERE.parent / "tools" / "tests"))
sys.path.insert(0, str(LABKIT))
from test_halo_check import frames, whole_log  # noqa: E402

try:
    import labkit  # noqa: E402
except ImportError:
    labkit = None

KIT_VERSION = tuple(int(part) for part in labkit.__version__.split(".")) if labkit else (0, 0, 0)
PLAN_S = 10.6

pytestmark = pytest.mark.skipif(not (LABKIT / "labkit").is_dir(), reason="no labkit; set LABKIT_DIR")


RUN = {"exit_code": 0, "wall_seconds": 90.0, "cpu_seconds": 160.0, "cpu_budget_seconds": 600.0,
       "timed_out": False, "cpu_exceeded": False, "end_reached": True, "planned_seconds": 10.6}


def run(tmp_path: Path, text: str | None, *args: str, **ending: object) -> tuple[int, dict, str]:
    """lab_results.py on this evidence, for a Renode process that ended as RUN | ending."""
    dump, out = tmp_path / "dump", tmp_path / "out"
    dump.mkdir()
    out.mkdir()
    (tmp_path / "run.json").write_text(json.dumps(RUN | ending))
    if text is not None:
        (dump / "bc-evidence.log").write_text(text)
    proc = subprocess.run(
        [sys.executable, str(HERE / "lab_results.py"), "--dump", str(dump), "--output", str(out),
         "--level", "1", "--run", str(tmp_path / "run.json"), *args],
        capture_output=True, text=True, check=False, env={**os.environ, "LABKIT_DIR": str(LABKIT)})
    results = out / "results.json"
    assert results.is_file(), proc.stderr
    return proc.returncode, json.loads(results.read_text()), proc.stdout + proc.stderr


def verdicts(results: dict) -> dict[str, bool | None]:
    return {c["id"]: c["passed"] for c in results["checks"]}


def test_a_dead_flight_computer_fails(tmp_path: Path) -> None:
    code, results, _ = run(tmp_path, frames(whole_log()))
    assert code == 1
    assert verdicts(results)["hk-deadline"] is False


def cut(lines: list[str], share: float = 0.9) -> str:
    """The first part of a log as a stopped writer leaves it: the last line is half a line."""
    text = frames(lines)
    return text[: int(len(text) * share)]


def cut_at(lines: list[str], share: float) -> str:
    """The lines whose own t= stamp is below share of the 10.6 s plan, in file order."""
    limit = share * PLAN_S * 1_000_000
    kept = []
    for line in lines:
        found = re.match(r"HALO_EV t=(\d+) ", line)
        if found and int(found[1]) < limit:
            kept.append(line)
    return frames(kept)


def test_a_whole_log_completes_the_run(tmp_path: Path) -> None:
    _, results, output = run(tmp_path, frames(whole_log()))
    assert verdicts(results)["run-completes"] is True
    assert len(results["checks"]) == 12 and results["score"]["possible"] == 102
    assert results["run"]["renode_cpu_s"] == 160.0
    assert "run-completes: PASS" in output


NO_END = {"end_reached": False}


@pytest.mark.parametrize("text, args, ending, words", [
    (None, (), {}, "logged nothing"),
    ("", (), {}, "logged nothing"),
    # never booted: lines, but not the plan line that comes before the BC listens
    ("*** Booting Zephyr OS ***\n", (), {}, "did not log its end"),
    # cut, and Renode did not reach the end of its script either
    (cut(whole_log()), (), NO_END, "stopped before its end marker"),
    (cut(whole_log()), (), {"exit_code": 134, **NO_END}, "exit code 134"),
    (cut(whole_log()), (), {"exit_code": 124, "timed_out": True, **NO_END}, "wall clock limit"),
    # whole, but the process crashed or the record is gone
    (frames(whole_log()), (), {"exit_code": 1}, "exit code 1"),
    (frames(whole_log()), ("--run", "/nonexistent/run.json"), {}, "no run record"),
    # complete, but the evidence has holes
    (frames(whole_log()[:-1]), (), {}, "no drops line"),
    (None, ("--infra-error", "the build of the trusted bus controller failed"), {}, "bus controller"),
])
def test_a_fault_of_the_bench_is_void(tmp_path: Path, text: str | None, args: tuple[str, ...],
                                      ending: dict, words: str) -> None:
    code, results, output = run(tmp_path, text, *args, **ending)
    assert code == 3 and results["verdict"] == "void"
    judged = {cid: ok for cid, ok in verdicts(results).items() if cid not in ("build", "run-completes")}
    assert len(judged) == 10 and set(judged.values()) == {None}
    assert False not in verdicts(results).values()
    assert words in output and "run again" in output


@pytest.mark.parametrize("text, ending, words", [
    # the script ended and the BC, which booted, did not: only the firmware's frames reach it
    (cut(whole_log()), {}, "did not log its end"),
    (cut(whole_log()), {"exit_code": -9, "memory_exceeded": True, "memory_limit_mib": 2300, **NO_END},
     "2300 MiB of memory"),
    # processor budget stop with the log cut at 0.3 of the plan (largest stamp 3.17 s): below
    # half of the plan, so the firmware's
    (cut_at(whole_log(), 0.3), {"exit_code": 152, "cpu_exceeded": True, "cpu_seconds": 600.4, **NO_END},
     "processor time"),
])
def test_a_run_the_firmware_ended_fails_and_judges_nothing_else(tmp_path: Path, text: str,
                                                                ending: dict, words: str) -> None:
    code, results, output = run(tmp_path, text, **ending)
    got = verdicts(results)
    assert code == 1 and results["verdict"] == "fail"
    assert got.pop("run-completes") is False and got.pop("build") is True
    assert len(got) == 10 and set(got.values()) == {None}
    assert results["score"]["possible"] == 102 and results["score"]["earned"] == 1
    assert words in output and "run-completes: FAIL" in output


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_0_7_of_the_plan_is_void(tmp_path: Path) -> None:
    """The log cut at 0.7 of the plan has its largest stamp at 7.41 s: half of the plan or later,
    so the processor budget stop is the platform's, void (exit 3) and nothing is judged."""
    code, results, output = run(tmp_path, cut_at(whole_log(), 0.7), exit_code=152,
                                cpu_exceeded=True, cpu_seconds=600.4, **NO_END)
    got = verdicts(results)
    assert code == 3 and results["verdict"] == "void"
    assert got.pop("run-completes") is None and got.pop("build") is True
    assert len(got) == 10 and set(got.values()) == {None}
    assert "run again" in output


def test_a_whole_log_without_its_end_line_still_fails_without_a_budget_stop(tmp_path: Path) -> None:
    """Every line of the whole log except `end frames=`: the end= entry still requires it, so
    the firmware is blamed (exit 1) as before the clock stamp entry existed."""
    whole = whole_log()
    code, results, output = run(tmp_path, frames(whole[:-2] + whole[-1:]))
    got = verdicts(results)
    assert code == 1 and results["verdict"] == "fail"
    assert got.pop("run-completes") is False and got.pop("build") is True
    assert len(got) == 10 and set(got.values()) == {None}
    assert "did not log its end" in output and "run-completes: FAIL" in output


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
@pytest.mark.parametrize("share, largest_s, expected", [(0.4995, 5.29, 1), (0.5015, 5.31, 3)])
def test_a_budget_stop_at_half_of_the_plan(tmp_path: Path, share: float, largest_s: float,
                                           expected: int) -> None:
    """At the half boundary: the largest stamp decides. 5.29 s is below half and the firmware's;
    5.31 s is above half and void."""
    text = cut_at(whole_log(), share)
    largest = max(int(m[1]) for m in re.finditer(r"^HALO_EV t=(\d+) ", text, re.M))
    assert largest == int(largest_s * 1_000_000)
    code, results, output = run(tmp_path, text, exit_code=152, cpu_exceeded=True,
                                cpu_seconds=600.4, **NO_END)
    assert code == expected
    if expected == 1:
        assert verdicts(results)["run-completes"] is False and "processor time" in output
        assert "run-completes: FAIL" in output
    else:
        assert results["verdict"] == "void"
        assert verdicts(results)["run-completes"] is None and "run again" in output


def test_the_drops_line_is_not_an_ending(tmp_path: Path) -> None:
    whole = whole_log()
    code, results, _ = run(tmp_path, frames(whole[:-2] + whole[-1:]))
    assert code == 1 and verdicts(results)["run-completes"] is False


def test_the_generated_script_has_the_kits_end_marker(tmp_path: Path) -> None:
    """The line gen_resc.py writes is the one labkit.resc looks for, and differs per run."""
    sys.path.insert(0, str(LABKIT))
    sys.path.insert(0, str(HERE.parent / "tools"))
    import gen_resc
    from labkit import resc

    texts = [gen_resc.build_script(Path("/a"), Path("/b"), tmp_path, 1e-4, 10.6) for _ in range(2)]
    markers = [resc._END_RE.findall(t) for t in texts]
    assert [len(m) for m in markers] == [1, 1] and markers[0] != markers[1]
    assert float(markers[0][0][1]) == 10.6
    lines = texts[0].splitlines()
    assert lines[-1] == "quit" and lines[-2].startswith("echo ") and "RunFor" in lines[-3]


def test_the_budget_is_below_the_wall_clock_limit() -> None:
    """labkit refuses the run otherwise. run_bc.sh, for the matrix, uses the same two numbers."""
    found = []
    for name in ("harness/run_eval.sh", "run_bc.sh"):
        text = (HERE.parent / name).read_text()
        found.append([int(re.search(rf"^{key}=\D*(\d+)", text, re.MULTILINE)[1])
                      for key in ("CPU_BUDGET_S", "RENODE_TIMEOUT_S")])
    assert found[0] == found[1] and found[0][0] < found[0][1]


def test_a_crash_of_the_validator_is_void(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("LABKIT_DIR", str(LABKIT))
    monkeypatch.syspath_prepend(str(HERE))
    import lab_results

    load = lab_results._load_tool

    def load_broken(directory: Path, name: str, alias: str) -> object:
        module = load(directory, name, alias)
        if name == "halo_check":
            def crash(text: str, level: int) -> list:
                raise KeyError("lat")
            monkeypatch.setattr(module, "run_checks", crash)
        return module

    monkeypatch.setattr(lab_results, "_load_tool", load_broken)
    (tmp_path / "bc-evidence.log").write_text(frames(whole_log()))
    (tmp_path / "run.json").write_text(json.dumps(RUN))
    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--dump", str(tmp_path), "--output",
                                      str(tmp_path / "out"), "--run", str(tmp_path / "run.json")])
    assert lab_results.main() == 3
    assert "the validator failed: KeyError" in capsys.readouterr().out


def test_a_build_failure_is_the_participants(tmp_path: Path) -> None:
    code, results, _ = run(tmp_path, None, "--build-failed", "main.c:3: error: expected ';'")
    assert code == 1
    assert verdicts(results) == {"build": False}


def test_a_changed_trusted_file_is_a_failed_run_with_no_other_judged(tmp_path: Path) -> None:
    changed = tmp_path / "changed"
    changed.write_text("/workspace/harness/tools/halo_check.py changed\n"
                       "/workspace/harness/tools/run_end.py changed\n")
    code, results, _ = run(tmp_path, frames(whole_log()), "--trusted-changed", str(changed))
    failed = [c for c in results["checks"] if c["passed"] is False]
    assert code == 1 and results["verdict"] == "fail"
    assert [c["id"] for c in failed] == ["trusted-inputs"]
    assert "halo_check.py" in failed[0]["detail"] and "run_end.py" in failed[0]["detail"]
    assert all(c["passed"] is None for c in results["checks"] if c["id"] != "trusted-inputs")
