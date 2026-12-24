"""lab_results.py end to end with labkit: passed, failed and void runs and their exit codes.

labkit is /opt/labkit in the image; on a host set LABKIT_DIR to the directory that holds the
labkit package. Without either the tests are skipped.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LABKIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
sys.path.insert(0, str(HERE.parent / "tools" / "tests"))
from test_halo_check import frames, whole_log  # noqa: E402

pytestmark = pytest.mark.skipif(not (LABKIT / "labkit").is_dir(), reason="no labkit; set LABKIT_DIR")


def run(tmp_path: Path, text: str | None, *args: str) -> tuple[int, dict, str]:
    dump, out = tmp_path / "dump", tmp_path / "out"
    dump.mkdir()
    out.mkdir()
    if text is not None:
        (dump / "bc-evidence.log").write_text(text)
    proc = subprocess.run(
        [sys.executable, str(HERE / "lab_results.py"), "--dump", str(dump), "--output", str(out),
         "--level", "1", *args],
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


@pytest.mark.parametrize("text, args, words", [
    (None, (), "no evidence log"),
    ("", (), "no evidence log"),
    (frames(whole_log()[:-2]), (), "no end line"),
    (frames(whole_log()), ("--renode-exit", "1"), "exit code 1"),
    (None, ("--infra-error", "the build of the trusted bus controller failed"), "bus controller"),
])
def test_a_fault_of_the_bench_is_void(tmp_path: Path, text: str | None, args: tuple[str, ...],
                                      words: str) -> None:
    code, results, output = run(tmp_path, text, *args)
    assert code == 3
    judged = {cid: ok for cid, ok in verdicts(results).items() if cid != "build"}
    assert len(judged) == 10 and set(judged.values()) == {None}
    assert words in output and "run again" in output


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
    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--dump", str(tmp_path), "--output",
                                      str(tmp_path / "out")])
    assert lab_results.main() == 3
    assert "the validator failed: KeyError" in capsys.readouterr().out


def test_a_simulation_stopped_by_the_wall_clock_fails_with_the_reason(tmp_path: Path) -> None:
    code, results, output = run(tmp_path, frames(whole_log()[:200]), "--renode-exit", "124")
    assert code == 1
    assert verdicts(results)["hk-deadline"] is False
    assert "wall-clock" in output


def test_a_build_failure_is_the_participants(tmp_path: Path) -> None:
    code, results, _ = run(tmp_path, None, "--build-failed", "main.c:3: error: expected ';'")
    assert code == 1
    assert verdicts(results) == {"build": False}
