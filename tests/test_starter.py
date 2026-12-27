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
    # level 1: 39 (CRC and compensation, no FIFO times); level 2: 21 (the FIFO times alone)
    for starter, failures in ((ROOT / "firmware", 39), (ROOT / "levels/2/firmware", 21)):
        done = _host_suite(starter)
        # a failed check, not a compile error
        assert done.returncode == 1, done.stdout + done.stderr
        assert done.stdout.splitlines()[-1] == f"{failures} failure(s)", done.stdout


def test_the_level_1_quick_check_does_not_ask_for_level_2_work(tmp_path):
    """A correct level 1 driver that leaves tm24_fifo_times empty passes the level 1 tests."""
    tree = tmp_path / "l1"
    shutil.copytree(ROOT / "reference" / "firmware-l1", tree)
    source = (tree / "src/tm24.c").read_text(encoding="utf-8")
    start = source.index("void tm24_fifo_times(")
    end = source.index("static int read_reg(")
    empty = ("void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16])\n"
             "{\n\t(void)t_wm_ms;\n\t(void)n_samples;\n\t(void)out_ms;\n}\n\n")
    (tree / "src/tm24.c").write_text(source[:start] + empty + source[end:], encoding="utf-8")
    done = _host_suite(tree)
    assert done.returncode == 0, done.stdout + done.stderr
