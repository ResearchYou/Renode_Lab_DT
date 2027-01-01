"""The two statements and the datasheet as a student reads them."""
from __future__ import annotations

import random
import re
from pathlib import Path

import pytest

import flight
import suite
import table
import variants

ROOT = Path(__file__).resolve().parents[1]
STATEMENTS = {1: ROOT / "ide/problem/problem.md", 2: ROOT / "levels/2/problem/problem.md"}
DATASHEET = ROOT / "ide/problem/DATASHEET.md"
STARTERS = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
EXPECTED = (ROOT / "trusted/mutations/EXPECTED").read_text()
# Words of a report that are ordinary English or that every reader of this course knows.
PLAIN = {"ELF"}
# Abbreviations and the words that expand them; the first use has the words beside it.
ABBREVIATIONS = {
    "SPI": "Serial Peripheral Interface", "UART": "Universal Asynchronous Receiver",
    "PROM": "Programmable Read-Only Memory", "CRC": "Cyclic Redundancy Check",
    "FIFO": "First In, First Out", "CS": "chip select", "IRQ": "interrupt request",
    "ELF": "Executable and Linkable Format",
}
# Capital words that are names of the chip, of fault lines or of a log, not abbreviations.
NAMES = {"CHIP_ID", "STATUS", "CONTROL", "FAULT", "ID", "POR", "DATA_READY", "BUSY", "RESET",
         "END", "BYTE", "WRITE", "LATCH", "PUSH", "POP", "TM24", "STM32F4", "BROWNOUT", "RAM"}


def sections(text: str) -> dict[int, str]:
    parts = re.split(r"^## (\d+)\. .*$", text, flags=re.M)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


@pytest.mark.parametrize("level", [1, 2])
def test_every_section_reference_resolves(level):
    text = STATEMENTS[level].read_text()
    own, chip = sections(text), sections(DATASHEET.read_text())
    assert sorted(own) == list(range(1, 7)) and sorted(chip) == list(range(1, 11))
    # "section N of the datasheet" and the datasheet column of the rules table name the datasheet.
    refs = [(n, "datasheet") for found in re.findall(r"datasheet sections? ([\d, and]+)", text)
            for n in re.findall(r"\d+", found)]
    refs += [(n, "datasheet") for row in re.findall(r"^\| R\d+ .*\| sections? ([\d, ]+) \|$", text, re.M)
             for n in re.findall(r"\d+", row)]
    refs += [(n, "own") for n in re.findall(r"of section (\d+)", text)]
    assert refs
    assert [r for r in refs if int(r[0]) not in (chip if r[1] == "datasheet" else own)] == []
    for n, body in re.findall(r"^\| [\d.]+ \|.*?section (\d+)", DATASHEET.read_text(), re.M):
        assert int(n) in chip, body


@pytest.mark.parametrize("level", [1, 2])
def test_every_check_of_the_level_is_named_with_its_rule_and_points(level):
    text = STATEMENTS[level].read_text()
    for ident in table.ids(level):
        assert f"`{ident}`" in text, ident
        for req in table.BY_ID[ident].requirements:
            if (level, req) == (1, "R12"):  # level 2's name for the run B half of R3
                continue
            row = [line for line in text.splitlines()
                   if re.match(rf"\| {req} \|", line) and f"`{ident}`" in line]
            assert row, (ident, req)
    for ident in set(table.BY_ID) - set(table.ids(level)):
        assert f"`{ident}`" not in text, ident
    total = sum(table.weight(i, level) for i in table.ids(level))
    assert f"Level {level} has {total} points." in text
    points = dict(re.findall(r"`([a-z-]+)` (\d)(?:,|\.)", text.split("Points of the rules' checks:")[1]))
    points.update({m[0]: m[1] for m in re.findall(r"^\| `([a-z-]+)` \|.*\| (\d) \|$", text, re.M)})
    assert {i: int(points[i]) for i in table.ids(level)} == {i: table.weight(i, level) for i in table.ids(level)}


