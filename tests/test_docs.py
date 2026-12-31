"""The three instructor documents and the hint rows: the evidence table, the hint ladder, the
mutant rows it is tied to, the checks and rules named in hints, and the scenario design."""
import re
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
import parti  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

DOC = yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="ascii"))
CHECKS = list(DOC["checks"])
HINTS = ROOT / "docs" / "hints.md"
HINT_ROWS = ROOT / "docs" / "HINT-ROWS.md"
INSTRUCTOR = ROOT / "docs" / "INSTRUCTOR.md"
SCENARIO = ROOT / "docs" / "SCENARIO.md"
LAST_HINT = {1: 8, 2: 10}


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
    assert len(rows) == 19
    assert all(len(r) == 5 and all(c for c in r) for r in rows), "INSTRUCTOR.md has an empty cell"


def test_t2_hint_ladder_shape_and_length():
    parsed = parse_hints()
    assert set(parsed) == {1, 2}
    for level, hints in parsed.items():
        assert [n for n, _, _ in hints] == list(range(1, LAST_HINT[level] + 1)), (level, [n for n, _, _ in hints])
        for number, _title, body in hints:
            words = len(body.split())
            assert words <= 70, (level, number, words)
            for bad in ("```", ";", "{"):
                assert bad not in body, (level, number, bad)


def test_t3_hint_rows_fly_the_mutants():
    started = time.monotonic()
    rows = parse_hint_rows()
    parsed = parse_hints()
    assert [(r[0], r[1]) for r in rows] == [(lvl, n) for lvl in (1, 2) for n in range(1, LAST_HINT[lvl] + 1)]
    assert [(r[0], r[1]) for r in rows] == [(lvl, n) for lvl in (1, 2)
                                            for n, _, _ in parsed[lvl]]
    seen = {}
    for level, hint, mutant, red, green, _symptom in rows:
        key = (level, mutant)
        assert key not in seen, (level, "two hints share mutant", mutant)
        seen[key] = hint
        checks = parti.CHECKS[level]
        allowed = set(checks) | {"build", "host-tests", "trusted-inputs"}
        assert mutant in parti.policies(level), (level, hint, mutant)
        assert set(red) <= allowed and set(green) <= allowed, (level, hint, mutant)
        assert not set(red) & set(green), (level, hint, mutant)
        failed_rows = []
        for seed in range(1, 11):
            plan = parti.draw(level, seed)
            result = parti.evaluate(parti.fly(plan, parti.policies(level)[mutant]), plan)
            failed_rows.append({c for c, why in result.items() if why})
        for check in red:
            count = sum(check in failed for failed in failed_rows)
            assert count == 10, (f"row level {level} hint {hint} ({mutant}): "
                                 f"`{check}` listed red but failed {count}/10 seeds")
        for check in green:
            count = sum(check not in failed for failed in failed_rows)
            assert count == 10, (f"row level {level} hint {hint} ({mutant}): "
                                 f"`{check}` listed green but passed {count}/10 seeds")
    assert time.monotonic() - started < 60, "T3 took more than a minute"


def test_t4_hints_name_checks_and_rules_of_their_level():
    parsed = parse_hints()
    statements = {1: ROOT / "ide/problem/problem.md", 2: ROOT / "levels/2/problem/problem.md"}
    allowed = {
        1: set(parti.CHECKS[1]) | {"build", "host-tests", "trusted-inputs"},
        2: set(parti.CHECKS[2]) | {"build", "host-tests", "trusted-inputs"},
    }
    for level, hints in parsed.items():
        rules = {int(m) for m in re.findall(r"\bR(\d+)\b",
                                            statements[level].read_text(encoding="ascii"))}
        for number, _title, body in hints:
            for token in re.findall(r"`([^`]+)`", body):
                if token in CHECKS:
                    assert token in allowed[level], (level, number, token)
            for r in re.findall(r"\bR(\d+)\b", body):
                assert int(r) in rules, (level, number, f"R{r}")


def test_t5_scenario_design_document():
    raw = SCENARIO.read_bytes()
    text = raw.decode("ascii")
    words = len(text.split())
    assert 1200 <= words <= 2000, words
    for check in CHECKS:
        assert re.search(rf"(?<![A-Za-z0-9_-]){re.escape(check)}(?![A-Za-z0-9_-])", text), check


def test_t6_hint_rows_agree_with_the_twin():
    """EXPECTED was flown in Renode; a hint must not promise what only the host model shows."""
    text = (ROOT / "trusted/mutations/EXPECTED").read_text(encoding="utf-8")
    for level, hint, mutant, red, green, _symptom in parse_hint_rows():
        flown = parse_expected(text, str(level)).mutants[mutant]
        assert set(red) <= flown.always, (level, hint, mutant, set(red) - flown.always)
        assert not set(green) & (flown.always | flown.sometimes), (level, hint, mutant)
