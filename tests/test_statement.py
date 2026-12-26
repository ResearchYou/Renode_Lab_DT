"""The participant surface holds no answer line and the statement and hints cover the task."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAIG = 30


def long_lines(path: Path) -> set[str]:
    try:
        text = path.read_text()
    except (UnicodeDecodeError, OSError):
        return set()
    return {line.strip() for line in text.splitlines() if len(line.strip()) >= TAIG}


def tree(path: Path) -> list[Path]:
    return [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]


def reference_lines(level: int) -> set[str]:
    paths = list((ROOT / "reference/firmware/src").glob("*.c"))
    if level == 2:
        paths += list((ROOT / "reference/level2/src").glob("*.c"))
    out: set[str] = set()
    for p in paths:
        out |= long_lines(p)
    return out


GIVEN = set()
for path in (ROOT / "trusted/given").rglob("*"):
    if path.is_file():
        GIVEN |= long_lines(path)

LEVEL1 = [ROOT / "firmware", ROOT / "ide/problem/problem.md", ROOT / "docs/hints.md"]
LEVEL2 = [ROOT / "levels/2/firmware", ROOT / "levels/2/problem/problem.md", ROOT / "docs/hints-l2.md"]


def leaks(paths: list[Path], forbidden: set[str]) -> list[str]:
    bad = []
    for top in paths:
        for p in tree(top):
            for line in sorted(long_lines(p) & forbidden):
                bad.append(f"{p.relative_to(ROOT)}: {line}")
    return bad


def test_the_level_1_surface_leaks_no_reference_line():
    # The level 1 starter's own stubs and the statement/hints share no long line with the reference
    # that the given files do not already hold.
    forbidden = (reference_lines(1) | reference_lines(2)) - GIVEN
    assert leaks(LEVEL1, forbidden) == []


def test_the_level_2_surface_leaks_no_level_2_reference_line():
    # The level 1 solution files in levels/2/firmware are the starter's given solution; the new
    # level 2 functions, statement and hints share no long line with reference/level2 outside the
    # given files.
    allowed = GIVEN | reference_lines(1)
    forbidden = reference_lines(2) - allowed
    assert leaks(LEVEL2, forbidden) == []


def test_the_statement_and_hints_have_the_required_shape():
    for path in (ROOT / "ide/problem/problem.md", ROOT / "levels/2/problem/problem.md"):
        text = path.read_text()
        for needed in ("## Story", "## What to write", "## Packet layouts",
                       "## Telecommand checks in order", "## How the run is graded",
                       "## How to run", "## Glossary", "## Discussion questions"):
            assert needed in text, (path, needed)
    for path, count in ((ROOT / "docs/hints.md", 8), (ROOT / "docs/hints-l2.md", 8)):
        headings = [line for line in path.read_text().splitlines() if line.startswith("## Hint ")]
        assert len(headings) >= count, path
