"""EXPECTED names every patch and accepted alternative, every patch applies to its reference, and the
new mt09 rows are the jump, the yield loop and the spin loop."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

MUTATIONS = ROOT / "trusted/mutations"
ALT_TREES = {1: ("speed_from_count_10ms", "feed_forward_law", "commutation_in_thread"),
             2: ("speed_from_count_10ms", "feed_forward_law", "commutation_in_thread",
                 "stall_by_current_and_speed", "limit_off_until_look", "limit_every_200us")}

STARTERS = ("starter", "starter_anyway")


def rows(level):
    text = (MUTATIONS / "EXPECTED").read_text()
    block = text.split(f"[level {level}]\n", 1)[1].split("[level ", 1)[0]
    return set(re.findall(r"^([\w-]+):", block, re.M))


def patches(level):
    return sorted((MUTATIONS / f"l{level}").glob("*.patch"))


@pytest.mark.parametrize("level,mutants", [(1, 18), (2, 29)])
def test_expected_names_every_patch_and_accepted_alternative(level, mutants):
    assert len(patches(level)) == mutants
    assert rows(level) == {p.stem for p in patches(level)} | set(ALT_TREES[level]) | {"reference", *STARTERS}


@pytest.mark.parametrize("level", [1, 2])
def test_the_pack_of_record_flies_every_expected_row_at_two_seeds(tmp_path, level):
    subprocess.run([sys.executable, "-B", str(ROOT / "tests/pack_rows.py"), "--level", str(level),
                    "--part", "record", "--out", str(tmp_path / "pack")], check=True, capture_output=True)
    labels = [line.split("\t")[0] for line in (tmp_path / "pack/ROWS.tsv").read_text().splitlines()[1:]]
    assert len(labels) == len(set(labels))
    names = [label.split("@")[0] for label in labels]
    assert set(names) == rows(level)
    assert names.count("reference") == 21 and "reference@s1-again" in labels
    assert all(names.count(name) == 2 for name in rows(level) - {"reference"})


@pytest.mark.parametrize("level", [1, 2])
def test_every_patch_applies_and_changes_the_reference(tmp_path, level):
    ref = ROOT / f"reference/firmware-l{level}"
    for patch in patches(level):
        app = tmp_path / patch.stem
        shutil.copytree(ref, app)
        subprocess.run(["git", "apply", str(patch)], cwd=app / "src", check=True,
                       env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
        assert any(p.read_bytes() != (app / p.relative_to(ref)).read_bytes()
                   for p in ref.rglob("*") if p.is_file()), patch.stem


@pytest.mark.parametrize("level", [1, 2])
def test_the_jump_and_yield_patches_do_what_they_say(level):
    jump = (MUTATIONS / f"l{level}/jump_to_nowhere.patch").read_text()
    assert "0x60000001u" in jump and "3 * CONFIG_SYS_CLOCK_TICKS_PER_SEC" in jump
    yield_loop = (MUTATIONS / f"l{level}/poll_yield.patch").read_text()
    assert "k_yield();" in yield_loop and "sc_command(&c)" in yield_loop
