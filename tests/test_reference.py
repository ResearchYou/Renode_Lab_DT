"""The RailLock references and starters (build step 3): clean reference sources, the level 2
starter is the level 1 reference plus TODO(level 2) lines, typed-line counts, the pure functions on
the host."""
import re
import subprocess
import sys

import pytest
from test_host_designs import ROOT, build, draws

sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import typed_lines  # noqa: E402

SOURCES = typed_lines.FILES
REF1 = ROOT / "reference" / "firmware-l1" / "src"
REF2 = ROOT / "reference" / "firmware-l2" / "src"
START1 = ROOT / "firmware" / "src"
START2 = ROOT / "levels" / "2" / "firmware" / "src"

# the preprocessor's conditions, the smoke's switches and instruments, floating point, the bench's
# registers and a 32-bit address
FORBIDDEN = (r"#\s*(if|ifdef|ifndef|elif)\b", r"\b(float|double)\b", r"\bprintk\b", r"\bk_busy_wait\b",
             r"\bsys_(read|write)32\b", r"\b0x[0-9a-fA-F]{8}\b",
             r"\bRL_(LEVEL|LOOK95|PHASE_US|GREEN_BEFORE_DET|NO_POINT_STOP|NO_ROUTE_LOCK|"
             r"IGNORES_OCCUPIED|NO_POINT_TIMEOUT|NO_DEBOUNCE|RELEASE_WITHOUT_NEXT|"
             r"RELEASE_WHOLE_L2|CANCEL_IMMEDIATE|GREEN_ON_POINT_LOSS|STATED_TIMES|ANSWER_LAST|"
             r"REBOOT)\b")
# a header's include guard is the one condition a clean file has
GUARD = re.compile(r"#ifndef (\w+_H)\n#define \1\n(.*)#endif\n", re.S)
TODO_LINE = re.compile(r"\s*/\* TODO\(level 2\)[^*]*\*/")


def read(path):
    return path.read_text(encoding="ascii")


def test_tree_shape():
    for src in (REF1, REF2, START1, START2):
        for name in SOURCES:
            assert (src / name).is_file(), src / name
    assert read(ROOT / "levels" / "1" / "LEVEL").strip() == "1"
    assert read(ROOT / "levels" / "2" / "LEVEL").strip() == "2"
    assert '"$ROOT/reference" "$ROOT/levels"' in read(ROOT / "trusted" / "tools" / "stage.sh")


@pytest.mark.parametrize("src", (REF1, REF2), ids=("l1", "l2"))
def test_reference_has_no_condition_switch_float_or_register_address(src):
    for name in SOURCES:
        text = GUARD.sub(r"\2", read(src / name))
        for pattern in FORBIDDEN:
            found = re.search(pattern, text)
            assert not found, (str((src / name).relative_to(ROOT)), found and found.group(0))


def test_level2_reference_keeps_the_level1_pure_files():
    for name in ("rl_pure.c", "rl_pure.h"):
        assert read(REF1 / name) == read(REF2 / name), name


def test_level2_starter_is_level1_reference_apart_from_todo_lines():
    for name in SOURCES:
        ref = read(REF1 / name).splitlines(keepends=True)
        starter = read(START2 / name).splitlines(keepends=True)
        todos = [line for line in starter if "TODO(level 2)" in line]
        assert bool(todos) == (name == "raillock.c"), name  # the pure functions are done
        for line in todos:
            assert TODO_LINE.fullmatch(line.rstrip("\n")), (name, line)
        assert "".join(x for x in starter if x not in todos) == "".join(ref), name


@pytest.mark.parametrize("level,starter,reference", [(1, START1, REF1), (2, START2, REF2)],
                         ids=["l1", "l2"])
def test_typed_lines_under_cap(level, starter, reference):
    per, total = typed_lines.counts(starter, reference)
    print(f"level {level}: {per} total {total}")
    assert per["raillock.c"] > 0
    assert total <= 250, (level, total)


@pytest.mark.parametrize("reference", (REF1, REF2), ids=["l1", "l2"])
def test_reference_pure_passes_sample_suite(reference):
    result = subprocess.run(["bash", str(ROOT / "firmware" / "tests" / "run.sh"),
                             str(reference / "rl_pure.c"), "-Wextra", "-Werror"],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert " 0 failed" in result.stdout


@pytest.mark.parametrize("level,reference", [(1, REF1), (2, REF2)], ids=["l1", "l2"])
def test_reference_pure_passes_twenty_draws_of_the_host_suite(tmp_path, level, reference):
    build(tmp_path, reference / "rl_pure.c")
    assert [bad for bad in draws(tmp_path, level) if bad] == []
