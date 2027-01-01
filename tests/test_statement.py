"""The two statements: section references, terms of the checks, TODO numbers, promised commands."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "native"))
import checks  # noqa: E402
from trusted.model.cg_plan import COUNTS, draw  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATEMENTS = {1: ROOT / "ide" / "problem" / "problem.md", 2: ROOT / "levels" / "2" / "problem" / "problem.md"}
STARTERS = {1: ROOT / "firmware", 2: ROOT / "levels" / "2" / "firmware"}


def sections(text: str) -> dict[int, str]:
    parts = re.split(r"^## (\d+)\. .*$", text, flags=re.M)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def glossary_entries(text: str) -> list[tuple[str, str]]:
    section = sections(text)[6]
    entries = []
    for line in section.splitlines():
        m = re.fullmatch(r"- \*\*([^*]+)\*\*:\s*(.+)", line.strip())
        if m:
            entries.append((m[1], m[2]))
    return entries


@pytest.mark.parametrize("level", [1, 2])
def test_every_section_reference_resolves_to_a_heading(level):
    text = STATEMENTS[level].read_text()
    found = sections(text)
    assert len(found) >= 6
    refs = [int(n) for n in re.findall(r"[Ss]ection (\d+)", text)]
    assert all(n in found for n in refs), sorted(set(refs) - set(found))


def table_after(text: str, title: str) -> list[list[str]]:
    """Rows of the first markdown table after the heading `### title`."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"### {title}")
    rows: list[list[str]] = []
    for line in lines[start + 1:]:
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        elif rows:
            break
    return rows[2:]  # drop the header row and the separator


def table_fields(text: str) -> set[str]:
    out = set()
    for row in table_after(text, "Fields of a log line"):
        for span in re.findall(r"`([^`]+)`", row[0]):
            out.add(span.rstrip("="))
    return out


def statement_names(level: int) -> set[str]:
    fields = set()
    for path in STATEMENTS.values():
        fields |= table_fields(path.read_text())
    # Client and device names, event kinds, log field names; the check ids and the few code
    # identifiers (functions and MBAP field variables) that are lower-case words.
    return ({"scada", "panel", "fridge", "rack", "tid", "proto", "unit", "transact", "recv"}
            | set(COUNTS[level]) | fields | set(checks.TABLE))


