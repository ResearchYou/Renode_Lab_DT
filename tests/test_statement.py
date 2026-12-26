"""The two statements: section references, terms of the checks, TODO numbers, promised commands."""
from __future__ import annotations

import ast
import random
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "native"))
import checks  # noqa: E402
import suite  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATEMENTS = {1: ROOT / "ide" / "problem" / "problem.md", 2: ROOT / "levels" / "2" / "problem" / "problem.md"}
STARTERS = {1: ROOT / "firmware", 2: ROOT / "levels" / "2" / "firmware"}
PLAIN = set("""
a an the and or not no of in on at to for from by with without into over under than then that this these those
it its is are was were be been being can may must does do did has have had will would should could there their
they them we you your our as if when while which who whom whose what where how why so but also only just more
most less least some any each every all both either neither other another same such one two three four five six
seven eight nine ten out up down off back onto per via appears belongs called cover differs during fewer follows
having instead kept later many meanwhile none nor numbered order owned parsed polling prefix reaching saw serving
size skip starving things took takes reports seen nobody finish problems directory free clear match reaches
counts domain
""".split())
ALLOW = {"02x", "04x", "cg_checks", "check_smoke", "cg_plan", "labkit", "json", "yaml", "validator",
         "instrument", "stop_after", "facts", "findings", "verdict", "verdicts", "py", "t3", "bn", "adus"}


def sections(text: str) -> dict[int, str]:
    parts = re.split(r"^## (\d+)\. .*$", text, flags=re.M)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


@pytest.mark.parametrize("level", [1, 2])
def test_every_section_reference_resolves_to_a_heading(level):
    text = STATEMENTS[level].read_text()
    found = sections(text)
    assert len(found) >= 6
    refs = [int(n) for n in re.findall(r"[Ss]ection (\d+)", text)]
    assert all(n in found for n in refs), sorted(set(refs) - set(found))


def body_strings(path: Path, function_names: set[str]) -> list[str]:
    tree = ast.parse(path.read_text())
    out = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in function_names:
            body = node.body[1:] if node.body and isinstance(node.body[0], ast.Expr) \
                and isinstance(node.body[0].value, ast.Constant) else node.body
            for item in body:
                for inner in ast.walk(item):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        out.append(inner.value)
    return out


def terms() -> set[str]:
    """Every non-plain word of a check message, a check hint or a host-suite case name."""
    strings = body_strings(ROOT / "trusted" / "tools" / "cg_checks.py", {"judge", "_exc", "line_n"})
    strings += body_strings(ROOT / "trusted" / "tools" / "cg_checks_l2.py", {"judge_l2"})
    strings += [row[3] for row in checks.TABLE.values()]
    strings += list(checks.HINTS.values()) + list(checks.EXPECTED_TEXT.values())
    words = set()
    for text in strings:
        words.update(t for t in re.split(r"[^a-zA-Z0-9_]+", text.lower()) if t and not t.isdigit() and len(t) > 1)
    for case in suite.cases(random.Random(1)):
        words.update(t for t in re.split(r"[^a-z0-9]+", case.id.lower()) if t and not t.isdigit() and len(t) > 1)
    return {w for w in words if w not in PLAIN and w not in ALLOW and not re.fullmatch(r"r\d+", w)}


REQUIRED = ["MBAP", "transaction id", "protocol id", "unit id", "PDU", "CRC-16", "T3.5", "T1.5",
            "0xA001", "0xFFFF", "0x0B", "0x0A", "0x06", "0x04", "0x80", "1.75 ms", "860 us",
            "2.0 ms", "300 ms", "2.5 ms", "MB-SL", "RTU", "SCADA", "panel", "RS-485", "Ethernet",
            "split", "silent", "absent", "broken reply", "late reply", "stall", "broadcast",
            "pipeline", "reserved", "tests/run.sh", "entrypoint.sh", "report.html", "results.json",
            "build", "native-tests", "trusted-inputs", "run-completes", "two-clients", "mbap",
            "rtu-request", "bus-timing", "replies", "no-answer", "broken-reply", "own-answer",
            "late-reply", "stalled-client", "reconnect", "queue", "bad-requests"]


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_defines_every_term_of_the_check_messages_and_host_suite(level):
    text = STATEMENTS[level].read_text().lower()
    for term in REQUIRED:
        assert term.lower() in text, (level, term)
    missing = sorted(term for term in terms() if term not in text)
    assert not missing, (level, missing)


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
