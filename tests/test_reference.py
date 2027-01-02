"""The StreamGate references and starters (build step 3): clean reference sources, a level 2
starter that is a right level 1 program without the queue, typed-line counts, the pure functions on
the host."""
import re
import subprocess

import pytest
from test_host_designs import ROOT, build, draws, sample

import typed_lines

SOURCES = typed_lines.FILES
REF1 = ROOT / "reference" / "firmware-l1" / "src"
REF2 = ROOT / "reference" / "firmware-l2" / "src"
START1 = ROOT / "firmware" / "src"
START2 = ROOT / "levels" / "2" / "firmware" / "src"

SMOKE = (ROOT / "trusted/smoke/smoke/server.c").read_text(encoding="ascii")
# every macro the smoke's preprocessor asks about
SWITCHES = sorted({name for line in SMOKE.splitlines() if line.startswith(("#if", "#elif"))
                   for name in re.findall(r"\bSG_\w+", line)})
# conditions, the smoke's switches, printing, floating point, the heap, and an address or a port in
# digits where sg.h or the statement names it
FORBIDDEN = (r"#\s*(if|ifdef|ifndef|elif)\b", r"\b(float|double)\b", r"\bk_(malloc|calloc)\b",
             r"\b(malloc|calloc|free)\s*\(", r"\bprintk\b", r"\bk_busy_wait\b",
             r"\b(502|5000)\b", r"\b10\.0\.0\.\d", r"\b(" + "|".join(SWITCHES) + r")\b")
# a header's include guard is the one condition a clean file has
GUARD = re.compile(r"#ifndef (\w+_H)\n#define \1\n(.*)#endif\n", re.S)


def read(path):
    return path.read_text(encoding="ascii")


def test_tree_shape():
    for src in (REF1, REF2, START1, START2):
        for name in SOURCES:
            assert (src / name).is_file(), src / name
    assert read(ROOT / "levels" / "1" / "LEVEL").strip() == "1"
    assert read(ROOT / "levels" / "2" / "LEVEL").strip() == "2"
    assert '"$ROOT/reference" "$ROOT/levels"' in read(ROOT / "trusted" / "tools" / "stage.sh")
    assert "SG_RAW_BAD" in SWITCHES and "SG_NET_LATE_MS" in SWITCHES


@pytest.mark.parametrize("src", (REF1, REF2), ids=("l1", "l2"))
def test_reference_has_no_condition_switch_float_heap_or_port_digits(src):
    for name in SOURCES:
        text = GUARD.sub(r"\2", read(src / name))
        for pattern in FORBIDDEN:
            found = re.search(pattern, text)
            assert not found, (str((src / name).relative_to(ROOT)), found and found.group(0))


def test_level2_reference_keeps_the_level1_pure_files():
    for name in ("sg_pure.c", "sg_pure.h"):
        assert read(REF1 / name) == read(REF2 / name), name


def test_level2_starter_has_the_pure_functions_and_waits_for_its_clients():
    """Its server passes level 1 (flown, docs/REFERENCE.md) and has none of level 2's answers: it uses no queue,
    sends by waiting, reports no loss and knows no silence. Every TODO line is a comment of its own."""
    for name in ("sg_pure.c", "sg_pure.h"):
        assert read(START2 / name) == read(REF1 / name), name
    server = read(START2 / "server.c")
    code = re.sub(r"/\*.*?\*/", "", server, flags=re.S)
    assert "TODO" not in code and server.count("TODO(level 2)") == 4
    assert not re.search(r"\bsg_queue|SG_LOST|SG_SILENT|k_uptime_get", code)
    assert re.search(r"zsock_send\(c->fd, [^;]*, 0\);", code)


@pytest.mark.parametrize("level,starter,reference", [(1, START1, REF1), (2, START2, REF2)],
                         ids=["l1", "l2"])
def test_typed_lines_are_a_level_and_under_the_cap(level, starter, reference):
    per, total = typed_lines.counts(starter, reference)
    assert per["server.c"] >= 60  # SPEC section 1: a level below 60 would start from stubs
    assert total <= 250, (level, total)


@pytest.mark.parametrize("reference", (REF1, REF2), ids=["l1", "l2"])
def test_reference_pure_passes_sample_suite(reference):
    result = sample(str(reference / "sg_pure.c"), "-Wextra", "-Werror")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "24 passed, 0 failed" in result.stdout


@pytest.mark.parametrize("level,reference", [(1, REF1), (2, REF2)], ids=["l1", "l2"])
def test_reference_pure_passes_twenty_draws_of_the_host_suite(tmp_path, level, reference):
    work = build(tmp_path, reference / "sg_pure.c")
    assert [bad for bad in draws(work, level) if bad] == []
