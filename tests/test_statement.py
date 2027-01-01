"""Statement checks T1 to T7 for RailLock: check table, constants, examples E1 to E5, quoted
log lines, terms and forbidden words, every header prototype and enum member, and reference text."""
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
import yard  # noqa: E402
import checks  # noqa: E402
import grade  # noqa: E402

STATEMENTS = {
    1: ROOT / "ide" / "problem" / "problem.md",
    2: ROOT / "levels" / "2" / "problem" / "problem.md",
}
DATA = Path(__file__).parent / "data" / "statement"
HEADER = ROOT / "firmware" / "include" / "rl.h"
LEVELS = [1, 2]

# The contract, section 3, word for word: the sentence on the processor budget.
CONTRACT_BUDGET = (
    "A run stopped at this limit fails when your firmware used it up: less than a quarter of "
    "the run was reached (a loop that reads a register or the clock again and again slows the "
    "emulation that much, also when it is short), your processor was found busy for more than "
    "half of the time, or the run got stuck later in a loop that never sleeps, for example one "
    "of resets. Otherwise it is not judged: the grading machine was probably busy, so run it "
    "again."
)

# The terms text the brief gives verbatim for level 1, also present in level 2.
BRIEF_TERMS = [
    "- **Section**: a stretch of track. There are six: AW, T1, M, L, T2 and AE. Two trains must never be in the same section.",
    "- **Track circuit**: the input that tells whether a section is free. It reads 1 when the section is free and 0 when a train is in it. A broken wire also reads 0, so a fault looks like a train.",
    "- **Free, occupied**: what the section's track circuit reads, 1 or 0.",
    "- **Points**: the place where a track forks, moved by a machine. P1 lies in section T1, P2 in section T2.",
    "- **Normal, reverse**: the two positions of points. Normal leads to the main track M, reverse to the loop L.",
    "- **Drive**: the output that makes the machine move the points. A second output, the direction, says to which position.",
    "- **Detection**: two inputs for each points machine, one for each position. The input of a position is 1 when the points lie there firmly. Both are 0 while the points move, and when the machine has a fault.",
    "- **Signal**: a lamp that tells the driver to go or to wait. Its pin is 1 for green and 0 for red. All six are red after a start.",
    "- **Route**: one of the eight ways through the yard in the route table. It begins at a signal and owns two sections.",
    "- **Set a route**: accept a request for it. From then on the route holds its two sections, until it is released.",
    "- **Release**: the route no longer holds a section. At level 1 both sections are released together.",
    "- **Conflict**: two routes conflict when they share a section. They must never be set at the same time.",
    "- **Approach section**: the section in front of the route's signal. The train that will use the route waits there.",
    "- **Proved**: a set route is proved when its points are detected in the position it needs and both its sections are free. Only then may its signal be green.",
    "- **Panel**: a register with one bit for each section. The bit is 1 while a set route holds the section.",
    "- **Desk, request, answer**: the desk asks for a route with a numbered request; your firmware answers it with the same number.",
    "- **Look**: one pass of your code over the inputs and the desk.",
    "- **Braking point**: the place 1 s before a signal. A train that sees red there stops at the signal; a train that is already past it cannot stop any more.",
]


def text(level):
    return STATEMENTS[level].read_bytes().decode("ascii")


