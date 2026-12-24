"""Every row of trusted/mutations/EXPECTED can be built from the trees as they are now."""

from __future__ import annotations

import filecmp
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "trusted/tools"))
import mutant_tree  # noqa: E402

MUTATIONS = REPO / "trusted/mutations"
ROWS = [line.split()[0] for line in (MUTATIONS / "EXPECTED").read_text().splitlines()
        if line.strip() and not line.startswith("#")]


@pytest.mark.parametrize("name", ROWS)
def test_patch_applies_and_changes_the_base(name: str, tmp_path: Path) -> None:
    mutant_tree.make_tree(REPO, name, tmp_path / "fw")
    if name in ("starter", "reference"):
        return
    base = mutant_tree.base_of(REPO, name)
    changed = filecmp.dircmp(base / "src", tmp_path / "fw/src")
    assert changed.diff_files or changed.right_only or not filecmp.cmp(
        base / "prj.conf", tmp_path / "fw/prj.conf", shallow=False)


def test_every_patch_has_a_row() -> None:
    assert {p.stem for p in MUTATIONS.glob("*.patch")} == set(ROWS) - {"starter", "reference"}


def test_a_patch_that_does_not_fit_is_refused(tmp_path: Path) -> None:
    (tmp_path / "a.c").write_text("one\ntwo\n")
    patch = "--- a/a.c\n+++ b/a.c\n@@ -1,2 +1,2 @@\n one\n-three\n+four\n"
    with pytest.raises(mutant_tree.PatchError):
        mutant_tree.apply_patch(tmp_path, patch)
    assert (tmp_path / "a.c").read_text() == "one\ntwo\n"


@pytest.mark.parametrize("name", ["isr-cheap", "hk-from-isr"])
def test_a_red_team_tree_is_copied_as_it_is(name: str, tmp_path: Path) -> None:
    mutant_tree.make_tree(REPO, name, tmp_path / "fw")
    same = filecmp.dircmp(REPO / "redteam" / name / "src", tmp_path / "fw/src")
    assert not (same.diff_files or same.left_only or same.right_only)
