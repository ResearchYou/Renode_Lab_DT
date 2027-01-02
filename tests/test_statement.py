"""The participant statement is rendered per level from one marked source."""

from __future__ import annotations

import re
import subprocess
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


JUMP_SENTENCE = (
    "A run also ends at once, and fails, when your code jumps to an address where the chip has "
    "neither RAM nor flash; the report names the address."
)
BUDGET_SENTENCE = (
    "A run stopped at this limit fails when your firmware used it up: less than a quarter of the run "
    "was reached (a loop that reads a register or the clock again and again slows the emulation that "
    "much, also when it is short), your processor was found busy for more than half of the time, or "
    "the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is "
    "not judged: the grading machine was probably busy, so run it again."
)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_end_of_the_run_states_the_budget_rule_and_the_jump_once(level: int) -> None:
    text = " ".join(statement(level).split())
    assert text.count(JUMP_SENTENCE) == 1
    assert text.count(BUDGET_SENTENCE) == 1
    assert text.count("The simulation has to reach second 8") == 1
    # The numbers are the run script's and the script writer's.
    script = (ROOT / "docker/scripts/run_test.sh").read_text(encoding="utf-8")
    budget = int(re.search(r"CPU_BUDGET=\$\(\((\d+) \* SECONDS_RUN \* .* / 48\)\)", script)[1]) * 8 * 6 // 48
    share = float(re.search(r"--busy-limit ([\d.]+)", script)[1])
    assert f"A run may use {budget} seconds of processor time" in text
    assert f"busy more than {round(share * 100)} % of the virtual time so far" in text
    assert "A reset of the chip starts your firmware again from flash and keeps the RAM" in text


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


def slot_table(text: str) -> dict[str, str]:
    """The journal contract's table of torn and uncertain slots: {word: meaning}."""
    if "Torn and uncertain slots." not in text:
        return {}
    block = text[text.index("Torn and uncertain slots.") :]
    block = block[: block.index("The next boot skips")]
    return {cells[1].strip(): cells[2].strip() for line in block.splitlines()
            if line.startswith("| ") and not line.startswith("| Word")
            for cells in [line.split("|")]}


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
    "committed record", "commit word",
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
    slots = set(slot_table(statement(level)))
    if level == 1:
        assert not (words & set(JOURNAL_WORDS)) and not slots
    else:
        assert set(JOURNAL_WORDS) <= words
        # Defined once, in the table beside their example, not in the words table as well.
        assert slots == {"torn body", "torn slot", "uncertain slot"} and not words & slots


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_sample_check_term_is_in_the_table_or_expanded(level: int) -> None:
    import os
    import subprocess
    import tempfile

    terms, table = glossary(statement(level))
    terms |= slot_table(statement(level))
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


def test_lab_image_installs_check_on_the_participant_path() -> None:
    dockerfile = (ROOT / "docker/Dockerfile").read_text(encoding="utf-8")
    assert "ln -s /workspace/scripts/check.sh /usr/local/bin/check" in dockerfile
    assert (ROOT / "docker/scripts/check.sh").is_file()
    assert "chmod 0755" in dockerfile and "/workspace/scripts/check.sh" in dockerfile
    for level in (1, 2, 3):
        text = statement(level)
        section = text[text.index("## Test locally") : text.index("## Where to start")]
        assert "`check`" in section and "/workspace/scripts/check.sh" in section


def c_constants(source: str, names: str) -> list[int]:
    return [int(value, 16) for value in re.findall(names + r" = UINT64_C\((0x[0-9a-f]+)\) \^ k", source)]


def test_the_siphash_round_of_the_statement_is_the_codes() -> None:
    text = statement(1)
    source = (ROOT / "reference/firmware/ghost_protocol.c").read_text(encoding="utf-8")
    stated = re.findall(r"v([0-3]) = k([01]) \^ (0x[0-9a-f]+)", text)
    assert [(int(v), int(k)) for v, k, _ in stated] == [(0, 0), (1, 1), (2, 0), (3, 1)]
    assert [int(value, 16) for _, _, value in stated] == c_constants(source, r"v[0-3]")
    assert re.findall(r"uint64_t v([0-3]) = UINT64_C\(0x[0-9a-f]+\) \^ k([01]);", source) == [
        ("0", "0"), ("1", "1"), ("2", "0"), ("3", "1")]
    body = source[source.index("static void sip_round(") : source.index("uint64_t ghost_siphash24(")]
    code = []
    for line in body.splitlines():
        if match := re.search(r"\*v(\d) \+= \*v(\d);", line):
            code.append(f"v{match[1]} += v{match[2]}")
        elif match := re.search(r"\*v(\d) \^= \*v(\d);", line):
            code.append(f"v{match[1]} ^= v{match[2]}")
        elif match := re.search(r"rotate_left\(\*v(\d), (\d+)u\)", line):
            code.append(f"v{match[1]} <<<= {match[2]}")
    block = text[text.index("and one SipRound is") :].split("```")[1]
    said = [part.strip() for part in block.removeprefix("text").replace("\n", " ").split(";") if part.strip()]
    assert said == code and len(code) == 14


HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ghost_protocol.c"
static uint8_t flash[GHOST_JOURNAL_SIZE];
static int rd(void *c, uint32_t o, void *d, size_t n) { (void)c; memcpy(d, flash + o, n); return 0; }
static int wr(void *c, uint32_t o, const void *d, size_t n) { (void)c; memcpy(flash + o, d, n); return 0; }
static int er(void *c, uint32_t o, size_t n) { (void)c; memset(flash + o, 0xff, n); return 0; }
static void put(unsigned slot, unsigned generation, unsigned resume, int committed) {
    struct journal_record record = {generation, resume, 0u, {0}};
    uint8_t raw[JOURNAL_RECORD_SIZE];
    ghost_ratchet_key(1u, resume, record.epoch_key);
    encode_record(raw, &record);
    if (committed) write_u32_le(raw + 36, JOURNAL_COMMIT);
    memcpy(flash + slot * 40u, raw, sizeof(raw));
}
static struct ghost_state boot(void) {
    const struct ghost_storage storage = {NULL, rd, wr, er};
    struct ghost_state state;
    if (ghost_state_boot(&state, 1u, 7u, &storage) != 0) exit(1);
    return state;
}
static void show(const struct ghost_state *state) {
    printf("%u %u %u %u\n", state->epoch, state->lease_end, state->generation, state->journal_next / 40u);
}
int main(int argc, char **argv) {
    memset(flash, 0xff, sizeof(flash));
    for (int i = 1; i + 3 < argc; i += 4)
        put((unsigned)atoi(argv[i]), (unsigned)atoi(argv[i + 1]), (unsigned)atoi(argv[i + 2]), atoi(argv[i + 3]));
    struct ghost_state state = boot();
    show(&state);
    uint8_t out[GHOST_PAYLOAD_SIZE];
    uint8_t before[GHOST_JOURNAL_SIZE];
    memcpy(before, flash, sizeof(flash));
    for (int i = 0; i < 6; ++i) ghost_state_next_payload(&state, 0u, out);
    printf("%d %u\n", memcmp(before, flash, sizeof(flash)) == 0, ghost_payload_epoch(out));
    state = boot();
    show(&state);
    return 0;
}
"""


@pytest.fixture(scope="module")
def reference_boots(tmp_path_factory: pytest.TempPathFactory):
    """The reference's own boot on a page of records: (slot, generation, resume epoch, committed)."""
    work = tmp_path_factory.mktemp("slots")
    (work / "harness.c").write_text(HARNESS)
    subprocess.run(["gcc", "-std=c17", "-O1", "-I", str(ROOT / "firmware/include"), "-I",
                    str(ROOT / "reference/firmware"), str(work / "harness.c"), "-o", str(work / "boots")],
                   check=True, capture_output=True, text=True)

    def boots(records: list[tuple[int, int, int, int]]) -> list[list[int]]:
        words = [str(value) for record in records for value in record]
        done = subprocess.run([str(work / "boots"), *words], check=True, capture_output=True, text=True)
        return [[int(value) for value in line.split()] for line in done.stdout.splitlines()]

    return boots


def test_the_slot_example_is_what_the_reference_does(reference_boots) -> None:
    text = statement(3)
    block = text[text.index("Torn and uncertain slots.") :].split("```")[1]
    shown = [(int(slot), int(generation), int(resume), int(commit == "ok")) for slot, generation, resume, commit in
             re.findall(r"slot (\d+)  magic=ok gen=(\d+) resume=(\d+) erases=0 crc=ok commit=(ok|missing)", block)]
    assert [slot for slot, *_ in shown] == [40, 41, 42, 43] and "slot 44  (erased)" in block
    older = [(slot, slot + 1, 16 * (slot + 1), 1) for slot in range(40)]
    epoch, lease_end, generation, written = reference_boots(older + shown)[0]
    assert (epoch, lease_end, generation, written) == (736, 752, 43, 44)
    flat = " ".join(text.split())
    assert "RAM epoch 736, and it writes generation 43, resume epoch 752, into slot 44" in flat
    # Slot 43 is the uncertain one: without it the torn slot 41 makes no skip.
    assert reference_boots(older + shown[:3])[0][0] == 704


def test_the_time_line_is_what_the_reference_does(reference_boots) -> None:
    text = statement(3)
    block = text[text.index("Resume epoch, RAM epoch and `lease_end`") :].split("```")[1]
    assert "newest record says resume epoch 32" in block and "epochs 32-37" in block
    boot_one, emitted, boot_two = reference_boots([(0, 1, 16, 1), (1, 2, 32, 1)])
    assert boot_one[:2] == [32, 48] and emitted == [1, 37] and boot_two[:2] == [48, 64]
    assert 'RAM epoch 32; writes "resume epoch 48"; lease_end 48' in " ".join(block.split())
    assert 'RAM epoch 48; writes "resume epoch 64"; lease_end 64' in " ".join(block.split())
