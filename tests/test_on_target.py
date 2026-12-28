"""A `*_on_target` mutant holds its fault under `#ifdef __arm__` and nowhere else (gate item (d))."""
import shutil
import subprocess

import pytest

from conftest import ROOT

PATCHES = sorted((ROOT / "trusted/mutations").glob("l*/*_on_target.patch"))


def host_view(lines):
    """The lines a compiler without __arm__ sees of each `#ifdef __arm__ .. #else .. #endif`."""
    seen, branch = [], None
    for line in lines:
        if line == "#ifdef __arm__":
            branch = "arm"
        elif branch == "arm" and line == "#else":
            branch = "host"
        elif branch == "host" and line == "#endif":
            branch = None
        elif branch != "arm":
            seen.append(line)
    assert branch is None
    return seen


def test_every_level_has_its_on_target_mutant():
    assert [f"{p.parent.name}/{p.stem}" for p in PATCHES] == [
        "l1/header_unchecked_on_target", "l2/slot_late_on_target"]


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: p.stem)
def test_it_is_right_on_the_host_and_the_suite_passes_it(tmp_path, patch):
    import random
    import suite
    level = int(patch.parent.name[1])
    reference = ROOT / f"reference/firmware-l{level}"
    app = tmp_path / "app"
    shutil.copytree(reference, app)
    subprocess.run(["git", "apply", str(patch)], cwd=app / "src", check=True,
                   env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
    patched = (app / "src/tk_frame.c").read_text().splitlines()
    assert "#ifdef __arm__" in patched
    assert host_view(patched) == (reference / "src/tk_frame.c").read_text().splitlines()
    shutil.copytree(ROOT / ("firmware" if level == 1 else "levels/2/firmware") / "include", app / "include")
    shutil.copytree(ROOT / "firmware/tests", app / "tests")
    build = tmp_path / "build"
    build.mkdir()
    got = suite.run_local(suite.build(app, build, level), suite.cases(random.Random(level), level))
    assert [name for name, ok in got.items() if not ok] == []
