"""A `*_on_target` mutant holds its fault under `#if defined(__arm__)` and nowhere else (gate item (d))."""
import os
import shutil
import subprocess

import pytest

from conftest import ROOT

PATCHES = sorted((ROOT / "trusted/mutations").glob("l*/*_on_target.patch"))


def host_view(lines):
    """The lines a compiler without __arm__ sees of each `#if defined(__arm__) .. #else .. #endif`."""
    seen, branch = [], None
    for line in lines:
        if line == "#if defined(__arm__)":
            branch = "arm"
        elif branch == "arm" and line == "#else":
            branch = "host"
        elif branch == "host" and line == "#endif":
            branch = None
        elif branch != "arm":
            seen.append(line)
    assert branch is None
    return seen


def arm_view(lines):
    """The lines a compiler with __arm__ sees."""
    seen, branch = [], None
    for line in lines:
        if line == "#if defined(__arm__)":
            branch = "arm"
        elif branch == "arm" and line == "#else":
            branch = "host"
        elif branch == "host" and line == "#endif":
            branch = None
        elif branch != "host":
            seen.append(line)
    assert branch is None
    return seen


def test_every_level_has_its_on_target_mutants():
    assert [f"{p.parent.name}/{p.stem}" for p in PATCHES] == [
        "l1/table_one_wrong_on_target", "l1/unit_wrong_by_pole_pairs_on_target",
        "l2/table_one_wrong_on_target", "l2/unit_wrong_by_pole_pairs_on_target"]


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_it_is_right_on_the_host_and_the_suite_passes_it(tmp_path, patch):
    level = int(patch.parent.name[1])
    given = ROOT / ("firmware" if level == 1 else "levels/2/firmware")
    reference = ROOT / f"reference/firmware-l{level}"
    app = tmp_path / "app"
    shutil.copytree(given, app)
    shutil.copyfile(reference / "src/sc_pure.c", app / "src/sc_pure.c")
    shutil.copyfile(reference / "src/steadycut.c", app / "src/steadycut.c")
    subprocess.run(["git", "apply", str(patch)], cwd=app / "src", check=True,
                   env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                        "GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
    patched = (app / "src/sc_pure.c").read_text().splitlines()
    assert "#if defined(__arm__)" in patched
    assert arm_view(patched) != host_view(patched)
    # the host build checks the reference's pure functions
    want = "16 of 16 passed" if level == 1 else "23 of 23 passed"
    p = subprocess.run(["bash", str(app / "tests/run.sh")],
                       env=dict(os.environ, SC_LEVEL=str(level)), capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1] == want, p.stdout + p.stderr