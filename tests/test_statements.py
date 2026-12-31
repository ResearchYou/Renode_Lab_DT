"""Each statement names every check of its level; no statement or hint holds a line of a
reference's code or names what the references supervise or rest with."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md"}
PRIMITIVES = ("k_timer", "K_MSEC", "k_cpu_idle", "irq_lock", "k_sleep", "k_sem", "K_NO_WAIT")


def checks(level):
    text = (ROOT / "scenario.yaml").read_text()
    return re.findall(r"  - ([a-z0-9-]+)", re.search(rf"checks_level{level}:\n((?:  - [a-z0-9-]+\n)+)", text)[1])


def code_lines(path):
    """Lines of code long enough to be an answer: no comments, includes or braces."""
    out = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if len(line) >= 16 and not line.startswith(("/*", "*", "#", "//")):
            out.add(line)
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_every_check_is_named(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [c for c in checks(level) if f"`{c}`" not in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_no_line_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text() + (ROOT / f"docs/hints-l{level}.md").read_text()
    given = code_lines(ROOT / "firmware/include/watch.h")
    sources = [*ROOT.glob("reference/*/src/*.c"), *ROOT.glob("reference/alternatives-l*/*/src/*.c")]
    assert sources
    assert [line for p in sources for line in code_lines(p) - given if line in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_names_no_primitive_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [p for p in PRIMITIVES if p in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_eight_hints_or_more_each_naming_a_check(level):
    text = (ROOT / f"docs/hints-l{level}.md").read_text()
    hints = re.split(r"\n(?=## Hint \d+\n)", text)[1:]
    assert len(hints) >= 8 and all(re.match(r"## Hint \d+\n\((all checks|`[a-z-]+`)\)", h) for h in hints)


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_says_what_the_twin_cannot_see(level):
    assert "MPU" in (ROOT / STATEMENT[level]).read_text()


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_says_how_a_run_ends(level):
    plain = " ".join((ROOT / STATEMENT[level]).read_text().split())
    assert ("A run also ends at once, and fails, when your code jumps to an address where the chip has "
            "neither RAM nor flash; the report names the address.") in plain
    assert ("A run stopped by its processor budget fails only when it had done less than half of its planned time; "
            "from half on the lab repeats it and nobody is blamed.") in plain


@pytest.mark.parametrize("level", [1, 2])
def test_the_statements_name_no_internal_document_or_tag(level):
    text = (ROOT / STATEMENT[level]).read_text()
    for word in ("SPEC", "sw18", "docs/", "INSTRUCTOR", "MEASUREMENTS", "TRUSTED"):
        assert word not in text


@pytest.mark.parametrize("level", [1, 2])
def test_the_banks_the_board_does_not_have_are_unregistered(tmp_path, level):
    import sys
    sys.path.insert(0, str(ROOT / "trusted/tools"))
    import gen_resc
    syms = {**{v: (0x08000000, 0x10) for v in gen_resc.RANGES.values()},
            **{f"sw_udf{i}": (0x08000400 + 4 * i, 4) for i in range(8)}}
    plan = tmp_path / "plan.txt"
    plan.write_text("PUMPPLAN 1\nw_us 100\nEND\n", encoding="ascii")
    text = gen_resc.script(elf=tmp_path / "fw.elf", plan=plan, out=tmp_path, syms=syms)
    lines = text.splitlines()
    platform = next(i for i, line in enumerate(lines) if "stm32f4_discovery-kit.repl" in line)
    for bank in ("fsmcBank1", "rom1", "rom2"):
        line = f"sysbus Unregister sysbus.{bank}"
        assert line in lines and lines.index(line) > platform


def test_the_reset_macro_fills_all_the_ram_renode_has(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "trusted/tools"))
    import gen_resc
    syms = {**{v: (0x08000000, 0x10) for v in gen_resc.RANGES.values()},
            **{f"sw_udf{i}": (0x08000400 + 4 * i, 4) for i in range(8)}}
    plan = tmp_path / "plan.txt"
    plan.write_text("PUMPPLAN 1\nw_us 100\nEND\n", encoding="ascii")
    text = gen_resc.script(elf=tmp_path / "fw.elf", plan=plan, out=tmp_path, syms=syms)
    macro = text.split('macro reset "')[1].split('"')[0]
    for name, address in (("fill128.bin", "0x20000000"), ("fill128.bin", "0x20020000"),
                          ("fill64.bin", "0x10000000")):
        assert f"/{name} {address}" in macro
    assert macro.count("fill128.bin") == 2 and macro.count("fill64.bin") == 1


def plain(level):
    return " ".join((ROOT / STATEMENT[level]).read_text().split())


def test_level_1_names_the_clash_and_the_frame_the_reference_reads():
    assert "is `F4`. Do not name a helper `crc8`: Zephyr's `zephyr/sys/crc.h` declares" in plain(1)
    reference = (ROOT / "reference/firmware-l2/src/watch.c").read_text()
    for field in re.findall(r"esf->basic\.\w+", reference):
        assert f"`{field}`" in plain(1)
    assert "esf->basic.xpsr & 0x1ff) != 0" in reference and "low nine bits of `xpsr`" in plain(1)


def test_level_2_says_what_the_limit_of_an_overflow_is_for():
    sys.path.insert(0, str(ROOT / "trusted/model"))
    import watch
    text = plain(2)
    assert f"the pump off within {watch.SAFE_OVF_US} us after the last `DEPTH` line" in text
    assert f"The {watch.SAFE_OVF_US} us of R9 and the {(watch.HANG_US - 2000) // 1000} ms of R10 are for the pump." in text
    assert text.count("(pc, lr, code and context are all 0)") == 3 and "context 0)" not in text
    words = {8: "eight", 9: "nine"}[watch.REC_WORDS]
    took = watch.REC_WORDS * watch.WORD_US / 1000
    assert f"about {took:.1f} ms to write ({words} words of {watch.WORD_US} us)" in text
    assert watch.KIND["silent"] == 5 and "its silent record (kind 5, job 42)" in text


@pytest.mark.parametrize("level", STATEMENT)
def test_a_statement_does_not_point_into_the_graders_tree(level):
    assert "trusted/" not in plain(level) and ".py" not in plain(level)