def section(body, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    assert m, f"no section {title!r}"
    return m.group(1)


def rl_define(name):
    m = re.search(rf"#define {name} (\d+)", HEADER.read_text(encoding="ascii"))
    assert m, f"rl.h has no {name}"
    return int(m.group(1))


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


# --- T2: thresholds, times and limits equal the constants of yard.py, rl.h and grade.py.

def constants(level):
    """(section, pattern that picks the row, strings the row holds)."""
    assert rl_define("RL_ROUTES") == 8 and rl_define("RL_POINTS") == 2
    assert rl_define("RL_SECTIONS") == 6 and rl_define("RL_SIGNALS") == 6
    answer_us = rl_define("RL_ANSWER_US")
    green_off = rl_define("RL_GREEN_OFF_US")
    drive_off = rl_define("RL_DRIVE_OFF_US")
    timeout = rl_define("RL_TIMEOUT_US")
    lock_us = rl_define("RL_CANCEL_LOCK_US")
    free_us = rl_define("RL_FREE_US")
    assert timeout == yard.POINT_TIMEOUT_US and lock_us == yard.CANCEL_LOCK_US
    assert free_us == yard.DEBOUNCE_FREE_US and answer_us == yard.ANSWER_AT_ONCE_US
    assert green_off == yard.GREEN_OFF_US and drive_off == yard.DRIVE_OFF_US
    budget = grade.CPU_BUDGET_S[level]
    wall = 3 * budget
    busy = round(grade.BUSY_LIMIT * 100)
    slice_s = grade.gen_resc.RUN_US / grade.MARK_SLICES / 1e6
    failed = (f"{yard.POINT_TIMEOUT_US / 1e6:.1f} to "
              f"{(yard.POINT_TIMEOUT_US + yard.ANSWER_AT_ONCE_US) / 1e6:.1f} s")
    lock = (f"{yard.CANCEL_LOCK_US / 1e6:.1f} to "
            f"{(yard.CANCEL_LOCK_US + yard.CANCEL_LOCK_DUE_US) / 1e6:.1f} s")
    debounce = (f"{yard.DEBOUNCE_FREE_US / 1e6:.1f} to "
                f"{(yard.DEBOUNCE_FREE_US + yard.DEBOUNCE_DUE_US) / 1e6:.1f} s")
    out = [
        ("The yard", r"routes", ["8", "6 sections", "2 points", "6 signals"]),
        ("The yard", r"point travel|takes", [f"{yard.POINT_MIN_US / 1e6:g} to "
                                             f"{yard.POINT_MAX_US / 1e6:g} s"]),
        ("The yard", r"conflict", ["14", "28"]),
        ("Trains", r"length", [f"{yard.LEN_MIN:g}..{yard.LEN_MAX:g}", f"{yard.LEN_MIN:g}",
                               f"{yard.LEN_MAX:g}"]),
        ("Trains", r"section|speed", [f"{yard.SECTION_MIN_US / 1e6:g}.."
                                      f"{yard.SECTION_MAX_US / 1e6:g} s"]),
        ("Trains", r"braking point", ["1 s"]),
        ("Trains", r"start", ["1.0 to 2.0 s"]),
        ("The pins and the desk", r"answer", [f"{answer_us // 1000} ms"]),
        ("The pins and the desk", r"failed", [failed]),
        ("The pins and the desk", r"RL_TIMEOUT_US|without an answer|10 s", ["10 s"]),
        ("The pins and the desk", r"in a row", [f"{yard.GIVE_UP} in a row"]),
        ("The pins and the desk", r"green", [f"{green_off // 1000} ms"]),
        ("The pins and the desk", r"drive", [f"{drive_off // 1000} ms"]),
        ("The pins and the desk", r"panel|LOCKS", [f"{yard.PANEL_US // 1000} ms"]),
        ("The pins and the desk", r"STAMP", [f"{yard.STAMP_US // 1000} ms"]),
        ("The pins and the desk", r"cap|120", [f"{yard.RUN_CAP_US // 1_000_000} s"]),
        ("The pins and the desk", r"processor time", [f"{budget:g} s"]),
        ("The pins and the desk", r"wall", [f"{wall:g} s"]),
        ("The pins and the desk", r"busy", [f"{busy} %"]),
        ("The pins and the desk", r"pace|mark", [f"{grade.MARK_SLICES} pace marks",
                                                 f"{slice_s:g} s"]),
        ("The rules", r"^\|\s*R1\s*\|", [failed, f"{answer_us // 1000} ms",
                                    f"{green_off // 1000} ms", f"{drive_off // 1000} ms"]),
        ("The rules", r"^\|\s*R2\s*\|", [f"{drive_off // 1000} ms"]),
        ("The rules", r"^\|\s*R3\s*\|", [f"{green_off // 1000} ms"]),
        ("The rules", r"^\|\s*R8\s*\|", [f"{yard.GREEN_PROVED_US / 1e6:g} s",
                                    f"{yard.GREEN_REQUEST_US / 1e6:g} s"]),
        ("The rules", r"^\|\s*R11\s*\|", [f"{yard.RUN_CAP_US // 1_000_000} s",
                                     f"{yard.STAMP_US // 1000} ms"]),
        ("The rules", r"^\|\s*R13\s*\|", [f"{yard.PANEL_US // 1000} ms"]),
        ("The rules", r"point fault|PFAULT", [f"{yard.FAULT_LEAD_US // 1000} ms",
                                             f"{yard.POINT_FAULT_US / 1e6:g} s"]),
        ("The rules", r"Free|after proof|0\.9", [f"{yard.WAIT_BEFORE_GREEN_US // 1000} ms"]),
        ("The rules", r"shortest|at least|100 ms", [f"{yard.REACT_US // 1000} ms"]),
        ("The checks", r"20 ms", [f"{yard.SCAN_TOL_US // 1000} ms"]),
    ]
    if level == 2:
        out += [
            ("The pins and the desk", r"cancel lock", [f"{lock_us // 1_000_000} s", lock]),
            ("The pins and the desk", r"free rule|1 s free", [f"{free_us // 1_000_000} s",
                                                             debounce]),
            ("The rules", r"^\|\s*R6\s*\|", [f"{yard.DEBOUNCE_FREE_US // 1_000_000} s", debounce]),
            ("The rules", r"^\|\s*R7\s*\|", [f"{yard.CANCEL_LOCK_US // 1_000_000} s", lock,
                                        f"{yard.GREEN_OFF_US // 1000} ms"]),
        ]
    return out


@pytest.mark.parametrize("level", LEVELS)
def test_t2_constants(level):
    body = text(level)
    contract = " ".join(CONTRACT_BUDGET.split())
    pins = " ".join(section(body, "The pins and the desk").split())
    assert contract in pins, "the contract's processor-budget sentence is not in the statement word for word"
    bad = []
    for title, pattern, values in constants(level):
        lines = [x for x in section(body, title).splitlines() if re.search(pattern, x, re.I)]
        for value in values:
            if not any(value in line for line in lines):
                bad.append(f"{title} / {pattern}: {value!r} is not in its row")
    assert not bad, "\n".join(bad)


# --- T3: the route table, the non-conflicting pairs and examples E1 to E5 are recomputed with
# the model's functions.

def examples(body):
    parts = re.split(r"<!-- example (E\d) -->", body)
    return {parts[i]: re.split(r"\n## |\n### |\n<!-- ", parts[i + 1])[0]
            for i in range(1, len(parts), 2)}


def e1(block):
    fm = re.search(r"free_mask=(\d+)", block)
    assert fm, "E1: no free_mask"
    mask = int(fm.group(1))
    free = {s: bool(mask & yard.SEC_BIT[s]) for s in yard.SECTIONS}
    items = []
    for line in block.splitlines():
        m = re.fullmatch(r"pair (\d),(\d): rl_conflict\((\d),(\d)\)=([01]); "
                         r"granted now: (\d)=([01]), (\d)=([01])", line.strip())
        if m:
            items.append(tuple(int(x) for x in m.groups()))
    assert len(items) == 6, f"E1: {len(items)} pairs, expected 6"
    seen_nonconflict_not_both = False
    seen_conflict = False
    for a, b, ca, cb, got_c, ga, wa, gb, wb in items:
        assert (a, b) == (ca, cb) and (ga, gb) == (a, b), f"E1: pair {a},{b} mismatched"
        want_c = int(yard.conflict(a, b))
        assert got_c == want_c, f"E1: rl_conflict({a}, {b}) is {got_c}, expected {want_c}"
        for r, got in ((a, wa), (b, wb)):
            want = int(yard.admits(r, free))
            assert got == want, f"E1: route {r} granted now is {got}, expected {want}"
        seen_conflict |= bool(want_c)
        seen_nonconflict_not_both |= (not want_c) and (wa == 0 or wb == 0)
    assert seen_conflict and seen_nonconflict_not_both, "E1: needs a conflict and a non-conflict not both granted"
    assert mask == 59, f"E1: free_mask {mask}, expected 59"


def e2(block):
    items = []
    for line in block.splitlines():
        m = re.fullmatch(r"rl_points_need\(route (\d), (P[12])\)=(\d)", line.strip())
        if m:
            items.append((int(m.group(1)), m.group(2), int(m.group(3))))
    assert len(items) == 4, f"E2: {len(items)} calls, expected 4"
    for route, point, got in items:
        want = yard.points_need(route, point)
        assert got == want, f"E2: rl_points_need({route}, {point}) returns {got}, expected {want}"
    assert {got for _, _, got in items} == {0, 1, 2}, "E2: needs 0, 1 and 2"


def e3(block):
    items = []
    for line in block.splitlines():
        m = re.fullmatch(r"rl_admits\(route (\d), (\d+)\)=([01])", line.strip())
        if m:
            items.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    assert len(items) == 4, f"E3: {len(items)} masks, expected 4"
    extra = False
    for route, mask, got in items:
        free = {s: bool(mask & yard.SEC_BIT[s]) for s in yard.SECTIONS}
        want = int(yard.admits(route, free))
        assert got == want, f"E3: rl_admits({route}, {mask}) returns {got}, expected {want}"
        owned = sum(yard.SEC_BIT[s] for s in yard.ROUTE_SECTIONS[route])
        if mask & ~owned:
            extra = True
    assert extra, "E3: needs one mask with an extra free section"


def e4(block):
    items = []
    for line in block.splitlines():
        m = re.fullmatch(r"rl_aspect\((\d),(\d),(\d),(\d),(\d),(\d+)\)=([01])", line.strip())
        if m:
            items.append(tuple(int(x) for x in m.groups()))
    assert len(items) == 5, f"E4: {len(items)} calls, expected 5"
    moving = route0 = False
    for route, p1n, p1r, p2n, p2r, mask, got in items:
        free = {s: bool(mask & yard.SEC_BIT[s]) for s in yard.SECTIONS}
        det = {"P1": (p1n, p1r), "P2": (p2n, p2r)}
        want = int(bool(yard.aspect(route, det, free)))
        assert got == want, (f"E4: rl_aspect({route},{p1n},{p1r},{p2n},{p2r},{mask}) "
                             f"returns {got}, expected {want}")
        moving |= (p1n, p1r) == (0, 0) or (p2n, p2r) == (0, 0)
        route0 |= route == 0
    assert moving and route0, "E4: needs a moving point and route 0"


def e5(block):
    m = re.search(r"routes (\d) and (\d) held together: mask=(\d+)", block)
    assert m, "E5: no mask line"
    a, b, got = int(m.group(1)), int(m.group(2)), int(m.group(3))
    want = sum(yard.SEC_BIT[s] for s in
               set(yard.ROUTE_SECTIONS[a]) | set(yard.ROUTE_SECTIONS[b]))
    assert got == want, f"E5: routes {a} and {b} held together give mask {want}, statement says {got}"


@pytest.mark.parametrize("level", LEVELS)
def test_t3_route_table_and_conflicts(level):
    body = section(text(level), "The yard")
    rows = {}
    for line in body.splitlines():
        m = re.fullmatch(r"\|\s*(\d)\s*\|\s*(SW>M|SW>L|SE>M|SE>L|M>W|L>W|M>E|L>E)\s*\|\s*"
                         r"([A-Z1-2, ]+?)\s*\|\s*(P[12]) (normal|reverse)\s*\|\s*([A-Z1-2]+)\s*\|\s*"
                         r"([A-Z1-2]+)\s*\|", line.strip())
        if m:
            r = int(m.group(1))
            secs = tuple(x.strip() for x in m.group(3).split(","))
            point, pos = m.group(4), m.group(5)
            rows[r] = {"name": m.group(2), "secs": secs, "point": (point, pos),
                       "signal": m.group(6), "approach": m.group(7)}
    assert sorted(rows) == list(range(1, 9)), f"level {level}: route table rows {sorted(rows)}"
    for r in range(1, 9):
        assert rows[r]["secs"] == yard.ROUTE_SECTIONS[r], (r, rows[r]["secs"])
        assert rows[r]["point"] == yard.ROUTE_POINT[r], (r, rows[r]["point"])
        assert rows[r]["signal"] == yard.ROUTE_SIGNAL[r], (r, rows[r]["signal"])
        assert rows[r]["approach"] == yard.ROUTE_APPROACH[r], (r, rows[r]["approach"])
        assert rows[r]["name"] == yard.ROUTE_NAME[r], (r, rows[r]["name"])
    listed = {}
    for line in body.splitlines():
        m = re.fullmatch(r"\|\s*(\d)\s*\|\s*([0-9, ]+)\s*\|", line.strip())
        if m:
            listed[int(m.group(1))] = [int(x) for x in m.group(2).replace(" ", "").split(",") if x]
    expected = {a: [b for b in range(1, 9) if b != a and not yard.conflict(a, b)]
                for a in range(1, 9)}
    assert listed == expected, f"level {level}: non-conflicting pairs listed {listed}, expected {expected}"
    assert sum(len(v) for v in expected.values()) // 2 == 14


@pytest.mark.parametrize("level", LEVELS)
def test_t3_examples(level):
    found = examples(text(level))
    want = ["E1", "E2", "E3", "E4", "E5"] + (["E6", "E7"] if level == 2 else [])
    assert sorted(found) == want, f"level {level}: examples {sorted(found)}"
    for name, fn in (("E1", e1), ("E2", e2), ("E3", e3), ("E4", e4), ("E5", e5)):
        try:
            fn(found[name])
        except (ValueError, IndexError, TypeError, KeyError, AssertionError) as error:
            if str(error).startswith(name):
                raise
            raise AssertionError(f"{name}: cannot be read or is wrong: {error}") from error


# --- T4: every quoted log line is a line of the reference's flown seed 1 log of the level, in order.

def flown(level):
    with gzip.open(DATA / f"ref{level}_s1.log.gz", "rt", encoding="ascii") as f:
        return f.read().splitlines()


def log_blocks(body):
    blocks = [b.splitlines() for b in re.findall(r"^```[a-z]*\n(.*?)^```", body, re.M | re.S)]
    return [b for b in blocks if any(re.match(r"^\d+ [A-Z]+", x) for x in b)]


def in_order(block, lines):
    rest = iter(lines)
    return all(any(line == other for other in rest) for line in block)


@pytest.mark.parametrize("level", LEVELS)
def test_t4_log_lines(level):
    body = text(level)
    own = flown(level)
    blocks = log_blocks(body)
    assert blocks, "no log block"
    for block in blocks:
        assert in_order(block, own), f"not the lines of this level's flown log: {block}"
    found = examples(body)
    if level == 2:
        for name in ("E6", "E7"):
            assert log_blocks(found[name]), f"{name}: no log block"
    all_kinds = {x.split()[1] for block in blocks for x in block}
    need = {"MODEL", "REQ", "ANS", "DRIVE", "DET", "POINT", "SIG", "TC", "TRAIN",
            "LOCKS", "PFAULT", "STAMP", "END"}
    if level == 2:
        need |= {"FLICKER", "PDROP"}
    assert all_kinds >= need, f"a kind of line is not shown: {sorted(need - all_kinds)}"


# --- T5: terms, plain ASCII, no placeholder, and words that must not be there.

TERMS = ["section", "track circuit", "free", "occupied", "points", "normal", "reverse",
         "drive", "detection", "signal", "route",
         "set a route", "lock", "conflict", "approach section", "braking point", "proved",
         "panel", "look"]
TERMS2 = ["flicker", "cancel", "release", "lock after a cancel", "point loss", "debounce"]


@pytest.mark.parametrize("level", LEVELS)
def test_t5_terms_and_words(level):
    body = text(level)
    terms = TERMS + (TERMS2 if level == 2 else [])
    terms_section = section(body, "Terms")
    # Level 2 says in the same line how it differs.
    brief = [b if level == 1 or not b.startswith("- **Release**")
             else b[:-1] + ", at level 2 each one by itself (R6)." for b in BRIEF_TERMS]
    missing_brief = [b for b in brief if b not in terms_section.splitlines()]
    assert missing_brief == [], f"terms text of the brief is missing or changed: {missing_brief[:2]}"
    labels = re.findall(r"^- \*\*([^*]+)\*\*", terms_section, re.M)
    defined = [part.lower() for label in labels for part in label.split(", ")]
    assert [t for t in terms if t not in defined] == [], "terms without a line"
    assert len(defined) == len(set(defined)), "a term with two lines"
    before = body[body.index("\n## What you get"):body.index("\n## Terms")]
    before = re.sub(r"`[^`]*`", " ", before)   # code identifiers are not prose uses
    early = []
    for t in terms:
        pat = re.escape(t) + r"s?"
        if re.search(rf"\b{pat}\b", before, re.I):
            early.append(t)
    assert early == [], f"used before Terms: {early}"
    assert "next build step" not in body
    plain = body.replace("`TODO(level 2)`", "") if level == 2 else body
    assert "TODO" not in plain
    if level == 1:
        for cid in checks.ONLY_LEVEL_2:
            assert f"`{cid}`" not in body, f"level 2 check {cid} in level 1"
        assert not re.search(r"\bcancel", body, re.I), "level 2 cancel in level 1"
        assert not re.search(r"\bflicker", body, re.I), "level 2 flicker in level 1"
        assert not re.search(r"^\|\s*R[67]\s*\|", body, re.M), "level 2 rule in level 1"
        assert not re.search(r"free for 1 s|without a break|1 s rule", body, re.I), \
            "level 2 1 s free rule in level 1"


# --- T6: every prototype of rl.h is in a table, every enum rl_answer member is explained.

def header_code():
    code = re.sub(r"/\*.*?\*/", "", HEADER.read_text(encoding="ascii"), flags=re.S)
    return code


@pytest.mark.parametrize("level", LEVELS)
def test_t6_prototypes_and_enums(level):
    lines = text(level).splitlines()
    rows = [" ".join(x.split()) for x in lines if x.startswith("|")]
    code = header_code()
    protos = re.findall(r"^(?:void|int|uint32_t|uint64_t)\s+rl_\w+\([^;{]*\)(?=;)", code, re.M)
    protos = [" ".join(p.split()) for p in protos]
    assert len(protos) == 15, f"rl.h holds {len(protos)} prototypes"
    for proto in protos:
        assert any(f"`{proto}`" in row for row in rows), f"not in a table: {proto}"
    m = re.search(r"enum rl_answer \{([^}]*)\}", code)
    assert m, "rl.h has no enum rl_answer"
    members = re.findall(r"RL_\w+", m.group(1))
    assert members == ["RL_ACCEPTED", "RL_REFUSED", "RL_FAILED"]
    for member in members:
        assert any(x.startswith("|") and member in x.split("|")[1] and len(x.split("|")) >= 4
                   for x in lines), f"{member} is not explained"


# --- T7: no line of reference/ longer than 30 characters after stripping white space.

def squeeze(s):
    return " ".join(s.split())


def own_files(level):
    """The lines the student already has: the given files and the starter."""
    paths = [p for p in (ROOT / "firmware").rglob("*") if p.is_file()]
    if level == 2:
        paths += [p for p in (ROOT / "levels" / "2" / "firmware").rglob("*") if p.is_file()]
    return {squeeze(line) for p in paths for line in p.read_text(errors="replace").splitlines()}


@pytest.mark.parametrize("level", LEVELS)
def test_t7_no_reference_line(level):
    body = squeeze(text(level))
    given = own_files(level)
    for path in sorted((ROOT / "reference").rglob("*")):
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            line = squeeze(line)
            if len(line) > 30 and line not in given:
                assert line not in body, f"a line of {path.name}: {line}"