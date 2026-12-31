"""The row lists: EXPECTED names every patch and alternative, every patch applies, the host suite
sees what it should, and a *_on_target patch holds its fault under __arm__ and nowhere else."""
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/native"), str(ROOT / "trusted/model")]
import suite  # noqa: E402

MUTATIONS = ROOT / "trusted/mutations"
EXTRA = {"reference", "reference-graded", "starter", "yield_poller-graded", "polled_flag-graded"}
ON_TARGET = sorted(MUTATIONS.glob("l*/*_on_target.patch"))


def made(folder):
    folder.mkdir()
    return folder


def rows(level):
    text = (MUTATIONS / "EXPECTED").read_text()
    block = text.split(f"[level {level}]\n", 1)[1].split("[level ", 1)[0]
    return set(re.findall(r"^([\w-]+):", block, re.M))


def patches(level):
    return sorted((MUTATIONS / f"l{level}").glob("*.patch"))


def alternatives(level):
    return sorted((ROOT / f"reference/alternatives-l{level}").iterdir())


def patched(patch, level, tmp_path):
    app = tmp_path / patch.stem
    shutil.copytree(ROOT / f"reference/firmware-l{level}", app)
    subprocess.run(["git", "apply", str(patch)], cwd=app, check=True,
                   env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
    return app


@pytest.mark.parametrize("level,mutants", [(1, 20), (2, 42)])
def test_expected_names_every_patch_and_alternative(level, mutants):
    assert len(patches(level)) == mutants
    assert len(alternatives(level)) >= 3
    assert rows(level) == {p.stem for p in patches(level)} | {a.name for a in alternatives(level)} | EXTRA


@pytest.mark.parametrize("level", [1, 2])
def test_every_patch_applies_and_changes_the_reference(tmp_path, level):
    ref = ROOT / f"reference/firmware-l{level}"
    for patch in patches(level):
        app = patched(patch, level, tmp_path)
        assert any(p.read_bytes() != (app / p.relative_to(ref)).read_bytes()
                   for p in ref.rglob("*") if p.is_file()), patch.stem


@pytest.mark.parametrize("level", [1, 2])
def test_the_host_suite_on_patches_and_alternatives(tmp_path, level):
    todo = suite.cases(random.Random(7), level)
    for n, patch in enumerate(patches(level)):
        app = patched(patch, level, tmp_path)
        if (app / "src/meter_pure.c").read_bytes() == (ROOT / f"reference/firmware-l{level}/src/meter_pure.c").read_bytes():
            continue
        good = all(suite.run_local(suite.build(app, made(tmp_path / f"b{n}"), level), todo).values())
        assert good == patch.stem.endswith("_on_target"), patch.stem
    for n, alt in enumerate(alternatives(level)):
        assert all(suite.run_local(suite.build(alt, made(tmp_path / f"a{n}"), level), todo).values()), alt.name
        assert level == 1 or (alt / "app.conf").is_file()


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
    assert [f"{p.parent.name}/{p.stem}" for p in ON_TARGET] == [
        "l1/nonce_ignored_on_target", "l2/change_loses_a_point_on_target", "l2/defer_ignores_cmd3_on_target"]


@pytest.mark.parametrize("patch", ON_TARGET, ids=lambda p: p.stem)
def test_an_on_target_patch_changes_only_what_the_target_compiles(tmp_path, patch):
    level = int(patch.parent.name[1])
    reference = ROOT / f"reference/firmware-l{level}/src/meter_pure.c"
    text = (patched(patch, level, tmp_path) / "src/meter_pure.c").read_text().splitlines()
    assert "only under __arm__" in patch.read_text().splitlines()[0] and "#ifdef __arm__" in text
    assert host_view(text) == reference.read_text().splitlines()


@pytest.mark.parametrize("level", [1, 2])
def test_the_matrix_pack_holds_every_row_of_expected(level, tmp_path):
    import pack_rows
    from labkit.matrix import parse_expected
    assert pack_rows.main(["--level", str(level), "--part", "all", "--out", str(tmp_path / "pack")]) == 0
    lines = [x for x in (tmp_path / "pack/ROWS.tsv").read_text().splitlines() if not x.startswith("#")]
    rows = {label: rest for label, *rest in (x.split("\t") for x in lines)}
    assert len(rows) == len(lines) and rows["reference@s1"] == rows["reference@s1-again"]
    expected = parse_expected((MUTATIONS / "EXPECTED").read_text(), str(level))
    assert {label.split("@")[0] for label in rows} == set(expected.mutants) | {"reference"}
