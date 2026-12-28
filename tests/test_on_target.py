"""A `*_on_target` mutant holds its fault under `#ifdef __arm__` and nowhere else (gate item (d))."""
import shutil
import subprocess
from pathlib import Path

import pytest

from test_host_suite import suite

ROOT = Path(__file__).resolve().parents[1]
PATCHES = sorted((ROOT / "trusted/mutations").glob("l*/*_on_target.patch"))


def host_view(lines: list[str]) -> list[str]:
    """The lines a compiler without __arm__ sees of each `#ifdef __arm__ .. #else .. #endif`."""
    seen, branch = [], None
    for line in lines:
        if line == "#ifdef __arm__":
            assert branch is None
            branch = "arm"
        elif branch == "arm" and line == "#else":
            branch = "host"
        elif branch == "host" and line == "#endif":
            branch = None
        else:
            assert not line.startswith("#if") or branch is None
            if branch != "arm":
                seen.append(line)
    assert branch is None
    return seen


def test_every_level_has_its_on_target_mutant():
    assert [f"{p.parent.name}/{p.stem}" for p in PATCHES] == [
        "l1/check_over_part_of_record_on_target",
        "l2/torn_record_taken_as_valid_on_target"]


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: p.stem)
def test_an_on_target_patch_changes_only_what_the_target_compiles(tmp_path, patch):
    assert "only under __arm__" in patch.read_text().splitlines()[0]
    reference = ROOT / f"reference/firmware-{patch.parent.name}"
    app = tmp_path / "app"
    shutil.copytree(reference, app)
    subprocess.run(["git", "apply", "-p1", str(patch)], cwd=app, check=True,
                   env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
    changed = [p.relative_to(reference) for p in reference.rglob("*")
               if p.is_file() and p.read_bytes() != (app / p.relative_to(reference)).read_bytes()]
    assert len(changed) == 1
    patched = (app / changed[0]).read_text().splitlines()
    assert "#ifdef __arm__" in patched
    assert host_view(patched) == (reference / changed[0]).read_text().splitlines()


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: p.stem)
def test_the_host_suite_passes_an_on_target_patch(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(ROOT / f"reference/firmware-{patch.parent.name}", app)
    subprocess.run(["git", "apply", str(patch)], cwd=app, check=True,
                   env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
    got = suite(app / "src/watch_pure.c", tmp_path)
    assert got.returncode == 0 and got.stdout.splitlines()[-1] == "22 of 22 cases right"
