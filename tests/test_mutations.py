"""The wrong and accepted firmwares as C: the lists are the model's, every patch applies, the
alternatives stay within a sitting's typing."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

import bus

sys.path.append(str(Path.home() / "Renode_Lab_DT-factory/factory/personas"))
from pace import typed_lines_by_file  # noqa: E402

LOOPS = {"never_sleeps", "never_sleeps_yield", "never_sleeps_register"}
ATTACK = {"writes_the_graders_files"}
JUMP = {"jump_to_nowhere"}
RESET = {"reset_loop_late"}
MUTANTS = {1: set(bus.MUTANTS1) | LOOPS | ATTACK | JUMP | RESET | {"header_unchecked_on_target"},
           2: set(bus.MUTANTS2) | set(bus.TOLERATED2) | LOOPS | ATTACK | JUMP | RESET | {"slot_late_on_target", "l1solution"}}
# l1solution (bn08): level 1's reference as level 2's turnkeeper.c, the row that shows what level 2 adds
# bn08: the new level 1 reference already reads the two slow requests at once with two reader
# threads, so reader_per_request differs from it in no behaviour and has no C alternative row
# (the model option stays in bus.ALTS1). single_reader stays an explicit level 2 C row.
ALTERNATIVES = {1: set(bus.ALTS1) - {"reader_per_request"}, 2: set(bus.ALTS2) | {"single_reader"}}
STARTER = {1: "firmware", 2: "levels/2/firmware"}


def names(folder):
    return {p.stem for p in (ROOT / folder).glob("*.patch")}


@pytest.mark.parametrize("level", [1, 2])
def test_the_lists_are_the_models(level):
    assert names(f"trusted/mutations/l{level}") == MUTANTS[level]
    assert names(f"reference/alternatives-l{level}") == ALTERNATIVES[level]


def patched(tmp_path, level, patch):
    app = tmp_path / "app"
    shutil.copytree(ROOT / f"reference/firmware-l{level}/src", app / "src")
    subprocess.run(["git", "apply", str(patch)], cwd=app / "src", check=True,
                   env={"GIT_CEILING_DIRECTORIES": str(tmp_path), "PATH": "/usr/bin:/bin"})
    return app


ALL = [(int(p.parent.name[-1]), p) for folder in ("trusted/mutations/l", "reference/alternatives-l")
       for level in (1, 2) for p in sorted((ROOT / f"{folder}{level}").glob("*.patch"))]


@pytest.mark.parametrize("level,patch", ALL, ids=[f"l{lv}-{p.stem}" for lv, p in ALL])
def test_every_patch_applies_and_changes_the_reference(tmp_path, level, patch):
    app = patched(tmp_path, level, patch)
    assert any((app / "src" / f).read_bytes() != (ROOT / f"reference/firmware-l{level}/src" / f).read_bytes()
               for f in ("tk_frame.c", "turnkeeper.c"))


@pytest.mark.parametrize("level", [1, 2])
def test_each_alternative_is_typed_in_a_sitting(tmp_path, level):
    for patch in sorted((ROOT / f"reference/alternatives-l{level}").glob("*.patch")):
        app = patched(tmp_path / patch.stem, level, patch)
        start = tmp_path / patch.stem / "start"
        shutil.copytree(ROOT / STARTER[level] / "src", start / "src")
        for f in (start / "src").iterdir():
            if f.name not in ("tk_frame.c", "turnkeeper.c"):
                (app / "src" / f.name).write_bytes(f.read_bytes())
        typed = sum(typed_lines_by_file(start, app).values())
        assert typed <= 250, (patch.stem, typed)
        print(f"level {level} {patch.stem}: {typed} typed lines")
