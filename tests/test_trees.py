"""The trees that are copied around: given files, patches, the check lists, the script, what the image takes."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import checks
import gen_resc
import grade
import predict
import pytest
from gv_plan import Plan
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
TREES = {"firmware": 1, "reference/firmware-l1": 1, "levels/2/firmware": 2, "reference/firmware-l2": 2}
TEXTS = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md"}


@pytest.mark.parametrize("tree", TREES)
def test_given_files_are_the_graders(tree):
    wanted = {}
    for base in [ROOT / "trusted/given", ROOT / "trusted/given_l2"][:TREES[tree]]:
        wanted |= {path.relative_to(base): path.read_bytes() for path in base.rglob("*") if path.is_file()}
    for path, content in wanted.items():
        assert (ROOT / tree / path).read_bytes() == content, "run tests/sync_given.sh"


def test_the_starter_of_level_2_is_the_solution_of_level_1():
    for name in ("q15.c", "fir.c", "fir_state.h"):
        texts = {(ROOT / tree / "src" / name).read_text() for tree in TREES if tree != "firmware"}
        assert len(texts) == 1, name


@pytest.mark.parametrize("level", [1, 2])
def test_every_patch_applies_and_has_a_row(level):
    rows = set(parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), str(level)).mutants)
    reference, starter, mutants, accepted = predict.PLACES[level]
    folders = {mutants: reference, "redteam/attacks": starter, accepted: reference}
    names = {p.parent.name for p in (ROOT / "redteam").glob("*/src") if predict.of_level_2(p.parent.name) == (level == 2)}
    for folder, tree in folders.items():
        for patch in sorted((ROOT / folder).glob("*.patch")):
            if folder == "redteam/attacks" and predict.of_level_2(patch.stem) != (level == 2):
                continue
            names.add(patch.stem)
            subprocess.run(["patch", "--dry-run", "-s", "-F0", "-p1", "-d", str(ROOT / tree), "-i", str(patch)], check=True)
    assert rows == names == set(predict.rows(level))


@pytest.mark.parametrize("level", [1, 2])
def test_expected_names_only_checks(level):
    for name, row in parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), str(level)).mutants.items():
        assert row.always | row.sometimes <= set(checks.checks_of(level)), name


def test_the_patches_are_the_ones_the_script_writes(tmp_path):
    for part in ("reference", "levels", "trusted", "tests", "accepted", "redteam"):
        shutil.copytree(ROOT / part, tmp_path / part, ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run([sys.executable, tmp_path / "tests/mutations/make_patches.py"], check=True)
    for folder in ("tests/mutations", "accepted", "redteam"):
        subprocess.run(["diff", "-r", "-x", "__pycache__", ROOT / folder, tmp_path / folder], check=True)


@pytest.mark.parametrize("level", [1, 2])
def test_scenario_yaml_and_statement_name_the_same_checks(level):
    yaml = (ROOT / "scenario.yaml").read_text()

    def listed(key):
        return [line.strip() for line in re.search(rf"^{key}:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]]

    table = list(checks.checks_of(level))
    assert listed({1: "checks_level1", 2: "checks"}[level]) == table
    assert tuple(listed("baseline")) == checks.BASELINE
    assert re.findall(r"^\| `([a-z-]+)` \|", (ROOT / TEXTS[level]).read_text(), re.M) == table
    assert set(re.findall(r"^\| `([a-z-]+)` \|", (ROOT / "docs/INSTRUCTOR.md").read_text(), re.M)) == set(checks.TABLE_2)


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_and_the_grader_have_the_same_limits(level):
    text = (ROOT / TEXTS[level]).read_text()
    for hz in checks.NOTCHES[level]:
        assert all(f"{abs(v):.9f}" in text for v in checks.NOTCH[hz])
    for wanted in (f"{checks.ERROR_LIMIT_DB:.0f} dBFS".replace("-", "−"), f"{checks.WHINE_LIMIT_DB:.0f} dBFS".replace("-", "−"),
                   f"{checks.DELAY} samples", "8 ms", "within 1 dB"):
        assert wanted in text or wanted.replace("−", "-") in text, wanted


def test_the_script_starts_the_clock_last_and_has_an_end_marker(tmp_path):
    text = gen_resc.write_run(Path("/x/cabinet.elf"), Path("/x/GaraCodec.cs"), tmp_path, Plan(5, 2)).read_text()
    order = [text.index(word) for word in ("LoadELF", "codec Logs", "codec Gains", "codec Losses", "codec Capture", "SetGlobalAdvanceImmediately", "RunFor", "LABKIT-END")]
    assert order == sorted(order) and "PerformanceInMips 16" in text
    assert "SetGlobalAdvanceImmediately" not in gen_resc.write_run(Path("/x/c.elf"), Path("/x/G.cs"), tmp_path, Plan(5), advance_immediately=False).read_text()


def test_the_solution_stays_out_of_the_image():
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert {"reference/", "redteam/", "accepted/", "tests/", "docs/"} <= set(ignored)
    for path in (ROOT / "firmware").rglob("*.[ch]"):
        assert "sum >> 15" not in path.read_text() and "Q30" not in path.read_text()
    docker = (ROOT / "docker/Dockerfile").read_text() + (ROOT / "docker/Dockerfile.ide").read_text()
    # The starter of level 2 solves level 1: only the folder of the chosen level may be copied.
    assert not re.search(r"levels/(?!\$\{LEVEL\})", "\n".join(row for row in docker.splitlines() if row.startswith("COPY")))


def test_ide_has_the_compiler_of_the_sample_tests():
    """In garavoce-ide:gv04-l1 the first command of the statement ended in `gcc: command not found`."""
    installed = (ROOT / "docker/Dockerfile.ide").read_text().replace("\\", " ").split()
    for script in ("firmware/tests/run.sh", "levels/2/firmware/tests/run.sh"):
        compiler = next(line.split()[0] for line in (ROOT / script).read_text().splitlines() if " -std=" in line)
        assert compiler in installed, f"{script} calls {compiler}, the IDE image does not install it"


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_names_the_budget_the_half_rule_and_the_jump(level):
    text = (ROOT / TEXTS[level]).read_text()
    assert f"{grade.CPU_BUDGET_S:.0f} s of processor time" in text
    assert "before half of its virtual time fails" in text and "not judged" in text
    assert "neither RAM nor flash" in text and "report names the address" in text
    assert "60 %" not in text and "busy_limit" not in text
