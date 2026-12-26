"""The host suite: the cable asymmetry getter is defined on the host, and a crash is named."""

import shutil
from pathlib import Path

import local_suite
import pytest

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = {1: ROOT / "reference/firmware-l1", 2: ROOT / "reference/firmware-l2"}


def patched(tmp_path, level, edit):
    tree = tmp_path / f"l{level}"
    shutil.copytree(REFERENCE[level], tree)
    edit(tree)
    return tree


@pytest.mark.parametrize("level", [1, 2])
def test_calling_gc_cable_asymmetry_ns_from_exchange_offset_is_defined_on_the_host(level, tmp_path):
    """The level 1 statement says the cable is symmetric; the host build returns 0, not a segfault."""

    def edit(tree):
        path = tree / "src/exchange.c"
        text = path.read_text()
        old = "\tint64_t delay = (s->ms_ns + s->sm_ns) / 2;\n\n\treturn s->ms_ns - delay;\n"
        new = ("\tint64_t asymmetry = gc_cable_asymmetry_ns();\n"
               "\tint64_t delay = (s->ms_ns + s->sm_ns) / 2;\n\n"
               "\treturn s->ms_ns - delay - asymmetry;\n")
        assert old in text
        path.write_text(text.replace(old, new))

    assert local_suite.failures(patched(tmp_path, level, edit), level) == []


def test_the_host_asymmetry_returns_what_the_filter_case_sets(tmp_path):
    """Level 2's filter cases set the asymmetry; a filter that reads the getter passes the suite."""

    def edit(tree):
        path = tree / "src/filter.c"
        text = path.read_text()
        assert "- asymmetry_ns" in text
        path.write_text(text.replace("- asymmetry_ns", "- gc_cable_asymmetry_ns()"))

    assert local_suite.failures(patched(tmp_path, 2, edit), 2) == []


def test_a_crashing_host_function_names_the_case_and_the_signal(tmp_path):
    def edit(tree):
        path = tree / "src/exchange.c"
        text = path.read_text()
        old = "\tint64_t delay = (s->ms_ns + s->sm_ns) / 2;\n\n\treturn s->ms_ns - delay;\n"
        new = ("\tint64_t delay = (s->ms_ns + s->sm_ns) / 2;\n"
               "\tvolatile int *bad = (volatile int *)0;\n\n"
               "\treturn s->ms_ns - delay + *bad;\n")
        assert old in text
        path.write_text(text.replace(old, new))

    failures = local_suite.failures(patched(tmp_path, 1, edit), 1)
    line = next(f for f in failures if f.startswith("offset-ahead:"))
    assert "offset-ahead" in line and "signal 11" in line and "SIGSEGV" in line and "expected" in line

def test_every_host_failure_line_carries_expected_and_got():
    import re

    for level, tree in ((1, ROOT / "firmware"), (2, ROOT / "levels/2/firmware")):
        failures = local_suite.failures(tree, level, seed=1)
        assert failures
        for line in failures:
            assert re.match(r"^[^:]+: expected .+, got .+$", line), line
        if level == 1:
            line = next(f for f in failures if f.startswith("exchange-3-follow-up:"))
            assert "expected 1, 0, 0, 0, got 0, 0, 0, 0" in line, line
        else:
            line = next(f for f in failures if f.startswith("filter-00:"))
            assert "expected usable=0 or offset " in line and "within 300 ns" in line, line
            assert line.endswith("got 1, 3281"), line
