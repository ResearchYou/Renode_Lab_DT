"""entrypoint.sh with a stub grader, and run_lab.py with the real sandbox (tests/native/graded.py)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WRITES = "open('/workspace/output/results.json', 'w').write('{}'); raise SystemExit(%d)\n"
# Its own process namespace: another sandbox on this machine may use the same uid.
UNSHARE = ["unshare", "--map-root-user", "--map-auto", "--pid", "--fork", "--mount-proc"]


def entrypoint(tmp_path: Path, grader: str) -> subprocess.CompletedProcess:
    for name in ("scripts", "harness", "output"):
        (tmp_path / name).mkdir()
    shutil.copy(ROOT / "docker/scripts/entrypoint.sh", tmp_path / "scripts")
    (tmp_path / "harness/run_lab.py").write_text(grader)
    (tmp_path / "output/results.json").write_text("left over from the last run")
    return subprocess.run(
        ["bwrap", "--tmpfs", "/", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
         "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--dev", "/dev",
         "--proc", "/proc", "--bind", str(tmp_path), "/workspace",
         "/bin/bash", "/workspace/scripts/entrypoint.sh"], capture_output=True, text=True, check=False)


needs_bwrap = pytest.mark.skipif(not shutil.which("bwrap"), reason="bwrap not available")


@needs_bwrap
@pytest.mark.parametrize("code", [0, 1, 3])
def test_the_exit_code_is_the_graders(tmp_path, code):
    assert entrypoint(tmp_path, WRITES % code).returncode == code


@needs_bwrap
def test_a_grader_that_dies_is_a_void_run_and_not_a_fail(tmp_path):
    done = entrypoint(tmp_path, "1 / 0\n")
    assert done.returncode == 3 and "COULD NOT JUDGE" in done.stdout


def can_be_root() -> bool:
    return bool(shutil.which("unshare") and os.environ.get("LABKIT")) and subprocess.run(
        [*UNSHARE, "true"], capture_output=True).returncode == 0


needs_root = pytest.mark.skipif(not can_be_root(), reason="no user namespace with 65536 ids, or no LABKIT")


def graded(tree: Path, level: int, out: Path, **env: str):
    done = subprocess.run([*UNSHARE, sys.executable, str(ROOT / "tests/native/graded.py"), str(tree),
                           str(level), str(out)], capture_output=True, text=True,
                          env=dict(os.environ, YK_SEED="5", **env))
    assert (out / "results.json").is_file(), done.stdout + done.stderr
    return done, json.loads((out / "results.json").read_text())


@needs_root
@pytest.mark.parametrize("tree, level, code", [
    ("reference/firmware-l2", 2, 0), ("firmware-l2", 2, 1), ("reference/firmware", 3, 0), ("firmware", 3, 1), ("reference/firmware-l4", 4, 0), ("firmware-l4", 4, 1)])
def test_a_graded_run(tmp_path, tree, level, code):
    done, doc = graded(ROOT / tree, level, tmp_path)
    assert done.returncode == code, done.stdout
    assert doc["build"]["ok"] is True and doc["checks"][0]["id"] == "run-completes"
    assert doc["checks"][0]["passed"] and (doc["run"]["seed"], doc["run"]["level"]) == (5, level)
    assert doc["run"]["planned_s"] == pytest.approx(pytest.importorskip("lab_results").LEVELS[level].planned_s) and len(doc["firmware"]["sha256"]) == 64
    assert bool(doc["task"]["checks_passed"]) == (code == 0) and not doc["task"]["regressions"]
    assert "uart| [PASS] printed by the firmware" in done.stdout


def changed(tmp_path: Path, makefile: str) -> Path:
    tree = tmp_path / "firmware"
    shutil.copytree(ROOT / "firmware", tree)
    path = tree / "Makefile"
    path.write_text(path.read_text().replace("all:", f"{makefile}\nall:", 1))
    return tree


@needs_root
def test_a_red_build_stops_the_run(tmp_path):
    done, doc = graded(changed(tmp_path, "$(error main.c:1:1: error: nope)"), 3, tmp_path / "out")
    assert done.returncode == 1 and doc["build"]["ok"] is False and "nope" in doc["build"]["errors"][0]
    assert {c["passed"] for c in doc["checks"]} == {None} and "Renode" not in done.stdout
    assert doc["score"]["earned"] == 0


@needs_root
def test_a_link_in_place_of_the_elf_is_not_followed(tmp_path):
    hook = "$(shell mkdir -p build && ln -s /etc/passwd build/token.elf && touch -h -d 2099-01-01 build/token.elf)"
    tree = changed(tmp_path, hook)
    text = (tree / "Makefile").read_text()
    (tree / "Makefile").write_text(text.split("\nall:")[0] + "\nall:\n\t@echo linked\n")
    done, doc = graded(tree, 3, tmp_path / "out")
    assert done.returncode == 1 and doc["build"]["ok"] is False
    assert "root:" not in (tmp_path / "out/build.log").read_text()


@needs_root
def test_the_build_can_neither_read_nor_change_the_grader(tmp_path):
    hook = ("$(info hook: $(shell cd ../../../..; for d in $$(ls -d /tmp/yk-graded-*); do "
            "ls $$d/workspace/harness $$d/run; echo x >$$d/workspace/output/HOOKED; "
            "echo x >$$d/workspace/scripts/entrypoint.sh; echo x >$$d/workspace/firmware/HOOKED; done 2>&1))")
    done, doc = graded(changed(tmp_path, hook), 3, tmp_path / "out")
    log = (tmp_path / "out/build.log").read_text()
    assert log.count("ermission denied") >= 5 and "judge.py" not in log
    assert not (tmp_path / "out/HOOKED").exists() and doc["build"]["ok"] is True


@needs_root
def test_a_changed_grader_fails_the_run_before_the_simulation(tmp_path):
    done, doc = graded(ROOT / "reference/firmware", 3, tmp_path, GRADED_TAMPER="1")
    assert done.returncode == 1 and "Renode" not in done.stdout
    assert [c["id"] for c in doc["checks"] if c["passed"] is False] == ["trusted-inputs"]


@needs_root
@pytest.mark.parametrize("level, tree", [(3, "reference/firmware"), (4, "firmware-l4")])
def test_a_simulation_that_breaks_off_is_void(tmp_path, level, tree):
    done, doc = graded(ROOT / tree, level, tmp_path, GRADED_END="crash")
    assert (done.returncode, doc["verdict"]) == (3, "void")
    assert "before its end marker" in doc["infrastructure_error"]["text"]
    assert {c["passed"] for c in doc["checks"]} == {None}


@needs_root
@pytest.mark.parametrize("level, tree", [(3, "reference/firmware"), (4, "reference/firmware-l4")])
@pytest.mark.parametrize("env, text", [(dict(GRADED_END="busy", GRADED_BUDGET="3"), "the limit is 3 s"),
                                       (dict(GRADED_END="silent"), "logged no time of its own")])
def test_a_simulation_the_firmware_stops_fails_and_nothing_else_is_judged(tmp_path, level, tree, env, text):
    done, doc = graded(ROOT / tree, level, tmp_path, **env)
    assert (done.returncode, doc["verdict"]) == (1, "fail"), done.stdout
    assert [(c["id"], c["passed"]) for c in doc["checks"] if c["passed"] is not None] == [("run-completes", False)]
    assert text in doc["checks"][0]["detail"] and doc["score"]["earned"] == 0


def test_what_the_token_prints_is_shown_up_to_a_limit(tmp_path, capsys):
    path = tmp_path / "token_uart.txt"
    path.write_text("[PASS] waiting\n" * 10000)
    pytest.importorskip("run_lab").show_uart(path)
    shown = capsys.readouterr().out
    assert len(shown) < 2 * 65536 and "of 150000 bytes" in shown
    assert all(line.startswith(("uart| ", "(", "=")) for line in shown.splitlines() if line)


def test_only_the_graders_own_files_of_an_earlier_run_are_removed(tmp_path):
    """`lab batch` runs many rows in one container and saves each in output/batch."""
    run_lab = pytest.importorskip("run_lab")
    (tmp_path / "batch/reference@s1").mkdir(parents=True)
    (tmp_path / "secret").write_text("not the grader's")
    for name in run_lab.OUTPUTS:
        (tmp_path / name).write_text("old")
    (tmp_path / "renode.log").unlink()
    (tmp_path / "renode.log").symlink_to(tmp_path / "secret")
    (tmp_path / "bench.log").unlink()
    (tmp_path / "bench.log").mkdir()
    run_lab.clear(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["batch", "secret"]
    assert (tmp_path / "batch/reference@s1").is_dir() and (tmp_path / "secret").read_text() == "not the grader's"


@needs_root
@pytest.mark.parametrize("level, tree", [(3, "firmware"), (4, "firmware-l4")])
def test_the_grader_writes_no_file_it_would_not_remove(tmp_path, level, tree):
    graded(ROOT / tree, level, tmp_path)
    assert {p.name for p in tmp_path.iterdir()} <= set(pytest.importorskip("run_lab").OUTPUTS)
