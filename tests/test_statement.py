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


def test_both_statements_say_how_a_run_ends():
    jump = ("A run also ends at once, and fails, when your code jumps to an address where the chip "
            "has neither RAM nor flash; the report names the address.")
    limit = ("A run stopped at this limit fails when your firmware used it up: less than a quarter "
             "of the run was reached")
    reset = "When your program resets the chip, it starts again from the beginning from flash."
    for path, budget in ((ROOT / "ide/problem/problem.md", "320 s"),
                         (ROOT / "levels/2/problem/problem.md", "480 s")):
        text = path.read_text()
        assert jump in text, path
        assert limit in text, path
        assert "busy more than 60 % of the virtual time so far" in text, path
        assert f"may use {budget} of processor time" in text, path
        assert reset in text, path


def test_the_R3_timeline_is_at_most_eight_lines_and_matches_checks():
    import check_run
    for path in (ROOT / "ide/problem/problem.md", ROOT / "levels/2/problem/problem.md"):
        text = path.read_text()
        block = text.split("R3 timeline (", 1)[1].split("```", 2)[1].strip().splitlines()
        assert 1 <= len(block) <= 8, (path, len(block))
        joined = " ".join(block)
        for token in ("48", "50", "100 ms", "200 ms", "300 ms", "450 ms", "550 ms", "150 ms", "202 ms"):
            assert token in joined, (path, token)
        assert check_run.AGE_MS == 300 and check_run.CHAIN_MS == 202


def test_level_2_statement_gives_the_wishes_of_the_persona_round():
    text = (ROOT / "levels/2/problem/problem.md").read_text()
    assert "`eclipse_entry_ds` is in tenths of a bench second (0.1 s units): 200 means 20.0 s" in text
    assert "Battery capacity is 7.6 to 8.4 Wh." in text
    assert "Worked example of the units" in text and "17.5 points" in text and "`soc = 120`" in text
    assert "leaves `generation` at 0" in text and "the first store writes generation 1" in text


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


def hk_table_after_service(statement: str) -> tuple[int, int]:
    """(number of bytes after the service byte, last packet byte) from the statement's HK table."""
    import re
    block = statement.split("Telemetry housekeeping HK (17 bytes, computer to radio):", 1)
    assert len(block) == 2, "no HK packet layout table in the statement"
    rows: list[str] = []
    for line in block[1].splitlines():
        if line.startswith("|"):
            if "---" not in line:
                rows.append(line)
        elif rows:
            break
    service_row = next(r for r in rows if "| service |" in r)
    service = int(service_row.split("|")[1].strip())
    last_row = next(r for r in rows if "last accepted counter" in r)
    last = int(last_row.split("|")[1].strip().split("-")[-1])
    total = int(re.search(r"HK \((\d+) bytes", statement).group(1))
    assert last == total - 1 and service == 6
    return total - service - 1, last


def reference_hk_fill_bytes() -> int:
    import re
    text = (ROOT / "reference/firmware/src/housekeeping.c").read_text()
    body = re.search(r"void hk_fill\([^)]*\)\s*\{(.*?)\n\}", text, re.S).group(1)
    indices = {int(m) for m in re.findall(r"out\[(\d+)\]\s*=", body)}
    assert indices == set(range(len(indices))), f"hk_fill writes non-contiguous offsets {sorted(indices)}"
    return len(indices)


def test_hk_fill_byte_count_and_packet_bytes_match_the_hk_table_and_reference():
    import re
    text = (ROOT / "ide/problem/problem.md").read_text()
    m = re.search(r"`hk_fill` writes the (\d+) bytes of a housekeeping packet that follow the service byte "
                  r"\(packet bytes (\d+) to (\d+)\)", text)
    assert m is not None, "the statement does not say which bytes after the service byte hk_fill writes"
    count, first, last = int(m[1]), int(m[2]), int(m[3])
    table_count, table_last = hk_table_after_service(text)
    assert count == table_count, (count, table_count)
    assert (first, last) == (7, table_last), ((first, last), (7, table_last))
    assert count == reference_hk_fill_bytes(), (count, reference_hk_fill_bytes())


