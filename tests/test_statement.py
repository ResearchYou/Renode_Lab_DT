"""Statement checks T1 to T7 for CargoLog: check table, constants, examples E1 to E7, quoted log
lines, terms and forbidden words, every header prototype and enum member, and reference text."""
import gzip
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(KIT))
import cargo  # noqa: E402
import checks  # noqa: E402
import grade  # noqa: E402

STATEMENTS = {
    1: ROOT / "ide" / "problem" / "problem.md",
    2: ROOT / "levels" / "2" / "problem" / "problem.md",
}
DATA = Path(__file__).parent / "data" / "statement"
BENCH = (ROOT / "trusted" / "renode" / "CargoBench.cs").read_text(encoding="utf-8")
WORDS = {3: "three"}
LEVELS = [1, 2]


def text(level):
    return STATEMENTS[level].read_text(encoding="ascii")


def section(body, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    assert m, f"no section {title!r}"
    return m.group(1)


# --- T1: each statement's check table holds exactly the ids the level has, in the report's order,
# with the report's points.

@pytest.mark.parametrize("level", LEVELS)
def test_t1_check_table(level):
    expected = [(cid, checks.TABLE[cid][1]) for cid in checks.ids(level)]
    got = [(m.group(1), int(m.group(2))) for m in
           re.finditer(r"^\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|", section(text(level), "The checks"), re.M)]
    assert got == expected, f"level {level}: got {got}, expected {expected}"
    total = sum(points for _, points in expected)
    assert f"{total} points" in section(text(level), "The checks")


# --- T2: thresholds, times, sizes and limits equal the constants of the code.

def bench(name):
    m = re.search(rf"\b{name} = (\d+)", BENCH)
    assert m, f"CargoBench.cs has no {name}"
    return int(m.group(1))


def header(name):
    m = re.search(rf"#define {name} (\d+)", (ROOT / "firmware/include/cl.h").read_text())
    assert m, f"cl.h has no {name}"
    return int(m.group(1))


def span(us):
    if us >= 1_000_000:
        return f"{us / 1_000_000:g} s"
    if us >= 1000:
        return f"{us / 1000:g} ms"
    return f"{us} us"


def constants(level):
    """(section, pattern that picks the line, the strings the line holds)."""
    assert header("CL_SECTORS") == cargo.SECTORS and header("CL_PAGES_PER_SECTOR") == cargo.SPS
    assert header("CL_PAGE") == cargo.PAGE and header("CL_LPNS") == cargo.LPNS
    assert header("CL_DATA") == cargo.DATA
    silent = bench("GiveUpUs1" if level == 1 else "GiveUpUs2")
    run = bench("RunLimitUs1" if level == 1 else "RunLimitUs2")
    out = [
        ("The chip CN128", r"sectors of", [f"{cargo.SECTORS} sectors", f"{cargo.SPS} pages",
                                           f"{cargo.PAGE} bytes", f"{cargo.PAGES * cargo.PAGE // 1024} KiB"]),
        ("The chip CN128", r"\| `02` ", [f"{cargo.PAGE} data", span(bench("ProgBusyUs")), span(cargo.PROG_MAX)]),
        ("The chip CN128", r"\| `20` ", [span(bench("EraseBusyUs")), span(cargo.ERASE_MAX)]),
        ("The chip CN128", r"\*\*marked\*\*", [f"byte {cargo.MARK_AT}", "page 0", "`FF`"]),
        ("The page format", r"logical page number", ["0..1", f"0..{cargo.LPNS - 1}"]),
        ("The page format", r"sequence number", ["2..5"]),
        ("The page format", r"data bytes", [f"6..{6 + cargo.DATA - 1}", f"{cargo.DATA} data"]),
        ("The page format", r"CRC-32 ", [f"198..201", "0..197"]),
        ("The page format", r"code word over", [f"{cargo.PROT}..{cargo.PROT + 1}", f"0..{cargo.PROT - 1}"]),
        ("The page format", r"the mark", [f"{cargo.ECC_END}..255", f"byte {cargo.MARK_AT}"]),
        ("The rules", r"^\| R1 \|", [f"{cargo.LPNS}"]),
        ("The rules", r"in a row", [span(silent), WORDS[cargo.GIVE_UP]]),
        ("The rules", r"virtual time the bench stops", [span(run)]),
        ("The rules", r"declare ready", [span(bench("ReadyUs"))]),
        ("The rules", r"processor time", [f"{grade.CPU_BUDGET_S[level]:g} s"]),
        ("The rules", r"wall clock", [f"{grade.WALL_LIMIT_S[level]:g} s"]),
    ]
    if level == 2:
        out += [
            ("The rules", r"^\| R12 \|", [span(cargo.ANSWER_LIMIT)]),
            ("The rules", r"^\| R13 \|", [f"{cargo.ERASE_LIMIT}"]),
            ("Flips", r"page programs", [f"{cargo.QUIET}"]),
        ]
    return out


@pytest.mark.parametrize("level", LEVELS)
def test_t2_constants(level):
    body = text(level)
    bad = []
    for title, pattern, values in constants(level):
        lines = [x for x in section(body, title).splitlines() if re.search(pattern, x)]
        for value in values:
            if not any(value in line for line in lines):
                bad.append(f"{title} / {pattern}: {value!r} is not in its line")
    assert not bad, "\n".join(bad)


# --- T3: the examples are recomputed with the functions of cargo.

def examples(body):
    parts = re.split(r"<!-- example (E\d) -->", body)
    return {parts[i]: re.split(r"\n## |\n### |\n<!-- ", parts[i + 1])[0] for i in range(1, len(parts), 2)}


def table_rows(block):
    """The cells of each body row of the markdown tables of a block."""
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in block.splitlines() if line.startswith("|")]
    return [r for i, r in enumerate(rows) if i > 1]


