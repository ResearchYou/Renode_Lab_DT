"""The three instructor documents and the hint rows: the evidence table, the hint ladder, the
mutant rows it is tied to, the checks and rules named in hints, and the scenario design."""
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import checks  # noqa: E402
import link  # noqa: E402

DOC = yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="ascii"))
CHECKS = list(DOC["checks"])
HINTS = ROOT / "docs" / "hints.md"
HINT_ROWS = ROOT / "docs" / "HINT-ROWS.md"
INSTRUCTOR = ROOT / "docs" / "INSTRUCTOR.md"
SCENARIO = ROOT / "docs" / "SCENARIO.md"


def parse_hints():
    """{level: [(number, title, body), ...]} from docs/hints.md."""
    text = HINTS.read_text(encoding="ascii")
    parts = re.split(r"^# Level (\d+)\s*$", text, flags=re.M)
    assert parts[0].strip() == ""
    out = {}
    for i in range(1, len(parts), 2):
        level = int(parts[i])
        chunks = re.split(r"^## Hint (\d+): (.*)$", parts[i + 1], flags=re.M)
        assert chunks[0].strip() == ""
        hints = []
        for j in range(1, len(chunks), 3):
            hints.append((int(chunks[j]), chunks[j + 1].strip(), chunks[j + 2].strip()))
        out[level] = hints
    return out


def instructor_table():
    text = INSTRUCTOR.read_text(encoding="ascii")
    match = re.search(r"^## Evidence: who writes it\s*$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    assert match, "INSTRUCTOR.md has no 'Evidence: who writes it' section"
    rows = []
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    assert rows and len(rows[0]) == 5, rows[:1]
    return rows[1:]


def parse_hint_rows():
    """[(level, hint, mutant, red checks, green checks, symptom)] from docs/HINT-ROWS.md."""
    rows = []
    for line in HINT_ROWS.read_text(encoding="ascii").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells[0] in ("Level", "---:") or set(cells[0]) <= set("-: "):
            continue
        assert len(cells) == 6, cells
        level, hint = int(cells[0]), int(cells[1])
        mutant = cells[2].strip("`")
        red = re.findall(r"`([a-z-]+)`\s+10/10", cells[3])
        assert red, cells[3]
        assert len(red) == cells[3].count("10/10"), cells[3]
        green = re.findall(r"`([a-z-]+)`", cells[4])
        assert green, cells[4]
        rows.append((level, hint, mutant, red, green, cells[5]))
    return rows


def test_t1_instructor_evidence_table_matches_the_checks():
    rows = instructor_table()
    assert [r[0].strip("`") for r in rows] == CHECKS, "INSTRUCTOR.md check ids differ from scenario.yaml"
    assert len(rows) == 18
    assert all(len(r) == 5 and all(c for c in r) for r in rows), "INSTRUCTOR.md has an empty cell"


def test_t2_hint_ladder_shape_and_length():
    parsed = parse_hints()
    assert set(parsed) == {1, 2}
    for level, hints in parsed.items():
        assert [n for n, _, _ in hints] == list(range(1, 9)), (level, [n for n, _, _ in hints])
        for number, _title, body in hints:
            words = len(body.split())
            assert words <= 70, (level, number, words)
            for bad in ("```", ";", "{"):
                assert bad not in body, (level, number, bad)


def test_t3_hint_rows_fly_the_mutants(monkeypatch):
    rows = parse_hint_rows()
    parsed = parse_hints()
    assert [(r[0], r[1]) for r in rows] == [(lvl, n) for lvl in (1, 2) for n in range(1, 9)]
    assert [(r[0], r[1]) for r in rows] == [(lvl, n) for lvl in (1, 2)
                                            for n, _, _ in parsed[lvl]]
    seen = {}
    for level, hint, mutant, red, green, _symptom in rows:
        key = (level, mutant)
        assert key not in seen, (level, "two hints share mutant", mutant)
        seen[key] = hint
        allowed = set(link.CHECKS1 + (link.CHECKS2 if level == 2 else ()))
        assert set(red) <= allowed and set(green) <= allowed, (level, hint, mutant)
        assert not set(red) & set(green), (level, hint, mutant)
        old = link.T1
        if level == 1:
            link.T1 = 10**9
        try:
            failed_rows = []
            for seed in range(1, 11):
                plan = link.draw(level, seed)
                result, _meas, _verdict = link.evaluate(link.fly(plan, mutant), plan)
                failed_rows.append({c for c, why in result.items() if why})
        finally:
            link.T1 = old
        for check in red:
            count = sum(check in failed for failed in failed_rows)
            assert count == 10, (f"row level {level} hint {hint} ({mutant}): "
                                 f"`{check}` listed red but failed {count}/10 seeds")
        for check in green:
            count = sum(check not in failed for failed in failed_rows)
            assert count == 10, (f"row level {level} hint {hint} ({mutant}): "
                                 f"`{check}` listed green but passed {count}/10 seeds")


def test_t4_hints_name_checks_and_rules_of_their_level():
    parsed = parse_hints()
    statements = {1: ROOT / "ide/problem/problem.md", 2: ROOT / "levels/2/problem/problem.md"}
    for level, hints in parsed.items():
        allowed_checks = set(checks.ids(level)) | {"trusted-inputs"}
        rules = {int(m) for m in re.findall(r"\bR(\d+)\b",
                                            statements[level].read_text(encoding="ascii"))}
        for number, _title, body in hints:
            for token in re.findall(r"`([^`]+)`", body):
                if token in CHECKS:
                    assert token in allowed_checks, (level, number, token)
            for r in re.findall(r"\bR(\d+)\b", body):
                assert int(r) in rules, (level, number, f"R{r}")


def test_t5_scenario_design_document():
    raw = SCENARIO.read_bytes()
    raw.decode("ascii")
    text = raw.decode("ascii")
    words = len(text.split())
    assert 1200 <= words <= 2000, words
    for check in CHECKS:
        assert re.search(rf"(?<![A-Za-z0-9_-]){re.escape(check)}(?![A-Za-z0-9_-])", text), check