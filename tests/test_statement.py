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