@pytest.fixture(scope="module")
def report_texts(tmp_path_factory):
    """What a report of each level can say: the details of the native flights of every EXPECTED
    row, the table's titles and expected texts, and the host suite's case names."""
    out = {}
    for level in (1, 2):
        rows = re.findall(r"^([a-z0-9_]+):", EXPECTED.split(f"[level {level}]")[1].split("[level ")[0], re.M)
        texts = []
        for name in ["reference"] + [r for r in rows if r in variants.VARIANTS]:
            found, _ = flight.run_variant(name, 1, level, tmp_path_factory.mktemp(f"l{level}-{name}"), quiet=True)
            texts += [f.detail for f in found]
        texts += [f"{r.title} {r.expected}" for r in table.ROWS if r.weights[level - 1]]
        texts += [c.id for c in suite.cases(random.Random(1), level)]
        out[level] = "\n".join(texts)
    return out


TERM = re.compile(r"\b[A-Z][A-Z0-9_]+\b|\b[A-Za-z0-9]+_[A-Za-z0-9_]*\b|\b[a-z0-9]+\.log\b|\b[a-z_]+=")


@pytest.mark.parametrize("level", [1, 2])
def test_every_term_of_the_report_is_defined(report_texts, level):
    read = STATEMENTS[level].read_text() + DATASHEET.read_text()
    missing = set()
    for term in set(TERM.findall(report_texts[level])) - PLAIN:
        family = re.sub(r"_\d+$", "_", term)  # crc_0 to crc_7 are named as a range
        if family.rstrip("=") not in read:
            missing.add(term)
    assert not missing, sorted(missing)
    assert len(PLAIN) <= 5


@pytest.mark.parametrize("level", [1, 2])
def test_abbreviations_are_expanded_at_first_use(level):
    text = STATEMENTS[level].read_text()
    prose = re.sub(r"```.*?```|`[^`]*`|\[[^\]]*\]\([^)]*\)", " ", text, flags=re.S)
    used = set(re.findall(r"\b[A-Z][A-Z0-9_]+\b", prose))
    for word in sorted(w for w in used - NAMES if "_" not in w):  # a name with _ is a log or register name
        assert word in ABBREVIATIONS or word in {"R" + str(n) for n in range(1, 14)} \
            or re.fullmatch(r"C\d+", word), word
    for word in used & set(ABBREVIATIONS):
        first = re.search(rf"\b{word}\b", prose)
        around = prose[max(0, first.start() - 60):first.end() + 60].lower()
        assert ABBREVIATIONS[word].lower() in around, (level, word)


@pytest.mark.parametrize("level", [1, 2])
def test_the_datasheet_expands_its_abbreviations(level):
    prose = re.sub(r"```.*?```|`[^`]*`", " ", DATASHEET.read_text(), flags=re.S)
    for word in ("SPI", "PROM", "CRC", "FIFO", "CS"):
        first = re.search(rf"\b{word}\b", prose)
        around = prose[max(0, first.start() - 60):first.end() + 60].lower()
        assert ABBREVIATIONS[word].lower() in around, word


@pytest.mark.parametrize("level", [1, 2])
def test_glossary_is_at_most_25_entries(level):
    entries = [line for line in sections(STATEMENTS[level].read_text())[6].splitlines()
               if line.startswith("- **")]
    assert 0 < len(entries) <= 25


