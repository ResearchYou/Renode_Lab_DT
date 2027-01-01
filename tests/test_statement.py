"""The statements and the level 2 starter comments: section references and the hint path."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATEMENTS = {1: ROOT / "ide/problem/problem.md", 2: ROOT / "levels/2/problem/problem.md"}


def sections(text: str) -> dict[int, str]:
    """The numbered sections of a statement, by number."""
    parts = re.split(r"^## (\d+)\. .*$", text, flags=re.M)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


@pytest.mark.parametrize("level", [1, 2])
def test_every_section_reference_resolves_to_a_heading(level):
    text = STATEMENTS[level].read_text()
    found = sections(text)
    refs = [int(number) for number in re.findall(r"[Ss]ection (\d+)", text)]
    assert refs
    assert all(number in found for number in refs), (level, sorted(set(refs) - set(found)))


def test_the_level_2_references_point_at_the_sections_that_hold_the_things():
    text = STATEMENTS[2].read_text()
    found = sections(text)
    comparison = next(line for line in text.splitlines() if "`bmca_compare`" in line)
    assert re.search(r"section 3\b", comparison)
    assert "compare the fields in this order" in found[3]
    assert "grandmaster" in found[3]
    asymmetry = next(line for line in text.splitlines() if "The asymmetry." in line)
    assert re.search(r"[Ss]ection 2\b", asymmetry)
    assert "asymmetry =" in found[2]


def test_the_level_2_starter_comments_cite_the_level_2_statement():
    bmca = (ROOT / "levels/2/firmware/src/bmca.c").read_text()
    assert "problem.md, section 3." in bmca and "section 5" not in bmca
    filt = (ROOT / "levels/2/firmware/src/filter.c").read_text()
    assert "problem.md, section 2)" in filt and "section 4" not in filt


def test_the_statements_do_not_name_a_hint_file_missing_from_the_workspace():
    for level, path in STATEMENTS.items():
        text = path.read_text()
        assert "docs/hints.md" not in text, level
        for name in ("hints.md",):
            assert not (ROOT / "firmware" / name).exists()


REQUIRED = [
    "correctionField", "1/65536 ns", "65536", "100 us", "ppb", "ppm", "portIdentity",
    "clock identity", "HOLDOVER", "UNSYNC", "BMCA", "best master clock algorithm",
    "cable asymmetry", "asymmetry", "rate error", "offset", "ms", "sm",
]
CASE_TERMS = {
    "parse": "parse", "sync": "sync", "follow": "follow_up", "delay": "delay_resp",
    "resp": "delay_resp", "announce": "announce", "version": "version", "type": "type",
    "length": "length", "domain": "domain", "source": "source", "requester": "requester",
    "port": "port", "exchange": "exchange", "offset": "offset", "ahead": "ahead",
    "behind": "behind", "servo": "servo", "step": "step", "rate": "rate", "quality": "quality",
    "sample": "sample", "compare": "compare", "priority1": "priority1",
    "priority2": "priority2", "clock": "clock", "accuracy": "accuracy", "variance": "variance",
    "identity": "identity", "masters": "master", "filter": "filter", "late": "late",
    "hold": "hold", "lost": "lost", "lock": "lock", "holdover": "holdover", "unsync": "unsync",
    "good": "good", "bad": "bad", "short": "short", "empty": "empty", "wrong": "wrong",
    "unknown": "unknown", "lost": "lost", "filter": "filter", "req": "delay_req",
}
CHECK_TERMS = [
    "firmware", "build", "functions", "host", "grader", "files", "unchanged", "simulation",
    "plan", "node", "locked", "clock error", "quiet", "crystal", "warms up", "exchange",
    "rate error", "ppm", "delay_req", "master", "holdover", "best master", "switch",
]


def glossary(level):
    text = STATEMENTS[level].read_text()
    found = sections(text)
    assert 8 in found, "the statement needs a numbered glossary section"
    return found[8]


@pytest.mark.parametrize("level", [1, 2])
def test_the_glossary_defines_the_terms_of_the_checks_and_the_host_suite(level):
    import random

    import suite

    text = glossary(level)
    for term in REQUIRED:
        assert term.lower() in text.lower(), (level, term)
    tokens = set()
    for case in suite.cases(level, random.Random(1)):
        tokens.update(t for t in re.split(r"[^a-z0-9]+", case.id.lower()) if t in CASE_TERMS)
    for token in sorted(tokens):
        assert CASE_TERMS[token] in text.lower(), (level, token, CASE_TERMS[token])
    for term in CHECK_TERMS:
        assert term.lower() in text.lower(), (level, term)


def test_the_parser_fills_time_ns_for_every_message_kind_and_sync_ignores_it():
    body = sections(STATEMENTS[1].read_text())[3]
    flat = " ".join(body.split())
    assert "`time_ns`" in body
    assert "every message kind" in flat
    assert "does not use" in flat and "two-step Sync" in flat and "Follow_Up" in flat


@pytest.mark.parametrize("level", [1, 2])
def test_every_section_that_uses_ms_sm_expands_them_at_first_use(level):
    for number, body in sections(STATEMENTS[level].read_text()).items():
        hits = [line for line in body.splitlines()
                if re.search(r"`ms`|`sm`|\bms\s*=|\bsm\s*=", line)]
        if not hits:
            continue
        assert "nanosecond" in hits[0].lower(), (level, number, hits[0])


@pytest.mark.parametrize("level", [1, 2])
def test_locked_names_the_true_clock_error_not_the_offset_estimate(level):
    text = STATEMENTS[level].read_text()
    found = sections(text)
    for number in (6, 8):
        body = " ".join(found[number].split()).lower()
        assert "true clock error" in body, (level, number)
        assert "not your own offset estimate" in body or "not your offset estimate" in body, (level, number)


@pytest.mark.parametrize("level", [1, 2])
def test_a_statement_names_the_busy_limit_the_budget_and_a_bad_jump(level):
    import grade
    text = " ".join(STATEMENTS[level].read_text().split())
    assert f"busy more than {grade.BUSY_LIMIT:.0%}".replace("%", " %") in text
    assert f"may use {grade.CPU_BUDGET_S[level]:.0f} s of processor time" in text
    assert "fails when your firmware used it up: less than a quarter of the run was reached" in text
    assert "busy for more than half of the time, or the run got stuck later in a loop that never sleeps" in text
    assert "Otherwise it is not judged" in text
    assert "half of its virtual time" not in text
    assert "jumps to an address where the chip has neither RAM nor flash" in text
    assert "waits in a loop without sleeping makes it too slow" not in text
    row = next(line for line in STATEMENTS[level].read_text().splitlines() if line.startswith("| `run-completes` |"))
    assert "60 %" in row and "jump" in row
