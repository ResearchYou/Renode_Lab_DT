"""The trees that are copied around: given files, sizes, patches, check lists, the Renode script."""

import re
import subprocess
from pathlib import Path

import checks
import gen_resc
import predict
import pytest
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference/firmware-l1"


def test_given_files_are_the_graders():
    for base, trees in ((ROOT / "trusted/given", (ROOT / "firmware", REFERENCE)),
                        (ROOT / "levels/2/given", (ROOT / "levels/2/firmware", ROOT / "reference/firmware-l2"))):
        for tree in trees:
            for path in base.rglob("*.[ch]"):
                assert (tree / path.relative_to(base)).read_bytes() == path.read_bytes(), "run tests/sync_given.sh"


def test_level_2_starts_from_the_solution_of_level_1():
    for path in REFERENCE.rglob("*"):
        if path.is_file() and path.name not in ("vault.h", "vault_hub.h", "main.c", "journal.c", "lock.c", "run.sh"):
            assert (ROOT / "levels/2/firmware" / path.relative_to(REFERENCE)).read_bytes() == path.read_bytes(), path
    image = (ROOT / "docker/Dockerfile").read_text()
    assert "COPY levels/${LEVEL}/ harness/level/" in image and "COPY levels/ " not in image


@pytest.mark.parametrize("level", [1, 2])
def test_every_patch_applies_and_has_a_row(level, tmp_path):
    assert set(parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), str(level)).mutants) == set(predict.rows(level))
    for name in predict.rows(level):
        # patched() takes the starter for an attack on the grader, so that a run it passes is the attack's work.
        (tmp_path / name).mkdir()
        assert (predict.patched(name, tmp_path / name, level) / "src").is_dir()


def test_scenario_yaml_names_the_checks():
    yaml = (ROOT / "scenario.yaml").read_text()
    listed = re.search(r"^checks:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]
    assert tuple(line.strip() for line in listed) == tuple(checks.TABLE)
    for level in (1, 2):
        assert re.search(rf"^  {level}: \[(.*)\]$", yaml.split("baseline:")[1], re.M)[1].split(", ") == list(checks.BASELINE)


def test_the_participant_sees_no_solution():
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert {"reference/", "redteam/", "tests/", "docs/"} <= set(ignored)
    seen = "".join(p.read_text() for p in (ROOT / "firmware/src").glob("*.c")) + (ROOT / "ide/problem/problem.md").read_text()
    assert "differs |=" not in seen and not re.search(r"record.{0,40}before.{0,40}(answer|compar)", seen, re.I | re.S)


def test_renode_script(tmp_path):
    text = gen_resc.write_run(Path("/x/lock.elf"), Path("/x/VaultFront.cs"), Path("/x/script.txt"), 200.0, tmp_path).read_text()
    rows = text.splitlines()
    assert "LoadBinary" in text.split("macro reset")[1].splitlines()[0]
    assert text.index("LogPath") < text.index("ScriptPath")
    assert rows[-1] == "quit" and "LABKIT-END " in rows[-2] and "LABKIT_END_FILE" in rows[-3]
    runs = [row for row in rows if row.startswith("emulation RunFor")]
    marks = [row for row in rows if "LABKIT-AT " in row]
    assert len(runs) == gen_resc.MARKS + 1 == 11 and len(marks) == gen_resc.MARKS == 10
    assert all(rows[rows.index(run) + 1] == mark for run, mark in zip(runs, marks))
    assert all("=='lock'" in mark and "b.append('lock:'" in mark for mark in marks), marks[0]
    tokens = {re.search(r"LABKIT-AT ([0-9a-f]+) ", mark)[1] for mark in marks}
    assert len(tokens) == 1
    seconds = [sum(float(x) * f for x, f in zip(row.split('"')[1].split(":")[1:], (60, 1))) for row in runs]
    total = 200.05
    assert abs(sum(seconds) - total) < 1e-6
    assert all(abs(s / 0.0001 - round(s / 0.0001)) < 1e-6 for s in seconds)
    at = [sum(seconds[:i + 1]) / total for i in range(len(seconds) - 1)]
    assert abs(at[0] - 0.03) < 1e-4 and all(abs(x - round(x, 1)) < 1e-4 for x in at[1:]), at
    assert not any("Unregister" in row for row in rows)  # nrf52840.repl has no bank at 0x60000000