def e_page():
    return cargo.pack(5, 7, bytes(range(cargo.DATA)))


def e1(block):
    rows = table_rows(block)
    seen = []
    for what, word in rows:
        bits = [] if what == "none" else [int(x) for x in re.findall(r"\d+", what)]
        prot = bytearray(cargo.PROT)
        for b in bits:
            prot[b // 8] |= 1 << (b % 8)
        assert word == f"`{cargo.ecc(bytes(prot)):04X}`", f"E1: {what}: {word}"
        seen.append(tuple(bits))
    assert seen == [(), (0,), (1,), (0, 1), (4,), (1983,)], f"E1: rows {seen}"


def e2(block):
    rows = table_rows(block)
    assert [int(r[0]) for r in rows] == [0, 1, 2, 3, 4, 5, 6, 1983], "E2: rows"
    for bit, position in rows:
        assert int(position) == cargo.POS[int(bit)], f"E2: bit {bit}: {position}"


def e3(block):
    page = e_page()
    lines = re.findall(r"^([0-9a-f]{4}):((?: [0-9A-F]{2}){16})$", block, re.M)
    assert [int(a, 16) for a, _ in lines] == [0, 192, 240], "E3: the rows 0, 192 and 240"
    for address, hexes in lines:
        at = int(address, 16)
        assert bytes.fromhex(hexes) == page[at:at + 16], f"E3: the row at {address}"


def e4(block):
    rows = table_rows(block)
    assert len(rows) == 4, "E4: four calls"
    haves = []
    for call, result in rows:
        m = re.fullmatch(r"`cl_newer\((\d+), (true|false), (\d+)\)`", call)
        assert m, f"E4: {call}"
        seq, have, have_seq = int(m[1]), m[2] == "true", int(m[3])
        assert not have or 0 < abs(seq - have_seq) < 1 << 31, f"E4: {call} is not judged"
        # the depot takes the second of two copies only if its number is higher
        pages = [cargo.pack(0, have_seq, bytes(cargo.DATA))] if have else []
        pages.append(cargo.pack(0, seq, bytes(cargo.DATA)))
        newer = cargo.newest(pages)[0][0] == len(pages) - 1
        assert result == str(newer).lower(), f"E4: {call}: {result}"
        haves.append(have)
    assert False in haves, "E4: one call with have false"


def e5(block):
    names = {"blank": "CL_BLANK", "good": "CL_GOOD", "bad": "CL_BAD"}
    rows = table_rows(block)
    assert [r[0] for r in rows] == ["blank", "packed", "one flip", "two flips", "cut", "cut late"], "E5: six pages"
    for name, words, returns in rows:
        page = bytearray(b"\xff" * cargo.PAGE if name == "blank" else e_page())
        flips = re.findall(r"bit (\d) of byte (\d+)", words)
        assert len(flips) == {"one flip": 1, "two flips": 2}.get(name, 0), f"E5: {name}: {words}"
        for bit, byte in flips:
            page[int(byte)] ^= 1 << int(bit)
        if name.startswith("cut"):
            n = int(re.search(r"first (\d+) bytes", words)[1])
            assert n == {"cut": 100, "cut late": 249}[name], f"E5: {name}: {words}"
            page[n:] = b"\xff" * (cargo.PAGE - n)
        want = {names[cargo.check(bytes(page))[0]]}
        if name == "cut late":      # the row says why: one flip named, put right in bytes 0..201
            assert cargo.correct(bytes(page))[0] == "corrected"
            assert cargo.crc(bytes(page[:198])) == int.from_bytes(page[198:202], "little")
        if name == "two flips":
            want |= {"CL_BAD", "CL_GOOD"}
        assert set(re.findall(r"`(CL_\w+)`", returns)) == want, f"E5: {name}: {returns}"


@pytest.mark.parametrize("level", LEVELS)
def test_t3_examples(level):
    found = examples(text(level))
    want = ["E1", "E2", "E3", "E4", "E5", "E6"] + (["E7"] if level == 2 else [])
    assert sorted(found) == want, f"level {level}: examples {sorted(found)}"
    for name, fn in (("E1", e1), ("E2", e2), ("E3", e3), ("E4", e4), ("E5", e5)):
        try:
            fn(found[name])
        except (ValueError, IndexError, TypeError, KeyError) as error:
            raise AssertionError(f"{name}: cannot be read: {error}") from error


# --- T4: every quoted log line is a line of a flown log, in the file's order.

def flown(name):
    with gzip.open(DATA / f"{name}_s1.cargo.log.gz", "rt", encoding="ascii") as f:
        return f.read().splitlines()


def log_blocks(body):
    blocks = [b.splitlines() for b in re.findall(r"^```[a-z]*\n(.*?)^```", body, re.M | re.S)]
    return [b for b in blocks if any(re.match(r"\d+ [A-Z]+", x) for x in b)]


def in_order(block, lines):
    rest = iter(lines)
    return all(any(line == other for other in rest) for line in block)


@pytest.mark.parametrize("level", LEVELS)
def test_t4_log_lines(level):
    body = text(level)
    logs = [flown("ref1"), flown("ref2")]
    blocks = log_blocks(body)
    assert blocks
    for block in blocks:
        assert any(in_order(block, log) for log in logs), f"not the lines of a flown log: {block}"
    found = examples(body)
    own = logs[level - 1]
    e6 = log_blocks(found["E6"])[0]
    assert in_order(e6, own), "E6: not from this level's log"
    for kind in ("REQ", "PROG", "CUT", "BOOT", "READY", "ANS"):
        assert any(x.split()[1] == kind for x in e6), f"E6: no {kind} line"
    if level == 2:
        e7 = log_blocks(found["E7"])[0]
        assert in_order(e7, own), "E7: not from this level's log"
        assert any("PDONE" in x and x.endswith("fail=1") for x in e7), "E7: no failed program"
        assert any("PROG" in x and "mark=1" in x for x in e7), "E7: no mark"
        assert any(" ANS " in x for x in e7), "E7: no answer"
    kinds = {x.split()[1] for block in blocks for x in block}
    assert kinds >= {"MODEL", "REQ", "ANS", "PROG", "PDONE", "ERASE", "EDONE", "FLIP", "CUT",
                     "BOOT", "READY", "STAMP", "END"}, f"a kind of line is not shown: {kinds}"


# --- T5: terms, plain ASCII and words that must not be there.

TERMS = ["logical page", "physical page", "sector", "erase", "program", "blank", "live page",
         "stale page", "map", "sequence number", "mark", "factory-bad sector", "power cut",
         "cold start", "mount", "acknowledged write", "flip", "code word", "depot"]
TERMS2 = ["collection", "victim", "spare sector", "fail bit", "retire"]
USE = {"erase": r"eras(e|es|ed|ing)", "program": r"program(s|med|ming)?", "flip": r"flip(s|ped)?",
       "mark": r"mark(s|ed)?", "mount": r"mount(s|ed|ing)?", "retire": r"retire(s|d)?"}


@pytest.mark.parametrize("level", LEVELS)
def test_t5_terms_and_words(level):
    body = STATEMENTS[level].read_bytes().decode("ascii")
    terms = TERMS + (TERMS2 if level == 2 else [])
    defined = re.findall(r"^- \*\*([^*]+)\*\*", section(body, "Terms"), re.M)
    assert [t for t in terms if t not in defined] == [], "terms without a line"
    before = body[body.index("\n## What you get"):body.index("\n## Terms")]
    early = [t for t in terms if re.search(rf"\b{USE.get(t, t + 's?')}\b", before, re.I)]
    assert early == [], f"used before Terms: {early}"
    assert "next build step" not in body
    plain = body.replace("`TODO(level 2)`", "") if level == 2 else body
    assert "TODO" not in plain
    if level == 1:
        for cid in checks.ONLY_LEVEL_2:
            assert f"`{cid}`" not in body, f"level 2 check {cid} in level 1"
        assert not re.search(r"\bR1[0-3]\b", body), "a level 2 rule in level 1"


# --- T6: every prototype of the headers is in a table, every enum member is explained.

def headers():
    return "".join((ROOT / "firmware" / "include" / n).read_text() for n in ("cl.h", "cl_pure.h"))


@pytest.mark.parametrize("level", LEVELS)
def test_t6_prototypes_and_enums(level):
    lines = text(level).splitlines()
    rows = [x for x in lines if x.startswith("|")]
    code = re.sub(r"/\*.*?\*/", "", headers(), flags=re.S)
    protos = re.findall(r"^(?:void|bool|uint16_t|enum \w+)\s+cl_\w+\([^;{]*\)(?=;)", code, re.M)
    assert len(protos) == 12, f"the headers hold {len(protos)} prototypes"
    for proto in protos:
        assert any(f"`{proto}`" in row for row in rows), f"not in a table: {proto}"
    members = [m for body in re.findall(r"enum \w+ \{([^}]*)\}", code)
               for m in re.findall(r"CL_\w+", body)]
    assert len(members) == 11
    for member in members:
        assert any(x.startswith((f"| `{member}` |", f"- `{member}`")) and len(x.split()) >= 7
                   for x in lines), f"{member} is not explained"


# --- T7: no line of a reference, and no number of spare sectors.

def squeeze(s):
    return " ".join(s.split())


def own_files(level):
    """What the student of a level has in hand: the given files and the starter."""
    paths = [p for p in (ROOT / "firmware").rglob("*") if p.is_file()]
    if level == 2:
        paths += [p for p in (ROOT / "levels" / "2" / "firmware").rglob("*") if p.is_file()]
    return squeeze(" ".join(p.read_text(errors="replace") for p in paths))


@pytest.mark.parametrize("level", LEVELS)
def test_t7_no_answer(level):
    body = squeeze(text(level))
    given = own_files(level)
    for path in sorted((ROOT / "reference").rglob("*.[ch]")):
        for line in path.read_text().splitlines():
            line = squeeze(line)
            if len(line) > 30 and line not in given:
                assert line not in body, f"a line of {path.name}: {line}"
    number = r"([2-9]|\d\d+|two|three|four|five|six|seven|eight)"
    assert not re.search(rf"\b{number}\b(\W+\w+){{0,2}}\W+spare\b", body, re.I)
    assert not re.search(rf"\bspare( sectors?)?\W+(\w+\W+){{0,3}}{number}\b", body, re.I)
    assert not re.search(r"\bspare sectors? (is|are) enough\b", body, re.I)
