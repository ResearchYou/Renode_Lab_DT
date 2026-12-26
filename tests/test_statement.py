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


@pytest.mark.parametrize("level", [1, 2, 3])
def test_story_stands_before_levels_and_the_words_table(level: int) -> None:
    text = statement(level)
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings[0] == "## Levels"
    story = text.index("The phones are dead")
    assert story < text.index("## Levels") < text.index("## Words used here")
    assert story < text.index("| Word | Meaning | Example |")


def glossary(text: str) -> tuple[dict[str, str], str]:
    start = text.index("## Words used here")
    rest = text[start + 1 :]
    end = rest.find("\n## ")
    table = text[start : start + 1 + end if end != -1 else len(text)]
    rows = {}
    for line in table.splitlines():
        if line.startswith("| ") and not line.startswith("| Word") and not line.startswith("|---"):
            parts = line.split("|")
            rows[parts[1].strip().lower()] = parts[2].strip().lower()
    return rows, table


def normal(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_word_in_the_words_table_is_used_later(level: int) -> None:
    text = statement(level)
    rows, _ = glossary(text)
    later = normal(text[text.index("## Levels") :])
    for word in rows:
        assert re.search(r"\b" + re.escape(word) + r"\b", later), (level, word)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_sample_check_term_is_in_the_table_or_expanded(level: int) -> None:
    import os
    import subprocess
    import tempfile

    terms, table = glossary(statement(level))
    expanded = normal(statement(level))
    allow = {
        "a", "across", "advances", "all", "an", "and", "as", "at", "back",
        "becomes", "before", "bound", "by", "can", "changes", "complete",
        "fills", "first", "for", "from", "has", "in", "inside", "into", "is",
        "it", "its", "lands", "last", "matches", "no", "not", "of", "on",
        "once", "one", "ordering", "or", "past", "possibly", "preserve", "s",
        "rewritten", "stays", "that", "the", "to", "two", "was", "while", "with",
    }
    aliases = {
        "corrupted": "corruption", "payloads": "payload", "ratcheted": "ratchet",
        "decoded": "decode_record", "vectors": "vector", "epochs": "epoch", "reserves": "reserve",
        "leases": "lease", "writes": "write", "bytes": "byte", "records": "record",
    }
    with tempfile.TemporaryDirectory(prefix="gt25-sample-") as tmp:
        binary = Path(tmp) / "sample"
        subprocess.run(
            ["gcc", "-std=c17", "-O2", "-w", "-I", str(ROOT / "firmware/include"),
             str(ROOT / "reference/firmware/ghost_protocol.c"),
             str(ROOT / "firmware/tests/test_protocol.c"), "-o", str(binary)],
            check=True, capture_output=True, text=True,
        )
        result = subprocess.run(
            [str(binary)], check=False, capture_output=True, text=True,
            env=os.environ | {"GHOSTTAG_LEVEL": "1" if level == 1 else "2"},
        )
    assert "PROTOCOL_TESTS failures=0" in result.stdout
    tokens = set()
    for line in result.stdout.splitlines():
        if line.startswith(("[PASS]", "[FAIL]", "--- ")):
            tokens.update(t for t in re.split(r"[^a-z0-9]+", line.lower()) if t and not t.isdigit())
    if level == 1:
        tokens.update(t for t in re.split(r"[^a-z0-9]+", "siphash-2-4 vector length") if t)
    for token in sorted(tokens):
        if token in allow:
            continue
        wanted = aliases.get(token, token)
        assert wanted in terms or re.search(r"\b" + re.escape(wanted) + r"\b", expanded), (level, token)
    for word in ("eid", "mac", "crc", "ble", "siphash-2-4", "ratchet", "uncertain slot", "torn slot", "resume epoch", "ram epoch"):
        assert word in terms, (level, word)


def header_values() -> dict[str, int]:
    values = {}
    for line in (ROOT / "firmware/include/ghost_protocol.h").read_text(encoding="utf-8").splitlines():
        match = re.match(r"#define (GHOST_[A-Z0-9_]+)\s+(0x[0-9a-fA-F]+|\d+)u?\b", line)
        if match:
            values[match.group(1)] = int(match.group(2), 0)
    return values


@pytest.mark.parametrize("level", [1, 3])
def test_eid_and_mac_derivation_names_key_input_lengths_and_output(level: int) -> None:
    text = statement(level)
    flat = normal(text)
    header = header_values()
    for name in ("GHOST_COMPANY_ID", "GHOST_PROTOCOL_VERSION", "GHOST_PAYLOAD_SIZE",
                 "GHOST_RATCHET_LEASE_EPOCHS", "GHOST_JOURNAL_PAGE_SIZE"):
        value = header[name]
        forms = (str(value), f"0x{value:x}", f"0x{value:04x}")
        assert any(form in flat for form in forms), (level, name, value)
    source = (ROOT / "reference/firmware/ghost_protocol.c").read_text(encoding="utf-8")
    domains = re.findall(r"(?:input|eid_input)\[0\] = (0x[0-9a-fA-F]+)u?;", source)
    masks = re.findall(r"out\[(\d+)\] \^= (0x[0-9a-fA-F]+)u?;", source)
    assert {domain.lower() for domain in domains} == {"0x52", "0x45"}
    assert [int(pos) for pos, _ in masks] == [0, 7, 8, 15]
    for value in domains + [mask for _, mask in masks]:
        assert value.lower() in flat, (level, value)
    ratchet_len = int(re.search(r"uint8_t input\[(\d+)\];", source).group(1))
    eid_len = int(re.search(r"uint8_t eid_input\[(\d+)\];", source).group(1))
    mac_len = int(re.search(r"ghost_siphash24\(auth_key, out, (\d+)u\)", source).group(1))
    assert ratchet_len == 6 and eid_len == 9 and mac_len == 20
    assert "6-byte" in flat and "9-byte" in flat and "20 bytes" in flat
    assert "0x45 || epoch_le32 || sector_le32" in flat
    assert "0x52 || next_epoch_le32 || lane" in flat
    assert "bytes `12..19`" in flat and "bytes `20..27`" in flat and "bytes `0..19`" in flat


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_packet_functions_are_named_for_given_and_todo_levels(level: int) -> None:
    flat = normal(statement(level))
    assert "build_with_epoch_key" in flat
    assert "mac_key" in flat
    if level == 2:
        assert "given at this level" in flat


def test_lab_image_installs_check_on_the_participant_path() -> None:
    dockerfile = (ROOT / "docker/Dockerfile").read_text(encoding="utf-8")
    assert "ln -s /workspace/scripts/check.sh /usr/local/bin/check" in dockerfile
    assert (ROOT / "docker/scripts/check.sh").is_file()
    assert "chmod 0755" in dockerfile and "/workspace/scripts/check.sh" in dockerfile
    for level in (1, 2, 3):
        text = statement(level)
        section = text[text.index("## Test locally") : text.index("## Where to start")]
        assert "`check`" in section and "/workspace/scripts/check.sh" in section
