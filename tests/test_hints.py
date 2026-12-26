"""The hint ladders: at least eight each, ordered headings, no pasteable code, not in the image."""
from __future__ import annotations

import re

import pytest

from test_statement import image_files

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
HINTS = {1: ROOT / "docs" / "hints-l1.md", 2: ROOT / "docs" / "hints-l2.md"}


@pytest.mark.parametrize("level", [1, 2])
def test_the_hint_ladder_has_ordered_headings_from_gentle_to_specific(level):
    text = HINTS[level].read_text()
    found = re.findall(r"^## Hint (\d+): (.+)$", text, re.M)
    assert len(found) >= 8, level
    assert [int(n) for n, _ in found] == list(range(1, len(found) + 1))
    assert len({title.strip() for _, title in found}) == len(found)
    bodies = re.split(r"^## Hint \d+: .+$", text, flags=re.M)[1:]
    assert len(bodies) == len(found)
    assert all(len(body.strip()) > 80 for body in bodies), "every hint gives some help"
    joined = "\n".join(bodies)
    for function in ("crc16_modbus", "mbap_parse", "rtu_check", "gateway_run", "transact"):
        if level == 1:
            assert function in joined, function
    if level == 2:
        for function in ("serve", "transact", "gateway_run", "rtu_build"):
            assert function in joined, function


@pytest.mark.parametrize("level", [1, 2])
def test_the_last_hints_name_the_function_and_the_mistake_without_code_to_paste(level):
    text = HINTS[level].read_text()
    assert "```" not in text
    bodies = re.split(r"^## Hint \d+: .+$", text, flags=re.M)[1:]
    for body in bodies[-2:]:
        assert any(name in body for name in ("crc16_modbus", "mbap_parse", "mbap_build", "rtu_check",
                                              "rtu_build", "transact", "gateway_run", "serve", "answer_exception",
                                              "parse_client", "broadcast", "q_push", "q_next"))
        assert re.search(r"mistake|wrong|breaks|usual|common|fail", body, re.I)
    # no C statements or lines that can be pasted straight into a source file
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("static ", "int ", "size_t ", "void ", "uint", "if (", "for (", "return ")):
            assert stripped.endswith(("{", "}", ";")), stripped


@pytest.mark.parametrize("level", [1, 2])
def test_the_hints_do_not_reach_the_participant_workspace(level):
    files = image_files(level)
    assert not any("hint" in name.lower() for name in files), [n for n in files if "hint" in n.lower()]
    for name in files:
        if name.endswith(".md"):
            assert "## Hint" not in (ROOT / files[name]).read_text(), name

def test_hint_8_and_the_instructor_note_describe_the_new_level_1_starter():
    hint = HINTS[1].read_text()
    assert "one client slot" not in hint
    assert "blocking `zsock_accept`" in hint and "blocking `zsock_recv`" in hint
    instructor = (ROOT / "docs" / "INSTRUCTOR.md").read_text()
    assert "61 non-blank lines" in instructor
    assert "blocking `zsock_accept`" in instructor and "9-byte array" in instructor
    assert "7, 10 and 9 of 78" in instructor
    assert "`build` and" in instructor and "`trusted-inputs`" in instructor
