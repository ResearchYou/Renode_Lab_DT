"""Starter trees and starter patches agree; every variant patch applies to its reference."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUT = ROOT / "trusted" / "mutations"
APPLY = ROOT / "trusted" / "tools" / "apply_patch.py"


def _apply(name: str, level: int, tmp_path: Path) -> Path:
    tree = tmp_path / name
    shutil.copytree(ROOT / "reference" / f"firmware-l{level}", tree)
    done = subprocess.run([sys.executable, str(APPLY), str(MUT / f"{name}.patch"), str(tree)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr + done.stdout
    return tree


def _tree_files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_starter_patches_rebuild_the_starter_trees(tmp_path):
    for name, level, starter in (("starter_l1", 1, ROOT / "firmware"),
                                 ("starter_l2", 2, ROOT / "levels/2/firmware")):
        built = _apply(name, level, tmp_path)
        assert _tree_files(built) == _tree_files(starter), name


def test_all_twelve_variant_patches_apply(tmp_path):
    patches = sorted(MUT.glob("*.patch"))
    assert len(patches) == 12
    for patch in patches:
        level = int(patch.read_text(encoding="utf-8").splitlines()[0].split()[1])
        assert level in (1, 2), patch.name
        tree = _apply(patch.stem, level, tmp_path)
        assert (tree / "src/tm24.c").is_file()

def _host_suite(tree: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(tree / "tests" / "run.sh")], capture_output=True, text=True)


def test_host_suite_passes_on_the_references_and_fails_on_the_starters():
    for level in (1, 2):
        done = _host_suite(ROOT / "reference" / f"firmware-l{level}")
        assert done.returncode == 0, done.stdout + done.stderr
    for starter in (ROOT / "firmware", ROOT / "levels/2/firmware"):
        done = _host_suite(starter)
        # a failed check, not a compile error
        assert done.returncode == 1 and "failure(s)" in done.stdout, done.stdout + done.stderr
