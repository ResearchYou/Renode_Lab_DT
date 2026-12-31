"""The CargoLog references and starters (build step 3): clean reference sources, level 2 starter
= level 1 reference plus TODO(level 2), typed-line counts, the pure functions on the host."""
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model"),
                str(ROOT / "trusted/native"), str(KIT)]

import suite  # noqa: E402
import typed_lines  # noqa: E402
from labkit import hostjudge  # noqa: E402

SOURCES = ("cl_pure.c", "cl_flash.c", "cl_flash.h", "cl_ftl.c")
REF1 = ROOT / "reference" / "firmware-l1" / "src"
REF2 = ROOT / "reference" / "firmware-l2" / "src"
START1 = ROOT / "firmware" / "src"
START2 = ROOT / "levels" / "2" / "firmware" / "src"
DRAWS = 20

# the preprocessor, the smoke's switches and instruments, the bench's names, and a 32-bit address
FORBIDDEN = (r"#\s*(if|ifdef|ifndef|elif)\b", r"\bswitch\b", r"\bSMOKE\b",
             r"\bprintk\b", r"\bk_busy_wait\b", r"\bsys_(read|write)32\b", r"\bNVIC_\w+",
             r"\bcl_flash_reset_next\b",
             r"\bCL_(LEVEL|RESUMES_OPEN_SECTOR|BITWISE|MEASURE|PROBE|NO_CORRECT|ANSWERS_EARLY|"
             r"MAP_NOT_REBUILT|IGNORES_MARKS|ALL_IN_RAM|COPY_IN_PROCESSOR_FLASH|"
             r"COPY_IN_UPPER_RAM|HANGS_AFTER_A_CUT|RESETS_IN_A_WRITE|IGNORES_FAIL_BIT|"
             r"RETIRED_IN_RAM_ONLY|NO_COLLECTION|ERASES_VICTIM_BEFORE_COPYING|"
             r"JUNK_SECTOR_TAKEN_AS_ERASED|DAMAGED_RETURNS_DATA|WAITS_THE_DATASHEET_MAXIMUM)\b")
REGISTER_ADDRESS = r"\b0x[0-9a-fA-F]{8}\b"
TODO_LINE = re.compile(r"\s*/\* TODO\(level 2\)[^*]*\*/")


class NoBox:
    """hostjudge's sandbox without the sandbox: for a test, never for a verdict."""

    def __init__(self, work):
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        self.procs.append(subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env, **streams))
        return self.procs[-1]

    def kill(self, **_):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def read(path):
    return path.read_text(encoding="ascii")


def test_tree_shape():
    for src in (REF1, REF2, START1, START2):
        for name in SOURCES:
            assert (src / name).is_file(), src / name
    assert read(ROOT / "levels" / "1" / "LEVEL").strip() == "1"
    assert read(ROOT / "levels" / "2" / "LEVEL").strip() == "2"
    stage = read(ROOT / "trusted" / "tools" / "stage.sh")
    assert '"$ROOT/reference" "$ROOT/levels"' in stage


def test_reference_has_no_switch_no_instrument_and_no_register_address():
    for src in (REF1, REF2):
        for name in SOURCES:
            text = read(src / name)
            for pattern in FORBIDDEN:
                found = re.search(pattern, text)
                assert not found, (str((src / name).relative_to(ROOT)), found and found.group(0))
            if name in ("cl_flash.c", "cl_ftl.c"):
                found = re.search(REGISTER_ADDRESS, text)
                assert not found, (str((src / name).relative_to(ROOT)), found and found.group(0))


def test_level2_reference_keeps_the_level1_files_where_nothing_changes():
    for name in ("cl_pure.c", "cl_flash.c", "cl_flash.h"):
        assert read(REF1 / name) == read(REF2 / name), name


def test_level2_starter_is_level1_reference_apart_from_todo_lines():
    for name in SOURCES:
        ref = read(REF1 / name).splitlines(keepends=True)
        starter = read(START2 / name).splitlines(keepends=True)
        todos = [line for line in starter if "TODO(level 2)" in line]
        assert bool(todos) == (name == "cl_ftl.c"), name  # the other three are done
        for line in todos:
            assert TODO_LINE.fullmatch(line.rstrip("\n")), (name, line)
        assert "".join(x for x in starter if x not in todos) == "".join(ref), name


@pytest.mark.parametrize("level,starter,reference", [(1, START1, REF1), (2, START2, REF2)],
                         ids=["l1", "l2"])
def test_typed_lines_under_cap(level, starter, reference):
    per, total = typed_lines.counts(starter, reference)
    print(f"level {level}: {per} total {total}")
    assert per["cl_ftl.c"] > 0
    assert total <= 250, (level, total)


@pytest.mark.parametrize("level,reference", [(1, REF1), (2, REF2)], ids=["l1", "l2"])
def test_reference_pure_passes_sample_suite(level, reference):
    result = subprocess.run(["bash", str(ROOT / "firmware" / "tests" / "run.sh"),
                             str(reference / "cl_pure.c"), "-Wextra", "-Werror"],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert " 0 failed" in result.stdout


@pytest.mark.parametrize("level,reference", [(1, REF1), (2, REF2)], ids=["l1", "l2"])
def test_reference_pure_passes_the_drawn_host_suite(tmp_path, level, reference):
    build = subprocess.run(
        ["cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
         f"-I{ROOT / 'firmware' / 'include'}", f"-I{KIT / 'labkit' / 'native'}",
         "-o", str(tmp_path / "producer"), str(ROOT / "trusted" / "native" / "driver.c"),
         str(reference / "cl_pure.c")], capture_output=True, text=True, check=False)
    assert build.returncode == 0, build.stdout + build.stderr
    for draw in range(DRAWS):
        verdict = hostjudge.judge(NoBox(tmp_path),
                                  suite.cases(random.Random(31000 + draw), level))
        assert verdict.ok, (draw, [f"{r.id}: {r.detail}" for r in verdict.failed[:5]])
