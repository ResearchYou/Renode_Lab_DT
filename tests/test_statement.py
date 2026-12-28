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


def test_renderer_renders_a_table_with_level_blocks_at_each_level() -> None:
    source = (
        "| Word | Meaning |\n|---|---|\n"
        "<!-- level 1,2 -->\n| one | first |\n<!-- end level -->\n"
        "<!-- level 3 -->\n| three | third |\n<!-- end level -->\n"
    )
    one = render(source, 1)
    assert one == "| Word | Meaning |\n|---|---|\n| one | first |\n"
    assert render(source, 2) == one
    assert render(source, 3) == "| Word | Meaning |\n|---|---|\n| three | third |\n"
    for rendered in (one, render(source, 3)):
        lines = rendered.splitlines()
        assert all(line.startswith("|") for line in lines)
        assert "\n\n" not in rendered


def glossary(text: str) -> tuple[dict[str, str], str]:
    start = text.index("## Words used here")
    rest = text[start + 1 :]
    end = rest.find("\n## ")
    table = text[start : start + 1 + end if end != -1 else len(text)]
    rows = {}
    for line in table.splitlines():
        if line.startswith("| ") and not line.startswith("| Word") and not line.startswith("|---"):
            parts = re.split(r"(?<!\\)\|", line)
            rows[parts[1].strip().lower()] = parts[2].strip().lower()
    return rows, table


def table_rows(text: str) -> list[tuple[str, str, str]]:
    _, table = glossary(text)
    rows = []
    for line in table.splitlines():
        if line.startswith("| ") and not line.startswith("| Word") and not line.startswith("|---"):
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
            rows.append(tuple(cells[:3]))
    return rows


def normal(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())


def text_sentences(text: str) -> list[str]:
    """Sentences of a rendered text, with prose lines joined and tables per row."""
    blocks: list[str] = []
    buffer: list[str] = []
    in_fence = False

    def flush() -> None:
        if buffer:
            blocks.append(" ".join(buffer))
            buffer.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            flush()
            in_fence = not in_fence
            continue
        if in_fence:
            blocks.append(line)
        elif not line:
            flush()
        elif line.startswith("|") or line.startswith("#"):
            flush()
            blocks.append(line)
        else:
            buffer.append(line)
    flush()
    sentences: list[str] = []
    for block in blocks:
        for sentence in re.split(r"(?<=[.!?])\s+", normal(block)):
            sentence = sentence.strip()
            if sentence:
                sentences.append(sentence)
    return sentences


CONNECTOR = re.compile(
    r"^[\s,;]*(?:(?:no|and|or|not|without|a|an|the)\b[\s,;]*)*$")


def table_word_hits(sentence: str, words: list[str]) -> list[tuple[int, int, str]]:
    ordered = sorted(words, key=len, reverse=True)
    pattern = re.compile(
        r"(?<![a-z0-9_])(?:" + "|".join(re.escape(word) for word in ordered) + r")(?![a-z0-9_])")
    return [(match.start(), match.end(), match.group(0)) for match in pattern.finditer(sentence)]


def table_word_runs(sentence: str, words: list[str]) -> list[list[str]]:
    hits = table_word_hits(sentence, words)
    if not hits:
        return []
    runs: list[list[str]] = [[hits[0][2]]]
    for previous, current in zip(hits, hits[1:]):
        between = sentence[previous[1] : current[0]]
        if CONNECTOR.match(between):
            runs[-1].append(current[2])
        else:
            runs.append([current[2]])
    return runs


def later_than_words_table(text: str) -> str:
    lines = text.splitlines(keepends=True)
    inside = False
    last_row = -1
    for number, line in enumerate(lines):
        if line.startswith("## Words used here"):
            inside = True
        elif inside and line.startswith("## "):
            break
        elif inside and line.startswith("| "):
            last_row = number
    return "".join(lines[last_row + 1 :])