def _image_files(level: int) -> dict[str, Path]:
    """/workspace path -> source file, from the Dockerfile's COPY lines and its cp commands."""
    out = {}
    start = STARTERS[level]
    for path in start.rglob("*"):
        if path.is_file():
            out[f"/workspace/firmware/{path.relative_to(start)}"] = path
    for path in (ROOT / "ide/problem").iterdir():
        out[f"/workspace/problem/{path.name}"] = path
    if level == 2:
        out["/workspace/problem/problem.md"] = STATEMENTS[2]
    out["/workspace/scripts/entrypoint.sh"] = ROOT / "docker/scripts/entrypoint.sh"
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_every_promised_command_and_file_is_in_the_image(level):
    text = STATEMENTS[level].read_text()
    files = _image_files(level)
    for path in re.findall(r"bash (/workspace/\S+\.sh)", text):
        assert path in files, path
    assert {"/workspace/firmware/tests/run.sh", "/workspace/scripts/entrypoint.sh"} <= set(re.findall(r"bash (/workspace/\S+\.sh)", text))
    for name in re.findall(r"`(firmware/[\w./]+)`", text):
        assert f"/workspace/{name}" in files, name
    for name in re.findall(r"\]\(([\w.]+\.md)\)", text):
        assert f"/workspace/problem/{name}" in files, name
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    assert "cp -r harness/level/firmware/. firmware_seed/" in dockerfile and "cp -r problem_seed/. problem/" in dockerfile
    assert "COPY docker/scripts/entrypoint.sh scripts/" in dockerfile
    if level == 2:
        assert "COPY levels/2/problem/problem.md /problem-l2.md" in dockerfile
        assert 'if [ "${LAB_LEVEL}" = 2 ]; then cp /problem-l2.md /statement/problem.md; fi' in dockerfile
        assert "COPY --from=pick /statement/ problem_seed/" in dockerfile
    # the output files the statement names are the ones the grader writes
    grader = (ROOT / "trusted/tools/grade.py").read_text()
    for name in ("results.json", "report.html", "host_tests.log", "build.log"):
        if name in text:
            assert name in grader, name


@pytest.mark.parametrize("level", [1, 2])
def test_no_check_tolerance_or_matrix_switch_in_the_participants_files(level):
    for path in _image_files(level).values():
        body = path.read_text(errors="replace")
        for phrase in ("TM_RUN_ANYWAY", "+- 5", "1.5 ms", "75 of", "90 of", "at least 90", "at least 75",
                       "+-5", "12 samples"):
            assert phrase not in body, (path.name, phrase)


@pytest.mark.parametrize("level", [1, 2])
def test_the_datasheet_and_statements_say_what_the_tests_of_the_level_need(level):
    text = STATEMENTS[level].read_text()
    header = (STARTERS[level] / "include/tm24.h").read_text()
    for name in re.findall(r"\b(tm24_\w+)\(", header):
        assert name in text, name


@pytest.mark.parametrize("level", [1, 2])
def test_no_file_the_participant_reads_cites_the_design_document(level):
    """The student has the statement and the datasheet, not the SPEC."""
    for path in _image_files(level).values():
        assert not re.search(r"\bSPEC\b", path.read_text(errors="replace")), path


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_says_what_the_ide_user_can_run(level):
    """The IDE's terminal is user coder in a container of its own: no /workspace, no grader.

    tm10-ideuser-l1: a user other than root gets "Permission denied" from the entry point
    on the run image.  The statement therefore names the Run button and the IDE's paths.
    """
    ide = (ROOT / "docker/Dockerfile.ide").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    start = (ROOT / "docker/scripts/start_ide.sh").read_text()
    assert "su - coder" in start and "/workspace" not in ide
    assert "/home/coder/challenge/firmware" in start and "RUNNER_SERVICE=digital-twin" in compose
    text = STATEMENTS[level].read_text()
    assert "Press **Run**" in text and "cannot start the evaluation" in text
    assert "bash ~/challenge/firmware/tests/run.sh" in text and "`~/challenge/output`" in text


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_states_the_processor_budget_and_the_jump(level):
    import grade
    text = " ".join(STATEMENTS[level].read_text().split())
    assert f"Run A may use {grade.LIMITS[(level, 'a')][0]:.0f} s of processor time" in text
    assert f"run B {grade.LIMITS[(level, 'b')][0]:.0f} s" in text
    assert "A run stopped at this limit fails when your firmware used it up:" in text
    assert "the run had not come to half of its virtual time" in text
    assert "your processor was found busy for more than half of the time" in text
    assert "Otherwise it is not judged" in text
    assert "busy more than 60 %" not in text and "busy limit" not in text
    assert ("A run also ends at once, and fails, when your code jumps to an address where the "
            "chip has neither RAM nor flash; the report names the address.") in text
