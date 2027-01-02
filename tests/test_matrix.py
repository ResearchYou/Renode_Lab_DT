"""tests/mutations: a row that did not run its own firmware must not count as killed."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/mutations"))

import matrix  # noqa: E402

ROWS = matrix.read_rows(ROOT, "3")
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
    pairs = [(row, label) for row in ROWS for label in matrix.settings(row)]
    assert len(commands) == len(pairs)
    for (row, _), command in zip(pairs, commands):
        words = command.split()
        tree = Path(words[words.index("--firmware") + 1])
        # Up to gt20 the attack trees landed in <tree>/<name>/ and the image fell back
        # to its starter.
        for name in matrix.TREE_FILES:
            assert (tree / name).is_file(), (row.name, name)


def test_every_patch_and_tree_has_a_row() -> None:
    names = {row.name for row in ROWS}
    files = {path.stem for d in ("tests/mutations", "tests/equivalent/mutations")
             for path in (ROOT / d).glob("*.patch")}
    trees = {p.name for d in ("tests/attacks", "redteam") for p in (ROOT / d).iterdir() if p.is_dir()}
    assert names == files | trees


def test_expected_names_only_checks_that_exist() -> None:
    for level in "123":
        for row in matrix.read_rows(ROOT, level):
            assert set(row.checks) <= CHECK_IDS, row.name


def test_jump_to_nowhere_is_a_patch_and_a_row_at_every_level() -> None:
    for level in "123":
        row = next(row for row in matrix.read_rows(ROOT, level) if row.name == "jump_to_nowhere")
        assert row.kind == "run" and row.checks == ["run-completes"]
    for path in (ROOT / "tests/mutations_l1/jump_to_nowhere.patch",
                 ROOT / "tests/mutations/jump_to_nowhere.patch"):
        text = path.read_text(encoding="utf-8")
        assert "#if defined(__arm__)" in text
        assert "((void (*)(void))0x60000001u)();" in text
        assert "calls++ == 1u" in text


def test_every_level_has_its_rows() -> None:
    """Levels 2 and 3 have one reference and one set of checks; level 1 has its own."""
    assert matrix.read_rows(ROOT, "2") == ROWS
    first = matrix.read_rows(ROOT, "1")
    assert {p.stem for p in (ROOT / "tests/mutations_l1").glob("*.patch")} < {row.name for row in first}
    assert all(row.kind == "run" for row in first)
    # A known hole ("survives") excuses nothing; none is left.
    assert [row.name for row in ROWS if row.kind == "survives"] == []
    assert [row.name for row in ROWS if row.kind == "equivalent"] == ["arch_ram_epoch"]


def test_a_row_outside_a_section_is_refused(tmp_path: Path) -> None:
    (tmp_path / "EXPECTED").write_text("ctor: suite:x\n[level 3]\n")
    with pytest.raises(SystemExit, match="in no .level N. section"):
        matrix.read_expected(tmp_path / "EXPECTED")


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
    equivalent = matrix.Row("x", "equivalent", [])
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
    assert verdict(equivalent, "clean") == "MATCH SURVIVED"
    assert verdict(equivalent, "killed") == "MISMATCH"


def test_compare_fails_when_no_row_has_a_result(tmp_path: Path) -> None:
    done = subprocess.run(
        ["sh", str(ROOT / "tests/mutations/run_mutations.sh"), "compare", str(tmp_path)],
        check=False, capture_output=True, text=True,
    )
    assert done.returncode == 1
    assert f"MISSING={2 * len(ROWS) - 1}" in done.stdout  # refembed has one run


def sources(tmp_path: Path) -> dict[str, bytes]:
    """{label: the ghost_protocol.c it must run}"""
    found = {}
    for row in ROWS:
        code = (matrix.write_tree(ROOT, row.name, tmp_path / "trees" / row.name) / "ghost_protocol.c").read_bytes()
        found |= dict.fromkeys(matrix.settings(row), code)
    return found


def write_batch(out: Path, code: dict[str, bytes], pods: list[str]) -> None:
    """A `lab batch --out` directory in which every row did what EXPECTED says."""
    lines = ["label\texit\tverdict\tfailed\tseconds\tpeak_mib", "reference@s0\t0\tpass\t-\t200\t900"]
    pairs = [(row, label) for row in ROWS for label in matrix.settings(row)]
    for number, (row, label) in enumerate(pairs):
        place = out / pods[number % len(pods)] / "output/batch" / label
        place.mkdir(parents=True)
        checks = [{"id": check, "title": "Another title", "passed": False} for check in row.checks]
        (place / "results.json").write_text(json.dumps({"checks": checks, "build": {"ok": row.kind != "build"}}))
        digest = hashlib.sha256(code[label]).hexdigest()
        (place / "log.txt").write_text(f"[INFO] ghost_protocol.c sha256={digest}\n")
        verdict = "fail" if row.kind != "equivalent" else "pass"
        lines.append(f"{label}\t1\t{verdict}\t{','.join(row.checks) or '-'}\t200\t900")
    (out / "table.tsv").write_text("\n".join(lines) + "\n")


def compare(out: Path) -> tuple[int, str]:
    done = subprocess.run(
        ["sh", str(ROOT / "tests/mutations/run_mutations.sh"), "compare", str(out)],
        check=False, capture_output=True, text=True,
    )
    return done.returncode, done.stdout


def test_compare_reads_a_lab_batch(tmp_path: Path) -> None:
    code = sources(tmp_path)
    for name, pods in (("one", ["."]), ("two", ["p1", "p2"])):
        write_batch(tmp_path / name, code, pods)
        status, text = compare(tmp_path / name)
        assert status == 0, text
        assert "CONTROL reference@s0 verdict=pass" in text
    out = tmp_path / "one"
    rows = out / "output/batch"
    # Its verdict is the expected one, but the starter ran.
    (rows / "energylie/log.txt").write_text(matrix.SEED_MESSAGE)
    (rows / "ctor/log.txt").write_text("[INFO] ghost_protocol.c sha256=" + "0" * 64)
    table = (out / "table.tsv").read_text()
    table = re.sub(r"(?m)^interpose\t.*\n", "", table)
    table = re.sub(r"(?m)^initarray\t1\tfail", "initarray\t137\ttimeout", table)
    (out / "table.tsv").write_text(table)
    status, text = compare(out)
    assert status == 1
    lines = {line.split()[1]: line for line in text.splitlines() if line.startswith("MUTATION ")}
    assert " INVALID: " in lines["energylie"] and " INVALID: " in lines["ctor"]
    assert " MISSING: the row is not in table.tsv" in lines["interpose"]
    assert " MISSING: table.tsv says timeout" in lines["initarray"]
    assert "INVALID=2" in text and "MISSING=2" in text


def test_compare_reads_several_batches_of_several_levels(tmp_path: Path) -> None:
    """A row counts for the level ROWS.tsv gives it, and a run without a verdict hides no other."""
    code = sources(tmp_path)
    write_batch(tmp_path / "all/first", code, ["."])
    table = (tmp_path / "all/first/table.tsv").read_text()
    labels = [line.split("\t")[0] for line in table.splitlines()[1:]]
    for name, level, body in (
        ("first", 3, table),
        ("later", 3, re.sub(r"\t(pass|fail)\t", "\tnot-run\t", table)),
        ("other", 1, re.sub(r"\tfail\t", "\tpass\t", table)),
    ):
        out = tmp_path / "all" / name
        out.mkdir(exist_ok=True)
        (out / "table.tsv").write_text(body)
        (out / "ROWS.tsv").write_text("".join(
            f"{label}\tbase=base\tTAG_COUNT=6 GHOSTTAG_LEVEL={level}\n" for label in labels))
    status, text = compare(tmp_path / "all")
    assert status == 0, text
    (tmp_path / "all/first/ROWS.tsv").unlink()
    assert "MISSING" in compare(tmp_path / "all")[1]


RUNNER = Path.home() / "Renode_Lab_DT-factory/factory/remote/lab-batch-runner.py"


def test_pack_gives_every_row_its_own_tree(tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    command = ["sh", str(ROOT / "tests/mutations/run_mutations.sh"), "pack", str(pack)]
    done = subprocess.run(command, check=False, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    lines = [line.split("\t") for line in (pack / "ROWS.tsv").read_text().splitlines()[1:]]
    labels = [line[0] for line in lines]
    assert labels[: len(matrix.CONTROLS) + len(ROWS)] == [*matrix.CONTROLS, *(row.name for row in ROWS)]
    assert set(labels) == {*matrix.CONTROLS, *(label for row in ROWS for label in matrix.settings(row))}
    sector = {line[0]: dict(item.split("=") for item in line[2].split())["SECTOR_INDEX"] for line in lines}
    assert (sector["arch_rollover_page_one"], sector["arch_rollover_page_one@s3"]) == ("1", "3")
    assert (sector["uncounted_writes"], sector["uncounted_writes@s1"]) == ("0", "1")
    code = sources(tmp_path)
    for number, (label, tree, environment) in enumerate(lines):
        firmware = tmp_path / "installed" / str(number)
        for item in tree.split():
            shutil.copytree(pack / item.partition("=")[2], firmware, dirs_exist_ok=True)
        assert not (firmware / ".lab-delete").exists()
        for name in matrix.TREE_FILES:
            assert (firmware / name).is_file()
        if label in code:
            assert (firmware / "ghost_protocol.c").read_bytes() == code[label]
        assert dict(item.split("=") for item in environment.split()).keys() >= matrix.DEFAULTS.keys()
    if RUNNER.is_file():
        checked = subprocess.run([sys.executable, str(RUNNER), "--check", "--rows", str(pack / "ROWS.tsv"),
                                  "--pack", str(pack)], check=False, capture_output=True, text=True)
        assert checked.returncode == 0, checked.stderr
    again = subprocess.run(command, check=False, capture_output=True, text=True)
    assert again.returncode != 0 and "is not empty" in again.stderr


def test_pack_with_named_rows_only(tmp_path: Path) -> None:
    assert matrix.pack(ROOT, tmp_path / "some", ["reference@s0", "arch_ram_epoch"]) == 0
    assert len((tmp_path / "some/ROWS.tsv").read_text().splitlines()) == 3
    with pytest.raises(SystemExit, match="no such row: nothing"):
        matrix.pack(ROOT, tmp_path / "none", ["nothing"])


@pytest.mark.parametrize("level", ["1", "2"])
def test_pack_of_a_level_has_its_reference_and_starter(level: str, tmp_path: Path) -> None:
    done = subprocess.run(
        ["sh", str(ROOT / "tests/mutations/run_mutations.sh"), "pack", str(tmp_path / "pack")],
        check=False, capture_output=True, text=True, env=os.environ | {"LEVEL": level},
    )
    assert done.returncode == 0, done.stderr
    lines = (tmp_path / "pack/ROWS.tsv").read_text().splitlines()[1:]
    assert len(lines) == len(matrix.CONTROLS) + sum(len(matrix.settings(r)) for r in matrix.read_rows(ROOT, level))
    assert all(f"GHOSTTAG_LEVEL={level}" in line for line in lines)
    row = {line.split("\t")[0]: line.split("\t")[1:] for line in lines}
    assert row["reference@s0-again"] == row["reference@s0"]
    base = (tmp_path / "pack/base/ghost_protocol.c").read_bytes()
    assert base == (ROOT / ("reference/level1" if level == "1" else "reference/firmware")
                    / "ghost_protocol.c").read_bytes()
    starter = (tmp_path / "pack/overlay/starter/ghost_protocol.c").read_bytes()
    assert starter == (ROOT / f"firmware_levels/level{level}.c").read_bytes()


def test_build_script_names_the_source_it_judges() -> None:
    script = (ROOT / "docker/scripts/build_firmware.sh").read_text()
    assert 'ghost_protocol.c sha256=$(sha256sum <"$FIRMWARE_DIR/ghost_protocol.c"' in script
    assert matrix.SEED_MESSAGE in script


def test_attacks_on_the_grader_are_counted_apart_from_the_mutants(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    attacks = {d.name for r in ("tests/attacks", "redteam") for d in (ROOT / r).iterdir() if d.is_dir()}
    for level in "23":
        rows = matrix.read_rows(ROOT, level)
        assert {row.name for row in rows if row.red_team} == attacks and len(attacks) == 16
        assert not any("class" in row.environment for row in rows)
    assert not any(row.red_team for row in matrix.read_rows(ROOT, "1"))
    matrix.compare(ROOT, tmp_path, "3")
    rows = matrix.read_rows(ROOT, "3")
    assert f"MUTATIONS {len(rows) - 16} RED-TEAM 16 RUNS" in capsys.readouterr().out
