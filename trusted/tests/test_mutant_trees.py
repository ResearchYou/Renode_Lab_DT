"""Every row of trusted/mutations/EXPECTED can be built from the trees as they are now."""

from __future__ import annotations

import filecmp
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "trusted/tools"))
import matrix_rows  # noqa: E402
import mutant_tree  # noqa: E402

MUTATIONS = REPO / "trusted/mutations"
ROWS = list(matrix_rows.parse_expected((MUTATIONS / "EXPECTED").read_text()))
WHOLE = {"starter", "reference"} | {p.parent.name for d in ("redteam", "accepted") for p in (REPO / d).glob("*/prj.conf")}


@pytest.mark.parametrize("name", ROWS)
def test_patch_applies_and_changes_the_base(name: str, tmp_path: Path) -> None:
    mutant_tree.make_tree(REPO, name, tmp_path / "fw")
    if name in WHOLE:
        return
    base = mutant_tree.base_of(REPO, name)
    changed = filecmp.dircmp(base / "src", tmp_path / "fw/src")
    assert changed.diff_files or changed.right_only or not filecmp.cmp(
        base / "prj.conf", tmp_path / "fw/prj.conf", shallow=False)


@pytest.mark.parametrize("patch", sorted(MUTATIONS.glob("*.patch")), ids=lambda p: p.stem)
def test_git_applies_it_to_the_same_tree(patch: Path, tmp_path: Path) -> None:
    """`labkit.matrix prepare` builds the cluster packs with git, the matrix with mutant_tree.py."""
    ours, gits = tmp_path / "ours", tmp_path / "git"
    mutant_tree.make_tree(REPO, patch.stem, ours)
    mutant_tree.make_tree(REPO, "starter" if mutant_tree.base_of(REPO, patch.stem) == REPO / "firmware"
                          else "reference", gits)
    done = subprocess.run(["git", "apply", "-p1", str(patch)], cwd=gits, capture_output=True, text=True,
                          env={**os.environ, "GIT_CEILING_DIRECTORIES": str(tmp_path)})
    assert done.returncode == 0, done.stderr
    files = sorted(p.relative_to(ours) for p in ours.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(gits) for p in gits.rglob("*") if p.is_file())
    assert all((ours / f).read_bytes() == (gits / f).read_bytes() for f in files)


def test_every_patch_and_every_whole_tree_has_a_row() -> None:
    assert {p.stem for p in MUTATIONS.glob("*.patch")} | WHOLE == set(ROWS)


def test_a_patch_that_does_not_fit_is_refused(tmp_path: Path) -> None:
    (tmp_path / "a.c").write_text("one\ntwo\n")
    patch = "--- a/a.c\n+++ b/a.c\n@@ -1,2 +1,2 @@\n one\n-three\n+four\n"
    with pytest.raises(mutant_tree.PatchError):
        mutant_tree.apply_patch(tmp_path, patch)
    assert (tmp_path / "a.c").read_text() == "one\ntwo\n"


@pytest.mark.parametrize("name", ["accepted/isr-cheap", "redteam/hk-from-isr"])
def test_a_whole_tree_is_copied_as_it_is(name: str, tmp_path: Path) -> None:
    mutant_tree.make_tree(REPO, Path(name).name, tmp_path / "fw")
    same = filecmp.dircmp(REPO / name / "src", tmp_path / "fw/src")
    assert not (same.diff_files or same.left_only or same.right_only)
