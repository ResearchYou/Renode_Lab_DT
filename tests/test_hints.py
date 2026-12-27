"""The hint ladders: at least eight each, ordered headings, no pasteable code, not in the image."""
from __future__ import annotations

import re

import pytest

from test_statement import ROOT, _image_files

HINTS = {level: ROOT / "docs" / f"hints-l{level}.md" for level in (1, 2)}
FUNCTIONS = {1: ("tm24_prom_crc", "tm24_compensate", "tm24_run"),
             2: ("tm24_fifo_times", "tm24_irq_arm", "tm24_run")}


@pytest.mark.parametrize("level", [1, 2])
def test_at_least_eight_ordered_hints_from_gentle_to_specific(level):
    text = HINTS[level].read_text()
    found = re.findall(r"^## Hint (\d+): (.+)$", text, re.M)
    assert len(found) >= 8
    assert [int(n) for n, _ in found] == list(range(1, len(found) + 1))
    assert len({title for _, title in found}) == len(found)
    bodies = re.split(r"^## Hint \d+: .+$", text, flags=re.M)[1:]
    assert all(len(body.strip()) > 80 for body in bodies)
    for name in FUNCTIONS[level]:
        assert name in text, name


@pytest.mark.parametrize("level", [1, 2])
def test_the_last_hints_name_a_function_and_a_mistake_and_nothing_can_be_pasted(level):
    text = HINTS[level].read_text()
    assert "```" not in text
    for body in re.split(r"^## Hint \d+: .+$", text, flags=re.M)[-2:]:
        assert any(name in body for name in FUNCTIONS[level])
        assert re.search(r"mistake|fail|wrong", body)
    for line in text.splitlines():
        assert not line.strip().endswith((";", "{")) and not line.startswith("    "), line


@pytest.mark.parametrize("level", [1, 2])
def test_no_hint_reaches_the_participants_files(level):
    for name, source in _image_files(level).items():
        assert "hint" not in name.lower()
        assert "## Hint" not in source.read_text(errors="replace"), name
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text()
    assert "hints" not in dockerfile and not re.search(r"^COPY .*docs", dockerfile, re.M)