@pytest.mark.parametrize("level", [1, 2, 3])
def test_words_table_entries_are_used_later_and_not_by_an_enumeration(level: int) -> None:
    text = statement(level)
    rows, _ = glossary(text)
    words = list(rows)
    assert words
    enumerations = [
        sentence for sentence in text_sentences(text)
        if max((len(run) for run in table_word_runs(sentence, words)), default=0) >= 4
    ]
    assert not enumerations, (level, enumerations[0])
    used: set[str] = set()
    for sentence in text_sentences(later_than_words_table(text)):
        runs = table_word_runs(sentence, words)
        if runs and max(len(run) for run in runs) <= 2:
            used.update(word for run in runs for word in run)
    missing = [word for word in rows if word not in used]
    assert not missing, (level, missing)


JOURNAL_WORDS = (
    "journal", "page", "slot", "record", "magic", "generation", "erase count",
    "committed record", "commit word", "torn slot", "torn body", "uncertain slot",
    "journal checkpoint", "resume epoch", "lease", "lease_end", "renewal",
    "rollover", "endurance", "clean reboot", "recovered", "power cut",
)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_example_cells_speak_in_words_not_todo_code(level: int) -> None:
    examples = {word: example for word, _, example in table_rows(statement(level))}
    comparison = examples["constant-time comparison"]
    assert "difference" not in comparison and "expected[i]" not in comparison
    separated = examples["domain-separated"]
    for constant in ("0x45", "0x4d", "0x41", "0x43", "0xa7"):
        assert constant not in separated, (level, constant)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_journal_words_are_tabled_only_at_the_levels_that_need_them(level: int) -> None:
    words = set(glossary(statement(level))[0])
    if level == 1:
        assert not (words & set(JOURNAL_WORDS))
    else:
        assert set(JOURNAL_WORDS) <= words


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
    required = ["eid", "mac", "ble", "siphash-2-4", "ratchet", "ram epoch"]
    if level >= 2:
        required += ["crc", "uncertain slot", "torn slot", "resume epoch"]
    for word in required:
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


JOURNAL_REQUIREMENT_COUNT = 16


@pytest.mark.parametrize("level", [2, 3])
def test_journal_requirements_are_listed_once_at_levels_two_and_three(level: int) -> None:
    text = statement(level)
    # a requirement starts a line as "J<n>."; another requirement may cite it by its number
    numbers = [int(n) for n in re.findall(r"^J(\d+)\. ", text, flags=re.M)]
    assert numbers == list(range(1, JOURNAL_REQUIREMENT_COUNT + 1))
    cited = {int(n) for n in re.findall(r"\bJ(\d+)\b", text)}
    assert cited == set(numbers)
    assert "### Journal requirements" in text


@pytest.mark.parametrize("level", [1, 2, 3])
def test_level_one_has_no_journal_requirements_and_levels_two_and_three_have_no_pseudocode(
    level: int,
) -> None:
    text = statement(level)
    if level == 1:
        assert not re.search(r"\bJ\d+\b", text)
        assert "Journal requirements" not in text
        return
    assert "The rules are the pseudocode below" not in text
    assert "The reference behaves like this pseudocode" not in text
    assert "pseudocode" not in text.lower()
    assert "Lease rules as a table" not in text


@pytest.mark.parametrize("level", [2, 3])
def test_journal_section_has_no_procedural_fenced_block(level: int) -> None:
    text = statement(level)
    start = text.index("## Persistent journal contract")
    end = text.find("\n## ", start + 1)
    section = text[start : end if end != -1 else len(text)]
    fences = re.findall(r"```text\n(.*?)```", section, flags=re.S)
    for block in fences:
        assert not re.search(r"\bif\b", block), (level, block)
        assert "for each" not in block.lower(), (level, block)
    assert fences, "the journal section should still hold the flash map fence"


def test_lab_image_installs_check_on_the_participant_path() -> None:
    dockerfile = (ROOT / "docker/Dockerfile").read_text(encoding="utf-8")
    assert "ln -s /workspace/scripts/check.sh /usr/local/bin/check" in dockerfile
    assert (ROOT / "docker/scripts/check.sh").is_file()
    assert "chmod 0755" in dockerfile and "/workspace/scripts/check.sh" in dockerfile
    for level in (1, 2, 3):
        text = statement(level)
        section = text[text.index("## Test locally") : text.index("## Where to start")]
        assert "`check`" in section and "/workspace/scripts/check.sh" in section
