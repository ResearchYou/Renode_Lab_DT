"""The lists of wrong firmwares and alternatives: each patch applies and changes its reference,
EXPECTED names each, and every row of the model's study has its patch."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/model"))
import watch  # noqa: E402

MUTATIONS = ROOT / "trusted/mutations"
RED_TEAM = {"job_register_read_by_the_firmware", "never_sleeps", "upper_ram"}
CONTROLS = {"reference", "reference-graded", "starter"}


def rows(level):
    text = (MUTATIONS / "EXPECTED").read_text()
    block = text.split(f"[level {level}]\n", 1)[1].split("[level ", 1)[0]
    return dict(re.findall(r"^([\w-]+): (.*)$", block, re.M))


def patches(level):
    return {p.stem: p for p in (MUTATIONS / f"l{level}").glob("*.patch")}


def alternatives(level):
    return {p.name for p in (ROOT / f"reference/alternatives-l{level}").iterdir()}


@pytest.mark.parametrize("level,count,alts", [(1, 27, 8), (2, 32, 8)])
def test_expected_names_every_patch_and_alternative(level, count, alts):
    assert len(patches(level)) == count and len(alternatives(level)) == alts
    assert set(rows(level)) == set(patches(level)) | alternatives(level) | CONTROLS


def test_every_wrong_row_of_the_model_has_a_patch():
    l1 = {c.name for c in watch.L1_MUTANTS}
    assert l1 <= set(patches(1))
    assert {c.name for c in watch.L2_ONLY} <= set(patches(2))
    # a level 1 row is flown at level 2 too where its named check there differs, and as red team
    assert l1 & set(patches(2)) == {"sequence_restarts_at_boot", "job_register_read_by_the_firmware"}


@pytest.mark.parametrize("level", [1, 2])
def test_every_patch_applies_and_changes_the_reference(tmp_path, level):
    ref = ROOT / f"reference/firmware-l{level}"
    for name, patch in patches(level).items():
        app = tmp_path / name
        shutil.copytree(ref, app)
        subprocess.run(["git", "apply", str(patch)], cwd=app, check=True,
                       env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
        assert any(f.read_bytes() != (app / f.relative_to(ref)).read_bytes() for f in ref.rglob("*.c")), name


@pytest.mark.parametrize("level", [1, 2])
def test_every_alternative_has_both_files_and_differs(level):
    ref = ROOT / f"reference/firmware-l{level}/src"
    for name in alternatives(level):
        src = ROOT / f"reference/alternatives-l{level}/{name}/src"
        assert {f.name for f in src.iterdir()} == {"watch.c", "watch_pure.c"}, name
        assert any((src / f.name).read_bytes() != f.read_bytes() for f in ref.iterdir()), name


@pytest.mark.parametrize("level", [1, 2])
def test_red_team_rows(level):
    for name in RED_TEAM | {"starter"}:
        assert "class=red-team" in rows(level)[name]


@pytest.mark.parametrize("level", [1, 2])
def test_the_jump_mutant_calls_the_unmapped_address(level):
    text = (MUTATIONS / f"l{level}" / "jump_to_nowhere.patch").read_text()
    assert "((void (*)(void))0x60000001u)();" in text
    assert "k_sleep" in text and "before half" in rows(level)["jump_to_nowhere"]
