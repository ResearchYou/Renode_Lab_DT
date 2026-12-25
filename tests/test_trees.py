"""The trees that are copied around: given files, patches, the check lists, the script, what the image takes."""

import re
import subprocess
from pathlib import Path

import checks
import gen_resc
import pytest
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
TREES = ("firmware", "reference/firmware-l1")


@pytest.mark.parametrize("tree", TREES)
def test_given_files_are_the_graders(tree):
    base = ROOT / "trusted/given"
    for path in filter(Path.is_file, base.rglob("*")):
        assert (ROOT / tree / path.relative_to(base)).read_bytes() == path.read_bytes(), "run tests/sync_given.sh"


def test_every_patch_applies_and_has_a_row():
    rows = set(parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), "1").mutants)
    folders = {"tests/mutations/l1": "reference/firmware-l1", "redteam/attacks": "firmware",
               "accepted": "reference/firmware-l1"}
    names = {p.parent.name for p in (ROOT / "redteam").glob("*/src")}
    for folder, tree in folders.items():
        for patch in sorted((ROOT / folder).glob("*.patch")):
            names.add(patch.stem)
            subprocess.run(["patch", "--dry-run", "-s", "-F0", "-p1", "-d", str(ROOT / tree), "-i", str(patch)], check=True)
    assert rows == names


def test_expected_names_only_checks():
    for name, row in parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), "1").mutants.items():
        assert row.always | row.sometimes <= set(checks.TABLE), name


def test_scenario_yaml_and_statement_name_the_same_checks():
    yaml = (ROOT / "scenario.yaml").read_text()

    def listed(key):
        return [line.strip() for line in re.search(rf"^{key}:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]]

    assert listed("checks") == list(checks.TABLE)
    assert tuple(listed("baseline")) == checks.BASELINE
    assert re.findall(r"^\| `([a-z-]+)` \|", (ROOT / "ide/problem/problem.md").read_text(), re.M) == list(checks.TABLE)
    assert set(re.findall(r"^\| `([a-z-]+)` \|", (ROOT / "docs/INSTRUCTOR.md").read_text(), re.M)) == set(checks.TABLE)


def test_the_statement_and_the_grader_have_the_same_limits():
    text = (ROOT / "ide/problem/problem.md").read_text()
    for wanted in (f"{checks.ERROR_LIMIT_DB:.0f} dBFS".replace("-", "−"), f"{checks.WHINE_LIMIT_DB:.0f} dBFS".replace("-", "−"),
                   f"{checks.DELAY} samples", "8 ms", "within 1 dB"):
        assert wanted in text or wanted.replace("−", "-") in text, wanted


def test_the_script_starts_the_clock_last_and_has_an_end_marker(tmp_path):
    text = gen_resc.write_run(Path("/x/cabinet.elf"), Path("/x/GaraCodec.cs"), tmp_path).read_text()
    order = [text.index(word) for word in ("LoadELF", "codec Logs", "codec Capture", "SetGlobalAdvanceImmediately", "RunFor", "LABKIT-END")]
    assert order == sorted(order) and "PerformanceInMips 16" in text
    assert "SetGlobalAdvanceImmediately" not in gen_resc.write_run(Path("/x/c.elf"), Path("/x/G.cs"), tmp_path, advance_immediately=False).read_text()


def test_the_solution_stays_out_of_the_image():
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert {"reference/", "redteam/", "accepted/", "tests/", "docs/"} <= set(ignored)
    for path in (ROOT / "firmware").rglob("*.[ch]"):
        assert "sum >> 15" not in path.read_text()
