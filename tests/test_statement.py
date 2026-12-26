"""The participant statement is rendered per level from one marked source."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "ide/problem/problem.md"
sys.path.insert(0, str(ROOT / "docker/scripts"))
from render_problem import render  # noqa: E402

STARTERS = {1: ROOT / "firmware_levels/level1.c", 2: ROOT / "firmware_levels/level2.c",
            3: ROOT / "firmware/ghost_protocol.c"}


def statement(level: int) -> str:
    return render(SOURCE.read_text(encoding="utf-8"), level)


def todo_numbers(text: str) -> set[int]:
    return {int(number) for number in re.findall(r"\bTODO (\d+)\b", text)}


@pytest.mark.parametrize("level", [1, 2, 3])
def test_each_level_statement_names_exactly_its_own_todos(level: int) -> None:
    text = statement(level)
    starter = STARTERS[level].read_text(encoding="utf-8")
    assert todo_numbers(text) == todo_numbers(starter)
    section = text[text.index("## Your TODOs") : text.index("## How your file is built")]
    mine = {int(number) for number in re.findall(r"^\d+\. TODO (\d+):", section, flags=re.M)}
    assert mine == todo_numbers(starter)
    assert f"This text describes level {level}." in text


@pytest.mark.parametrize("level", [1, 2])
def test_levels_one_and_two_do_not_claim_to_describe_level_three(level: int) -> None:
    assert "This text describes level 3" not in statement(level)
    assert "This text describes level 3" in statement(3)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_level_statement_names_each_todo_with_its_function(level: int) -> None:
    section = statement(level)[statement(level).index("## Your TODOs") :]
    section = section[: section.index("## How your file is built")]
    for number in todo_numbers(STARTERS[level].read_text(encoding="utf-8")):
        names = re.search(rf"TODO {number}: `([a-z0-9_]+)`", section)
        assert names, (level, number)
        assert names.group(1) in STARTERS[level].read_text(encoding="utf-8")


def test_both_images_render_the_statement_for_their_level() -> None:
    lab = (ROOT / "docker/Dockerfile").read_text(encoding="utf-8")
    ide = (ROOT / "docker/Dockerfile.ide").read_text(encoding="utf-8")
    assert 'render_problem.py "${GHOSTTAG_LEVEL}"' in lab
    assert "render_problem.py" in ide and '"${GHOSTTAG_LEVEL}"' in ide


def test_renderer_rejects_malformed_blocks() -> None:
    with pytest.raises(ValueError):
        render("<!-- level 1 -->\ntext\n", 1)
    with pytest.raises(ValueError):
        render("text\n<!-- end level -->\n", 1)
    with pytest.raises(ValueError):
        render("<!-- level 4 -->\n", 1)
