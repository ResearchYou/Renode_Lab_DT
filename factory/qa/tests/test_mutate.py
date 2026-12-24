import shutil
import subprocess

import mutate
import pytest
from mutate import EQUIVALENT, KILLED, OPERATORS, STILLBORN, SURVIVED, Suite, generate

needs_cc = pytest.mark.skipif(not (shutil.which("cc") and shutil.which("gcov")), reason="needs cc and gcov")

SOURCE = """#include "mod.h"
#define LIMIT 10
/* a < b in a comment */
int clamp(int v)
{
    if (v > LIMIT) {
        v = LIMIT;
    }
    return v;
}
int never(int v)
{
    return v + 1;
}
"""
TEST = """#include <stdio.h>
#include "mod.h"
int main(void) { int fail = clamp(50) != 10 || clamp(3) != 3;
  printf("SUMMARY fail=%d\\n", fail); return fail; }
"""


@pytest.fixture
def scenario(tmp_path):
    for name, text in {"src/mod.c": SOURCE, "src/mod.h": "int clamp(int v);\nint never(int v);\n", "test_mod.c": TEST}.items():
        path = tmp_path / "tree" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return Suite("src", ("mod.c",), ("test_mod.c",), ("src",), ("mod.c",)), tmp_path / "tree"


def test_generate_skips_comments_and_names_are_unique():
    mutants = generate("mod.c", SOURCE, set(OPERATORS))
    assert not [m for m in mutants if m.line == 3]
    assert len({m.name for m in mutants}) == len(mutants)
    assert {m.function for m in mutants if m.line == 6} == {"clamp"}
    assert {(m.before, m.after) for m in mutants if m.line == 2} == {("10", "11"), ("10", "9")}
    negated = next(m for m in mutants if m.operator == "neg")
    assert negated.text.strip() == "if (!(v > LIMIT)) {"


@pytest.mark.parametrize("line,operator,after", [
    ("a = b && c;", "lcr", "a = b || c;"), ("a = b->c;", "ror", None), ("a = b << 2;", "ror", None),
    ("a = b <= 2;", "ror", "a = b < 2;"), ("a = *p + 2;", "aor", "a = *p - 2;"), ("return false;", "ret", "return true;"),
    ("int a = 1;", "sdl", None), ("poke(a);", "sdl", ";"), ('log("a < b");', "ror", None),
])
def test_operators(line, operator, after):
    got = [m.text for m in generate("x.c", f"void f(void)\n{{\n{line}\n}}\n", {operator})]
    assert got == ([] if after is None else [after])


def test_float_constants_move_by_a_tenth():
    assert mutate.constants("2.0", "f") == ("1.8f", "2.2f")
    assert mutate.constants("0", "") == ("1",)
    assert mutate.constants("0xff", "U") == ("0x100U",)


@needs_cc
def test_the_four_outcomes(scenario):
    suite, tree = scenario
    by = {(m.line, m.operator, m.after): m for m in mutate.run(suite, tree, set(OPERATORS), jobs=2)}
    # v >= LIMIT clamps 10 to 10: the same function, though -O2 may or may not see it
    assert by[6, "ror", ">="].outcome in (EQUIVALENT, SURVIVED)
    assert by[6, "neg", "if (!("].outcome == KILLED
    assert by[2, "crp", "11"].outcome == KILLED
    untested = by[13, "aor", "-"]
    assert untested.outcome == SURVIVED and not untested.covered
    assert by[6, "neg", "if (!("].covered


@needs_cc
def test_a_mutant_that_does_not_compile_is_stillborn(scenario, tmp_path):
    suite, tree = scenario
    bench = mutate.Bench(suite, tree, tmp_path)
    bad = mutate.Mutant("mod.c", 9, 0, "sdl", "", "", "    return v +;")
    bench.judge(bad, {})
    same = mutate.Mutant("mod.c", 9, 0, "sdl", "", "", "    return (v);")
    bench.judge(same, {})
    assert (bad.outcome, same.outcome) == (STILLBORN, EQUIVALENT)


@needs_cc
def test_a_reference_that_fails_its_suite_is_refused(scenario):
    suite, tree = scenario
    (tree / "src/mod.c").write_text(SOURCE.replace("LIMIT 10", "LIMIT 12"))
    with pytest.raises(RuntimeError, match="does not pass its own host suite"):
        mutate.run(suite, tree, {"ror"})


@needs_cc
def test_survivor_patches_apply(scenario, tmp_path):
    suite, tree = scenario
    mutant = next(m for m in mutate.run(suite, tree, {"aor"}) if m.outcome == SURVIVED)
    text = mutate.patch_text(tree, suite, mutant)
    subprocess.run(["patch", "-p1", "-s"], input=text, text=True, cwd=tree, check=True)
    assert "return v - 1;" in (tree / "src/mod.c").read_text()


def test_patched_lines(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p/a.patch").write_text("--- a/src/mod.c\n+++ b/src/mod.c\n@@ -5,3 +5,3 @@\n {\n-old\n+new\n }\n")
    assert mutate.patched_lines(tmp_path, Suite("src", (), (), (), (), patches="p"))["mod.c"] >= {6}
