"""tests/mutations: a row that did not run its own firmware must not count as killed."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/mutations"))

import matrix  # noqa: E402

ROWS = matrix.read_expected(ROOT / "tests/mutations/EXPECTED")
CHECK_IDS = set(
    re.findall(r"^  - ([a-z0-9_-]+)$", (ROOT / "scenario.yaml").read_text(encoding="utf-8"), re.M)
)


def test_prepare_puts_every_tree_where_lab_expects_it(tmp_path: Path) -> None:
    done = subprocess.run(
        ["sh", str(ROOT / "tests/mutations/run_mutations.sh"), "prepare"],
        check=False, capture_output=True, text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MUT_TREES": str(tmp_path / "trees")},
    )
    assert done.returncode == 0, done.stderr
    commands = done.stdout.splitlines()
    assert len(commands) == len(ROWS)
    for row, command in zip(ROWS, commands):
        words = command.split()
        tree = Path(words[words.index("--firmware") + 1])
        # Up to gt20 the attack trees landed in <tree>/<name>/ and the image fell back
        # to its starter.
        for name in matrix.TREE_FILES:
            assert (tree / name).is_file(), (row.name, name)


def test_every_patch_and_tree_has_a_row() -> None:
    names = {row.tree for row in ROWS}
    files = {path.stem for path in (ROOT / "tests/mutations").glob("*.patch")}
    trees = {p.name for d in ("tests/attacks", "redteam") for p in (ROOT / d).iterdir() if p.is_dir()}
    assert names == files | trees


def test_expected_names_only_checks_that_exist() -> None:
    for row in ROWS:
        assert set(row.checks) <= CHECK_IDS, row.name


def write_run(run: Path, failed: list[str], log: str, **extra: object) -> None:
    output = run / "output/output"
    output.mkdir(parents=True)
    ids = [matrix.SUITE, "power_cut_recovery_never_reuses_a_ratchet_epoch"]
    checks = [{"id": i, "title": i.replace("_", " "), "passed": i not in failed} for i in ids]
    (output / "results.json").write_text(json.dumps({"checks": checks, **extra}))
    if log:
        (run / "log.txt").write_text(log)


SOURCE = b"int x;\n"
GOOD_LOG = f"[INFO] ghost_protocol.c sha256={hashlib.sha256(SOURCE).hexdigest()}\n"
RECOVERY = "power_cut_recovery_never_reuses_a_ratchet_epoch"


@pytest.mark.parametrize(
    ("log", "words"),
    [
        ("[INFO] writable firmware mount is empty; using image seed\n" + GOOD_LOG, "starter"),
        ("", "no log.txt"),
        ("nothing\n", "does not name the firmware"),
        ("[INFO] ghost_protocol.c sha256=" + "0" * 64 + "\n", "another ghost_protocol.c"),
    ],
    ids=["seed", "no log", "no hash", "other hash"],
)
def test_row_without_its_own_firmware_is_invalid(log: str, words: str, tmp_path: Path) -> None:
    write_run(tmp_path / "run", [matrix.SUITE, RECOVERY], log)
    verdict, detail = matrix.judge(matrix.Row("x", "run", [RECOVERY]), tmp_path / "run", SOURCE)
    assert verdict == "INVALID"
    assert words in detail


def test_verdicts(tmp_path: Path) -> None:
    run_row = matrix.Row("x", "run", [RECOVERY])
    suite_row = matrix.Row("x", "suite", [matrix.SUITE])
    hole = matrix.Row("x", "survives", [])
    write_run(tmp_path / "killed", [RECOVERY], GOOD_LOG)
    write_run(tmp_path / "suite", [matrix.SUITE], GOOD_LOG)
    write_run(tmp_path / "clean", [], GOOD_LOG)
    write_run(tmp_path / "void", [RECOVERY], GOOD_LOG, infrastructure_errors=["x"])

    def verdict(row: matrix.Row, run: str) -> str:
        return matrix.judge(row, tmp_path / run, SOURCE)[0]

    write_run(tmp_path / "red", [], GOOD_LOG, build={"ok": False})
    not_run = {"checks": [{"id": matrix.SUITE, "title": matrix.SUITE, "passed": False},
                          {"id": RECOVERY, "title": RECOVERY, "passed": None, "not_run": True}]}
    write_run(tmp_path / "stopped", [], GOOD_LOG, **not_run)

    assert verdict(matrix.Row("x", "build", []), "red") == "MATCH KILLED"
    assert verdict(matrix.Row("x", "build", []), "clean") == "MISMATCH"
    assert verdict(hole, "red") == "MISMATCH"
    # A check that did not run is not a killed mutant.
    assert verdict(run_row, "stopped") == "MISMATCH"
    assert verdict(suite_row, "stopped") == "MATCH KILLED"
    assert verdict(run_row, "killed") == "MATCH KILLED"
    assert verdict(run_row, "suite") == "MISMATCH"
    assert verdict(run_row, "clean") == "MISMATCH"
    assert verdict(run_row, "void") == "INVALID"
    assert verdict(run_row, "absent") == "MISSING"
    assert verdict(suite_row, "suite") == "MATCH KILLED"
    assert verdict(hole, "clean") == "MATCH SURVIVED"
    assert verdict(hole, "killed") == "MISMATCH"


def test_compare_fails_when_no_row_has_a_result(tmp_path: Path) -> None:
    done = subprocess.run(
        ["sh", str(ROOT / "tests/mutations/run_mutations.sh"), "compare", str(tmp_path)],
        check=False, capture_output=True, text=True,
    )
    assert done.returncode == 1
    assert f"MISSING={len(ROWS)}" in done.stdout


def test_build_script_names_the_source_it_judges() -> None:
    script = (ROOT / "docker/scripts/build_firmware.sh").read_text()
    assert 'ghost_protocol.c sha256=$(sha256sum <"$FIRMWARE_DIR/ghost_protocol.c"' in script
    assert matrix.SEED_MESSAGE in script