def inline_backticks(text: str) -> list[str]:
    spans, fenced = [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            spans += re.findall(r"`([^`]+)`", line)
    return spans


@pytest.mark.parametrize("level", [1, 2])
def test_backticks_hold_only_code(level):
    text = STATEMENTS[level].read_text()
    allowed_chars = set("_-=./()<>*: ")
    names = statement_names(level)
    bad = []
    for span in inline_backticks(text):
        if any(c.isdigit() or c.isupper() or c in allowed_chars for c in span):
            continue
        if span in names:
            continue
        bad.append(span)
    assert not bad, (level, sorted(set(bad)))


@pytest.mark.parametrize("level", [1, 2])
def test_the_event_table_names_the_kinds_of_the_level(level):
    rows = table_after(STATEMENTS[level].read_text(), "Kinds of request in a run")
    listed = {re.findall(r"`([^`]+)`", row[0])[0] for row in rows}
    expected = set(COUNTS[1]) if level == 1 else set(COUNTS[2]) - set(COUNTS[1])
    assert listed == expected, (level, sorted(listed ^ expected))


def test_level_2_names_its_fifteen_run_checks():
    text = STATEMENTS[2].read_text()
    m = re.search(r"The 15 run checks at level 2 are (.+?); with ", text)
    assert m, "the fifteen run checks sentence is missing"
    listed = re.findall(r"`([^`]+)`", m[1])
    expected = set(checks.ids_at(2)) - {"build", "native-tests", "trusted-inputs"}
    assert len(listed) == 15 and set(listed) == expected, (listed, sorted(set(listed) ^ expected))


def test_level_1_plan_sends_only_units_1_to_247():
    for seed in range(1, 51):
        plan = draw(seed, 1)
        for client in plan.ops:
            for op in plan.ops[client]:
                data = bytes.fromhex(op.data)
                at = 0
                while at < len(data):
                    assert at + 7 <= len(data), (seed, client, op.event, op.n, "short MBAP")
                    proto = int.from_bytes(data[at + 2:at + 4], "big")
                    length = int.from_bytes(data[at + 4:at + 6], "big")
                    assert proto == 0, (seed, client, op.event, op.n, "protocol id", proto)
                    assert 1 <= length <= 254, (seed, client, op.event, op.n, "length", length)
                    assert at + 6 + length <= len(data), (seed, client, op.event, op.n, "cut ADU")
                    unit = data[at + 6]
                    assert 1 <= unit <= 247, (seed, client, op.event, op.n, "unit", unit)
                    at += 6 + length
        for _client, _op, adu in plan.requests():
            assert 1 <= adu.unit <= 247, (seed, adu.unit)


@pytest.mark.parametrize("level", [1, 2])
def test_every_field_of_the_table_occurs_in_a_reference_log(level):
    fixture = json.loads((ROOT / "tests" / "fixtures" / "reference_log_fields.json").read_text())
    rows = table_after(STATEMENTS[level].read_text(), "Fields of a log line")
    assert len(rows) <= (12 if level == 1 else 16), (level, len(rows))
    fields = table_fields(STATEMENTS[level].read_text())
    assert fields, level
    assert fields <= set(fixture[str(level)]), (level, sorted(fields - set(fixture[str(level)])))


@pytest.mark.parametrize("level", [1, 2])
def test_every_bold_token_in_the_glossary_is_an_entry_head_and_at_most_25(level):
    text = STATEMENTS[level].read_text()
    section = sections(text)[6]
    entries = glossary_entries(text)
    assert entries and len(entries) <= 25, (level, len(entries))
    heads = [head for head, _ in entries]
    assert len(set(heads)) == len(heads), (level, heads)
    for head, definition in entries:
        assert len(definition.split()) >= 8, (level, head)
        sentences = re.split(r"(?<=[.!?])\s+", definition.strip())
        assert 1 <= len(sentences) <= 2 and definition.strip().endswith("."), (level, head, len(sentences))
    entry_lines = {line.strip() for line in section.splitlines()
                   if re.fullmatch(r"- \*\*([^*]+)\*\*:\s*(.+)", line.strip())}
    for line in section.splitlines():
        for bold in re.findall(r"\*\*([^*]+)\*\*", line):
            assert line.strip().startswith(f"- **{bold}**:") and line.strip() in entry_lines, (level, line)


@pytest.mark.parametrize("level", [1, 2])
def test_the_rules_of_the_level_are_in_the_statement_with_their_check(level):
    text = STATEMENTS[level].read_text()
    wanted = range(1, 15) if level == 1 else range(15, 23)
    for number in wanted:
        line = next((row for row in text.splitlines() if re.match(rf"\| R{number} \|", row)), None)
        assert line, (level, number)
        owner = next(ident for ident, row in checks.TABLE.items() if f"R{number}" in row[4])
        assert f"`{owner}`" in line, (level, number, owner)
    if level == 2:
        assert all(f"R{n}" not in text for n in range(1, 15)) is False  # R1 to R14 are named as already working


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_does_not_give_check_tolerances_or_matrix_switches(level):
    text = STATEMENTS[level].read_text()
    for phrase in ("check accepts", "check allows", "CG_RUN_ANYWAY", "trusted "):
        assert phrase not in text, (level, phrase)


def test_level_1_statement_has_nothing_of_level_2_except_one_closing_sentence():
    lines = STATEMENTS[1].read_text().splitlines()
    level_2 = [line for line in lines if "level 2" in line.lower()]
    # two lines may name level 2: what level 1's runs never send (section 1), and the closing sentence
    assert len(level_2) == 2 and level_2[1] in lines[-3:], level_2
    assert level_2[0].startswith("At level 1 the clients send only unit ids 1 to 247."), level_2[0]
    body = "\n".join(line for line in lines if line not in level_2)
    for word in ("0x0A", "0x06", "pipe4", "bcast_follow", "late_repeat", "late-reply",
                 "stalled-client", "reconnect", "queue", "bad-requests", "protocol id is skipped"):
        assert word not in body, word


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_has_one_story_and_no_typed_line_count(level):
    text = STATEMENTS[level].read_text()
    assert "Story in five" not in text and "story in five" not in text
    assert not re.search(r"\b\d+\s+to\s+\d+\s+typed lines|\btyped lines\b", text)


def test_the_worked_frame_and_its_bytes_are_in_both_statements():
    for level, path in STATEMENTS.items():
        text = path.read_text()
        assert "12 34 00 00 00 06 01" in text
        assert "84 0a" in text and "39 9b" in text
        assert "010300000001" in text
        assert "0xA001" in text and "0xFFFF" in text


@pytest.mark.parametrize("level", [1, 2])
def test_every_todo_of_a_starter_is_in_its_statement_and_the_other_way_round(level):
    starter_numbers = set()
    for path in sorted((STARTERS[level] / "src").glob("*.[ch]")):
        starter_numbers |= {int(n) for n in re.findall(r"\bTODO (\d+)\b", path.read_text())}
    statement_numbers = {int(n) for n in re.findall(r"\bTODO (\d+)\b", STATEMENTS[level].read_text())}
    assert starter_numbers, level
    assert starter_numbers == statement_numbers, (level, sorted(starter_numbers ^ statement_numbers))
    if level == 1:
        assert starter_numbers == set(range(1, 12))
    else:
        assert starter_numbers == set(range(12, 17))


def image_files(level: int) -> dict[str, Path]:
    """Paths under /workspace after the Dockerfile's COPY lines and RUN moves, mapped to the tree."""
    files: dict[str, Path] = {}
    for line in (ROOT / "docker" / "Dockerfile").read_text().splitlines():
        if not line.startswith("COPY "):
            continue
        parts = line.split()[1:]
        source, dest = parts[-2].replace("${LAB_LEVEL}", str(level)), parts[-1]
        root = ROOT / source
        if source.endswith("/"):
            for path in root.rglob("*"):
                if path.is_file():
                    files[(dest + path.relative_to(root).as_posix()).lstrip("/")] = path
        else:
            files[(dest + root.name if dest.endswith("/") else dest).lstrip("/")] = root
    # RUN: the level's own firmware and problem replace the seeds, then firmware_seed is copied to firmware
    if any(key.startswith("harness/level/firmware/") for key in files):
        files = {k: v for k, v in files.items() if not k.startswith("firmware_seed/") and not k.startswith("firmware/")}
        for key in [k for k in files if k.startswith("harness/level/firmware/")]:
            files["firmware_seed/" + key[len("harness/level/firmware/"):]] = files.pop(key)
    if any(key.startswith("harness/level/problem/") for key in files):
        files = {k: v for k, v in files.items() if not k.startswith("problem_seed/")}
        for key in [k for k in files if k.startswith("harness/level/problem/")]:
            files["problem_seed/" + key[len("harness/level/problem/"):]] = files.pop(key)
    for key in [k for k in files if k.startswith("firmware_seed/")]:
        files["firmware/" + key[len("firmware_seed/"):]] = files[key]
    return files


@pytest.mark.parametrize("level", [1, 2])
def test_every_promised_command_and_file_exists_in_the_image(level):
    files = image_files(level)
    for wanted in ("scripts/entrypoint.sh", "firmware/tests/run.sh", "firmware/tests/test_samples.c",
                   "firmware/src/mbap.c", "firmware/src/rtu.c", "firmware/src/gateway.c",
                   "firmware/src/rtu_rx.h", "problem_seed/problem.md", "renode/README.md"):
        assert wanted in files, (level, wanted)
    assert files["problem_seed/problem.md"] == STATEMENTS[level]
    text = STATEMENTS[level].read_text()
    assert "bash /workspace/firmware/tests/run.sh" in text
    assert "bash /workspace/scripts/entrypoint.sh" in text
    assert "/workspace/output/results.json" in text and "/workspace/output/report.html" in text
    for token in re.findall(r"`(/workspace/[\w./-]+)`", text):
        rel = token[len("/workspace/"):]
        if rel.startswith("output/"):
            continue
        assert rel in files, (level, token)
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text()
    assert re.search(r"apt-get install .*\bgcc\b", dockerfile)
    assert (ROOT / files["firmware/tests/run.sh"]).is_file()
    assert "gcc " in (ROOT / files["firmware/tests/run.sh"]).read_text()

@pytest.mark.parametrize("path", ["levels/2/firmware/src/gateway.c", "reference/level1/src/gateway.c"])
def test_the_reply_timeout_comments_match_the_statements_300_ms(path):
    comment = (ROOT / path).read_text().split("*/", 1)[0]
    assert "awaited for 300 ms" in comment
    assert "awaited for 200 ms" not in comment
    assert "#define TIMEOUT_MS 300\n" in (ROOT / path).read_text()  # the comment is true of the code
    for level in (1, 2):
        assert "300 ms" in STATEMENTS[level].read_text()


@pytest.mark.parametrize("level", [1, 2])
def test_every_abbreviation_is_expanded_at_its_first_use(level):
    text = STATEMENTS[level].read_text()
    expansions = {
        "ADU": "Application Data Unit",
        "SCADA": "Supervisory Control and Data Acquisition",
        "RTU": "Remote Terminal Unit",
        "MBAP": "Modbus Application Protocol",
    }
    lines = text.splitlines()
    for abbr, expansion in expansions.items():
        uses = list(re.finditer(rf"\b{abbr}\b", text))
        assert uses, (level, abbr)
        first_line = text[:uses[0].start()].count("\n")
        assert expansion in "\n".join(lines[first_line:first_line + 20]), (level, abbr, expansion)


@pytest.mark.parametrize("level", [1, 2])
def test_the_run_end_paragraph_gives_the_busy_limit_budget_and_jump(level):
    import grade
    text = STATEMENTS[level].read_text()
    row = next((r for r in text.splitlines() if r.startswith("| `run-completes` |")), "")
    assert row and len(row) < 160, row
    assert "a loop that spins makes it too slow" not in row
    for sentence in (
            "A run is stopped and fails when your processor has been busy more than 60 % of the "
            "virtual time so far (looked at every tenth of the run).",
            f"A run may use {grade.CPU_BUDGET_S[level]:.0f} s of processor time of the emulator",
            "A run stopped at this limit fails when your firmware used it up: no look was reached",
            "busy for more than half of the time, or the run got stuck later in a loop that never sleeps",
            "Otherwise it is not judged",
            "A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address."):
        assert sentence in text, (level, sentence)