def obc_init_start_mode() -> int:
    import re
    text = (ROOT / "firmware/src/main.c").read_text()
    init = re.search(r"void obc_init\(void\)\s*\{(.*?)\n\}", text, re.S).group(1)
    before_load = init.split("record_load", 1)[0]
    m = re.search(r"modes\.mode\s*=\s*MODE_(\w+)\s*;", before_load)
    assert m is not None, "obc_init sets no mode before record_load"
    return {"SAFE": 0, "DETUMBLE": 1, "NOMINAL": 2}[m[1]]


def test_the_housekeeping_table_says_switches_come_from_the_last_eps_report():
    for path in (ROOT / "ide/problem/problem.md", ROOT / "levels/2/problem/problem.md"):
        rows = [line for line in path.read_text().splitlines() if line.startswith("| 11 | switches |")]
        assert len(rows) == 1, path
        row = rows[0]
        assert "last EPS report" in row and "not the mode table" in row and "0x200 request" in row, row
    housekeeping = (ROOT / "reference/firmware/src/housekeeping.c").read_text()
    assert "out[4] = in->switches;" in housekeeping
    main = (ROOT / "trusted/given/src/main.c").read_text()
    assert "in.switches = (uint8_t)((f->data[1] >> 1) & 7u);" in main
    modules = (ROOT / "tests/native/test_modules.py").read_text()
    assert "hk_fill(out, ctypes.byref(Inputs(soc=111, sun=True, switches=5, rate_x100=0x1234))" in modules


def test_the_telecommand_section_states_the_output_fields_are_filled_before_any_check_returns():
    for path in (ROOT / "ide/problem/problem.md", ROOT / "levels/2/problem/problem.md"):
        text = path.read_text()
        section = text.split("## Telecommand checks in order", 1)[1].split("\n## ", 1)[0]
        assert "Before any check returns, when at least 12 bytes arrived" in section, path
        assert "out->counter" in section and "out->opcode" in section and "out->arg" in section
        for case in ("tc-bad-length-short", "tc-bad-length-long", "tc-bad-length-field",
                     "tc-bad-apid", "tc-bad-apid-and-mac", "tc-bad-length-tiny"):
            assert f"`{case}`" in section, (path, case)
    import random
    import sys
    sys.path.insert(0, str(ROOT / "trusted/native"))
    import suite
    cases = {c.id: c for c in suite.cases(1, random.Random(2))}
    for case in ("tc-bad-length-short", "tc-bad-length-long", "tc-bad-length-field",
                 "tc-bad-apid", "tc-bad-apid-and-mac"):
        assert cases[case].expect[1] != 0 and cases[case].expect[2:] == (0, 0, cases[case].expect[4])
    assert callable(cases["tc-bad-length-tiny"].expect)


def test_the_planner_paragraph_gives_the_measured_passing_range():
    text = (ROOT / "levels/2/problem/problem.md").read_text()
    for kind, passing in (("the eclipse with the payload off**", "a reserve from 8 to 24 points passes"),
                          ("with the payload running**", "a reserve from 4 to 18 points passes"),
                          ("reported charge now with `needed`**", "a reserve from 2 to 10 points passes")):
        line = next(line for line in text.splitlines() if kind in line)
        assert passing in line
    hint = (ROOT / "docs/hints-l2.md").read_text()
    assert "8 to 24 points" in hint and "4 to 18 points pass" in hint and "2 to 10 points" in hint


def test_main_starts_in_the_mode_the_statement_names():
    import re
    code_mode = obc_init_start_mode()
    for path in (ROOT / "ide/problem/problem.md", ROOT / "levels/2/problem/problem.md"):
        text = path.read_text()
        m = re.search(r"The given `main\.c` starts the computer in (SAFE|DETUMBLE|NOMINAL) \(mode (\d+)\)\.", text)
        assert m is not None, f"{path.relative_to(ROOT)} does not name the mode the given main.c starts in"
        stated = {"SAFE": 0, "DETUMBLE": 1, "NOMINAL": 2}[m[1]]
        assert stated == int(m[2]) == code_mode, (path.relative_to(ROOT), stated, int(m[2]), code_mode)
