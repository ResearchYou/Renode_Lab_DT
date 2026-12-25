"""The order of a graded run (participant.py, entrypoint.sh) and what the image leaves out.

What needs root and the image (another user, killed processes, hidden files) is labkit's own
self-test and the red-team rows of docs/INSTRUCTOR.md; here the box is a plain directory."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for folder in ("trusted/native", "trusted/tools"):
    sys.path.insert(0, str(ROOT / folder))

import participant  # noqa: E402
import suite  # noqa: E402

REFERENCE = ROOT / "reference" / "firmware"
STARTER = ROOT / "firmware_l1"


class Box(suite.LocalBox):
    """LocalBox with the parts of labkit's Sandbox that participant.py uses, and a stand-in west."""

    west_ok = True
    during_build = staticmethod(lambda: None)

    def __enter__(self) -> "Box":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.kill()

    def run(self, argv: list[str]) -> object:
        if argv[0] != "west":
            return super().run(argv)
        self.during_build()
        elf = self.work / "build/zephyr/zephyr.elf"
        elf.parent.mkdir(parents=True)
        elf.write_bytes(b"\x7fELF")
        out = b"" if self.west_ok else b"src/twohand.c:3:1: error: expected ';'\n"
        return type("Outcome", (), {"ok": self.west_ok, "output": out, "seconds": 1.0,
                                    "why": lambda _s: "exit code 1"})()

    def fetch(self, name: str, dest: Path, magic: bytes = b"") -> None:
        shutil.copyfile(self.work / name, dest)


@pytest.fixture()
def run(tmp_path: Path, monkeypatch):
    trusted = tmp_path / "harness"
    trusted.mkdir()
    (trusted / "validate.py").write_text("trusted\n")

    def go(tree: Path, level: int = 1, **kwargs) -> tuple[int, dict, Path]:
        out, work = tmp_path / "out", tmp_path / "work"
        out.mkdir()
        work.mkdir()
        monkeypatch.setattr(participant, "own_code", lambda *_a: "")
        kwargs.setdefault("board_check", lambda *_a: "")  # test_board.py has the board
        rc = participant.grade(tree, out, work, level, sandbox=lambda _o: Box(tmp_path / "box"),
                               trusted=([trusted], []), **kwargs)
        path = out / "results.json"
        return rc, json.loads(path.read_text()) if path.is_file() else {}, work
    return go


def verdicts(doc: dict) -> dict[str, object]:
    return {c["id"]: c["passed"] for c in doc["checks"]}


def test_good_firmware_goes_on_to_the_emulation(run) -> None:
    rc, doc, work = run(REFERENCE)
    assert (rc, doc) == (0, {})
    assert sorted(p.name for p in work.iterdir() if p.is_file()) == ["build.log", "calls.record", "channel.elf",
                                                                  "native_suite.log"]


def test_a_board_that_answers_differently_stops_the_run(run) -> None:
    rc, doc, work = run(REFERENCE, board_check=lambda *_a: "on the board pg_scan answers differently")
    row = doc["checks"][0]
    assert rc == 1 and row["passed"] is False and "on the board pg_scan" in row["detail"]
    assert "expected" not in row and verdicts(doc)["production"] is None
    assert "failed=0 rc=1" in (work / "native_suite.log").read_text()


def test_a_red_build_stops_the_run(run, monkeypatch) -> None:
    monkeypatch.setattr(Box, "west_ok", False)
    rc, doc, _ = run(REFERENCE)
    assert rc == 1 and doc["build"]["ok"] is False and doc["build"]["errors"]
    assert set(verdicts(doc).values()) == {None} and len(doc["checks"]) == 17
    assert doc["score"]["possible"] == 100 and doc["score"]["earned"] == 0


def test_a_red_host_suite_stops_the_run(run) -> None:
    rc, doc, _ = run(STARTER)
    assert rc == 1 and verdicts(doc).pop("native-suite") is False
    assert [c["id"] for c in doc["checks"] if c.get("not_run")] == [
        *participant.validate.CHECK_ORDER[1:], "run-completes"]
    assert doc["checks"][0]["expected"] == "31 of 31 host tests pass"


def test_mutation_runs_go_on_after_a_red_host_suite(run) -> None:
    rc, doc, work = run(STARTER, keep_going=True)
    assert (rc, doc) == (0, {}) and "failed=0" not in (work / "native_suite.log").read_text()


