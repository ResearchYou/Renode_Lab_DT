"""The trees that are copied around: given files, sizes, patches, check lists, the Renode script."""

import re
import subprocess
from pathlib import Path

import checks
import gen_resc
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference/firmware-l1"


def test_given_files_are_the_graders():
    base = ROOT / "trusted/given"
    for tree in (ROOT / "firmware", REFERENCE):
        for path in base.rglob("*.[ch]"):
            assert (tree / path.relative_to(base)).read_bytes() == path.read_bytes(), "run tests/sync_given.sh"


def test_every_patch_applies_and_has_a_row():
    rows = set(parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), "1").mutants)
    patches = [*(ROOT / "tests/mutations/l1").glob("*.patch"), *(ROOT / "redteam/attacks").glob("*.patch")]
    assert rows == {p.stem for p in patches} | {p.parent.name for p in (ROOT / "redteam").glob("*/src")}
    for patch in patches:
        # An attack on the grader changes the starter, so that a run it passes is the attack's work.
        base = ROOT / "firmware" if patch.parent.name == "attacks" else REFERENCE
        subprocess.run(["patch", "--dry-run", "-s", "-F0", "-p1", "-d", str(base), "-i", str(patch)], check=True)


def test_scenario_yaml_names_the_checks():
    yaml = (ROOT / "scenario.yaml").read_text()
    for key, want in (("checks", tuple(checks.TABLE)), ("baseline", checks.BASELINE)):
        listed = re.search(rf"^{key}:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]
        assert tuple(line.strip() for line in listed) == want


def test_the_participant_sees_no_solution():
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert {"reference/", "redteam/", "tests/", "docs/"} <= set(ignored)
    seen = "".join(p.read_text() for p in (ROOT / "firmware/src").glob("*.c")) + (ROOT / "ide/problem/problem.md").read_text()
    assert "differs |=" not in seen and not re.search(r"record.{0,40}before.{0,40}(answer|compar)", seen, re.I | re.S)


def test_renode_script(tmp_path):
    text = gen_resc.write_run(Path("/x/lock.elf"), Path("/x/VaultFront.cs"), Path("/x/script.txt"), 200.0, tmp_path).read_text()
    assert "LoadBinary" in text.split("macro reset")[1].splitlines()[0]
    assert 'RunFor "00:03:20.050000"' in text and text.rstrip().endswith("quit")
    assert text.index("LogPath") < text.index("ScriptPath")
