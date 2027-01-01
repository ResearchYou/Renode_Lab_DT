"""docs/hints.md: two ladders, and every symptom a hint names is what a flown row with that fault shows."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from test_mutants import EXPECTED, parse_expected

ROW = re.compile(r"\| ([12]) \| (\d+) \| `(\w+)` \| (.+) \|")


def ladders():
    text = (ROOT / "docs/hints.md").read_text(encoding="utf-8")
    parts = re.split(r"^# Level (\d)$", text, flags=re.M)[1:]
    return {int(level): dict((int(n), body) for n, body in
                             re.findall(r"^## Hint (\d+): [^\n]+\n(.*?)(?=^## |\Z)", part, flags=re.M | re.S))
            for level, part in zip(parts[::2], parts[1::2])}


def rows():
    return [(int(m[1]), int(m[2]), m[3], set(re.findall(r"`([\w-]+)`", m[4])))
            for m in map(ROW.fullmatch, (ROOT / "docs/HINT-ROWS.md").read_text(encoding="utf-8").splitlines()) if m]


def test_at_least_six_hints_a_level_numbered_in_order():
    for level, hints in ladders().items():
        assert list(hints) == list(range(1, len(hints) + 1)) and len(hints) >= 6, level


def test_every_symptom_is_what_the_row_shows():
    found = rows()
    expected = {level: parse_expected(EXPECTED.read_text(), str(level)).mutants for level in (1, 2)}
    assert len(found) >= 20
    for level, hint, name, named in found:
        text = ladders()[level][hint]
        always = set(expected[level][name].always)
        assert named <= always, (level, hint, name, named - always)
        if hint != 1:
            assert any(f"`{check}`" in text for check in named), (level, hint, name)