def test_a_changed_trusted_file_fails_the_run(tmp_path: Path, run, monkeypatch) -> None:
    monkeypatch.setattr(Box, "during_build", staticmethod(
        lambda: (tmp_path / "harness/validate.py").write_text("print('pass')\n")))
    rc, doc, _ = run(REFERENCE)
    assert rc == 1 and verdicts(doc)["trusted-inputs"] is False
    assert verdicts(doc)["production"] is None


# --- the image ------------------------------------------------------------------------------------


def test_the_seed_is_drawn_after_participant_code_is_gone() -> None:
    text = (ROOT / "docker/scripts/entrypoint.sh").read_text()
    assert text.index("participant.py\" ") < text.index("/dev/urandom") < text.index("run_segments.sh\" ")
    assert "west" not in text[:text.index("participant.py\" ")].split("set -uo pipefail")[1]


def test_nothing_that_quotes_the_reference_is_in_the_image() -> None:
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert {"trusted/tests/", "trusted/tools/tests/"} <= set(ignored)
    docker = (ROOT / "docker/Dockerfile").read_text()
    assert "COPY reference" not in docker and "COPY redteam" not in docker and "COPY . " not in docker
    assert "chmod -R go-rwx /workspace/trusted /opt/pg-prebuilt" in docker and "0777" not in docker
    assert re.search(r"^FROM \S+-kit1\.6\.\d+$", docker, re.M)


# --- the real sandbox, as root of a user namespace ----------------------------------------------

UNSHARE = ["unshare", "--user", "--map-root-user", "--map-auto", "--mount", "--pid", "--fork", "--mount-proc"]


@pytest.fixture(scope="module")
def escapes() -> dict[str, dict]:
    if subprocess.run([*UNSHARE, "true"], capture_output=True).returncode:
        pytest.skip("no user namespace with 65536 ids here")
    script = Path(__file__).with_name("escape_rows.py")
    run = subprocess.run([*UNSHARE, "sh", "-c", 'mount -t tmpfs -o mode=755 tmpfs /mnt && cd / && exec "$@"', "sh",
                          sys.executable, "-P", script, ROOT, "/mnt"], capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    rows = [json.loads(line[4:]) for line in run.stdout.splitlines() if line.startswith("ROW ")]
    return {row["name"]: row for row in rows}


def test_participant_code_cannot_leave_the_sandbox(escapes: dict[str, dict]) -> None:
    assert all(row["alive"] == [] for row in escapes.values())
    assert {name: row["rc"] for name, row in escapes.items()} == {
        "reference": 0, "daemon": 0, "overwrite": 0, "read": 0, "forged-suite": 1}
    assert escapes["overwrite"]["log"].count("Permission denied") == 2
    assert "424242" not in escapes["read"]["log"] and "Permission denied" in escapes["read"]["log"]
    assert escapes["reference"]["suite"].startswith("NATIVE_SUITE passed=31 failed=0 rc=0")
    assert escapes["forged-suite"]["suite"].startswith("NATIVE_SUITE passed=0 failed=31 rc=1")
    assert "30 later checks for the same reason" in escapes["forged-suite"]["suite"]


def test_the_logs_a_repeated_run_is_compared_by(tmp_path: Path) -> None:
    """docs/INSTRUCTOR.md's --cmd copies what evidence_files names, not the participant's consoles, and keeps the exit code."""
    root = Path(__file__).resolve().parents[3]
    line = next(ln.strip() for ln in (root / "docs/INSTRUCTOR.md").read_text().splitlines()
                if ln.startswith("    /workspace/scripts/entrypoint.sh; rc=$?"))
    line = line.replace("/workspace/scripts/entrypoint.sh", "(exit 1)")
    line = line.replace("/tmp/pg/", f"{tmp_path}/pg/").replace("/workspace/output", f"{tmp_path}/output")
    for segment in "PNE":
        (tmp_path / "pg" / segment / "dump").mkdir(parents=True)
        for node in range(5):
            (tmp_path / "pg" / segment / f"dump/n{node}.log").write_text(f"{segment}{node}")
    assert subprocess.run(["bash", "-c", line], check=False).returncode == 1
    pattern = re.search(r'^evidence_files: \["(.+)"\]$', (root / "scenario.yaml").read_text(), re.M)
    assert pattern
    found = {path.name: path.read_text() for path in (tmp_path / "output").glob(pattern[1])}
    assert found == {f"{s}-n{n}.log": f"{s}{n}" for s in "PNE" for n in (2, 3, 4)}
