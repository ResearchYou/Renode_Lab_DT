"""Statement checks T1 to T7 for SlideStage: check table, constants, examples E1 to E8, quoted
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
import stage  # noqa: E402
import checks  # noqa: E402
import gen_resc  # noqa: E402
import grade  # noqa: E402

STATEMENTS = {
    1: ROOT / "ide" / "problem" / "problem.md",
    2: ROOT / "levels" / "2" / "problem" / "problem.md",
}
DATA = Path(__file__).parent / "data" / "statement"
HEADER = ROOT / "firmware" / "include" / "ss.h"
LEVELS = [1, 2]


def text(level):
    return STATEMENTS[level].read_bytes().decode("ascii")


def section(body, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    assert m, f"no section {title!r}"
    return m.group(1)


def header(name):
    m = re.search(rf"#define {name} (\d+)", HEADER.read_text(encoding="ascii"))
    assert m, f"ss.h has no {name}"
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


# --- T2: thresholds, times, speeds and limits equal the constants of stage.py, ss.h and grade.py.

def constants(level):
    """(section, pattern that picks the line, strings the line holds)."""
    assert header("SS_STEP_NUM") == stage.STEP_NUM and header("SS_STEP_DEN") == stage.STEP_DEN
    assert header("SS_V_START") == stage.V_START and header("SS_V_MAX") == stage.V_MAX
    assert header("SS_ACCEL") == stage.ACCEL
    assert header("SS_SOFT_UM") == stage.SOFT_UM and header("SS_PAUSE_US") == stage.PAUSE_US
    assert header("SS_HOME_SLOW") == stage.HOME_SLOW
    assert header("SS_BACKOFF_STEPS") == stage.BACKOFF_STEPS
    assert header("SS_DEBOUNCE_US") == stage.DEBOUNCE_US
    assert header("SS_MARK_X_UM") == stage.MARK_X_UM
    assert stage.SOFT_STEPS == 2410 and stage.MARK_STEPS == 578
    assert stage.F_START_PHYS == 115 and stage.F_MAX_PHYS == 2090 and stage.A_PHYS == 23000
    assert stage.W_TIME_US == 20000 and stage.QUANT_MAX_US == 10
    assert stage.FAST_MIN == 250 and stage.BACKOFF_MIN == 15
    assert stage.DEBOUNCE_US == 5000 and stage.HOME_TOL == 2 and stage.REPEAT_TOL == 2
    assert stage.BOUNCE_MAX_US == 2000
    assert stage.PATH_TOL_STEPS == 2.0 and stage.SLIP_DELAY_US == 80000
    assert stage.DEADLINE_MARGIN == 150 and stage.STOP_MARGIN == 150 and stage.STOP_EXTRA == 3
    assert stage.GAP_US == 1000 and stage.TIMEOUT_US == 12000000 and stage.GIVE_UP == 3
    assert stage.STAMP_US == 100000 and stage.move_deadline_us(0) == 1000
    assert gen_resc.TIMER_HZ[2] == 84_000_000
    assert gen_resc.RUN_US // 1_000_000 == 41
    assert len(stage.draw(1, 1).ops) == 22 and len(stage.draw(2, 1).ops) == 27
    assert "lim + 500" in (ROOT / "trusted" / "model" / "stage.py").read_text()
    assert "PAUSE_US - 500" in (ROOT / "trusted" / "model" / "stage.py").read_text()
    assert "randrange(4, 9)" in (ROOT / "trusted" / "model" / "stage.py").read_text()
    assert "randrange(300, 1500)" in (ROOT / "trusted" / "model" / "stage.py").read_text()
    assert "range(15)" in (ROOT / "trusted" / "model" / "stage.py").read_text()
    suite_text = (ROOT / "trusted" / "native" / "suite.py").read_text()
    assert "1000001" in suite_text and "100001" in suite_text and "5001" in suite_text
    meas = (ROOT / "docs" / "MEASUREMENTS.md").read_text()
    out = [
        ("The stage and its rotor", r"pins", ["PD0", "PD1", "PD2", "PD3", "PD4", "PD5",
                                               "PC6", "PC7", "PC8"]),
        ("The stage and its rotor", r"step fraction",
         [f"{stage.STEP_NUM}/{stage.STEP_DEN}", f"{stage.STEP_NUM / stage.STEP_DEN:.3f} um"]),
        ("The stage and its rotor", r"You keep",
         [f"{stage.V_START} steps/s", f"{stage.V_MAX} steps/s", f"{stage.ACCEL:,} steps/s^2"]),
        ("The stage and its rotor", r"The rotor bears",
         [f"{stage.F_START_PHYS} steps/s", f"{stage.F_MAX_PHYS} steps/s",
          f"{stage.A_PHYS:,} steps/s^2"]),
        ("The stage and its rotor", r"20 ms", [f"{stage.W_TIME_US // 1000} ms"]),
        ("The timer", r"TIM2", [f"{gen_resc.TIMER_HZ[2] // 1_000_000} MHz"]),
        ("The timer", r"resolution", [f"1 us", f"{stage.QUANT_MAX_US} us"]),
        ("The pure functions", r"ss_um_to_steps", ["1,000,000 um"]),
        ("The pure functions", r"ss_steps_to_um", ["100,000 steps"]),
        ("The pure functions", r"ss_move_shape", ["0 to 5000", "total 0", "total 1"]),
        ("The requests", r"\b27\b" if level == 2 else r"\b22\b", ["27" if level == 2 else "22"]),
        ("The requests", r"1 ms", [f"{stage.GAP_US // 1000} ms"]),
        ("The requests", r"12 s", [f"{stage.TIMEOUT_US // 1_000_000} s"]),
        ("The requests", r"in a row", [f"{stage.GIVE_UP} in a row"]),
        ("The requests", r"100 ms", [f"{stage.STAMP_US // 1000} ms"]),
        ("The requests", r"41 virtual s", [f"{gen_resc.RUN_US // 1_000_000} virtual s"]),
        ("The requests", r"41 virtual s", [f"{grade.NORMAL_S[level]:g} s"]),
        ("The requests", r"processor time", [f"{grade.CPU_BUDGET_S[level]:g} s"]),
        ("The requests", r"wall clock", [f"{grade.WALL_LIMIT_S[level]:g} s"]),
        ("The requests", r"reference", ["about 26 s" if level == 1 else "about 31 s"]),
        ("The rules", r"^\| R8 \|", [f"{stage.DEADLINE_MARGIN / 100:g}", "20 ms", "500 us"]),
        ("The rules", r"^\| R16 \|", ["idle", "half", "50 %", "first `REQ` to `END`", "LOAD"]),
        ("The rules", r"^\| R6 \|",
         [f"{stage.SOFT_UM:,} um", f"{stage.SOFT_UM + 1:,} um", f"{stage.SOFT_STEPS} steps"]),
        ("The rules", r"^\| R7 \|", ["20 ms", "500 us"]),
    ]
    if level == 2:
        out += [
            ("The rules", r"^\| R10 \|",
             [f"{stage.FAST_MIN} steps/s", f"{stage.BACKOFF_MIN} steps",
              f"{stage.F_START_PHYS} steps/s", f"{stage.DEBOUNCE_US // 1000} ms",
              f"{stage.HOME_TOL} steps", f"{stage.REPEAT_TOL} steps",
              f"{stage.BOUNCE_MAX_US // 1000} ms"]),
            ("The rules", r"^\| R11 \|", ["2.0 steps"]),
            ("The rules", r"^\| R12 \|",
             [f"{stage.STOP_MARGIN / 100:g}", f"{stage.STOP_EXTRA} steps"]),
            ("The rules", r"^\| R13 \|",
             [f"{stage.MARK_X_UM:,} um", f"{stage.MARK_STEPS}",
              "4 to 8 steps", f"{stage.SLIP_DELAY_US // 1000} ms",
              f"{stage.STOP_MARGIN / 100:g}", f"{stage.STOP_EXTRA} steps", "|slip|"]),
        ]
    return out, meas


@pytest.mark.parametrize("level", LEVELS)
def test_t2_constants(level):
    body = text(level)
    out, meas = constants(level)
    bad = []
    for title, pattern, values in out:
        lines = [x for x in section(body, title).splitlines() if re.search(pattern, x, re.I)]
        for value in values:
            if not any(value in line for line in lines):
                bad.append(f"{title} / {pattern}: {value!r} is not in its line")
    measured = [float(x) for x in re.findall(r"\d+\.\d+", meas)]
    for value in ("25.5", "30.6", "138.5") if level == 2 else ("25.5", "121.9"):
        if not any(abs(round(x, 1) - float(value)) <= 0.05 for x in measured):
            bad.append(f"MEASUREMENTS.md: {value!r} is missing")
    assert not bad, "\n".join(bad)


# --- T3: examples E1 to E5 are recomputed with the functions of stage.

def examples(body):
    parts = re.split(r"<!-- example (E\d) -->", body)
    return {parts[i]: re.split(r"\n## |\n### |\n<!-- ", parts[i + 1])[0]
            for i in range(1, len(parts), 2)}


def data_lines(block):
    return [line.strip() for line in block.splitlines() if line.strip()]


def e1(block):
    items = []
    for line in data_lines(block):
        m = re.fullmatch(r"ss_(um_to_steps|steps_to_um)\((-?\d+)\)=(-?\d+)", line)
        if m:
            items.append((m.group(1), int(m.group(2)), int(m.group(3))))
    assert len(items) == 10, f"E1: {len(items)} values, expected 10"
    seen_tie = False
    seen_neg = False
    for fn, arg, got in items:
        want = stage.um_to_steps(arg) if fn == "um_to_steps" else stage.steps_to_um(arg)
        assert got == want, f"E1: ss_{fn}({arg}) returns {got}, expected {want}"
        if arg < 0:
            seen_neg = True
        if fn == "steps_to_um" and arg % 8 == 4:
            seen_tie = True
    assert seen_tie and seen_neg, "E1: needs a tie and a negative value"


def e2(block):
    items = []
    for line in data_lines(block):
        m = re.fullmatch(r"ss_ramp_steps\((\d+),(\d+),(\d+)\)=(\d+)", line)
        if m:
            items.append(tuple(int(x) for x in m.groups()))
    assert len(items) == 4, f"E2: {len(items)} calls, expected 4"
    below = False
    for v0, v1, a, got in items:
        want = stage.ramp_steps(v0, v1, a)
        assert got == want, f"E2: ss_ramp_steps({v0}, {v1}, {a}) returns {got}, expected {want}"
        if v1 < v0:
            below = True
    assert below, "E2: needs one call with v1 below v0"


def e3(block):
    items = []
    for line in data_lines(block):
        m = re.fullmatch(r"ss_move_shape\((\d+),(\d+),(\d+),(\d+)\)=(\d+)/(\d+)/(\d+)/(\d+)", line)
        if m:
            items.append(tuple(int(x) for x in m.groups()))
    assert len(items) == 5, f"E3: {len(items)} calls, expected 5"
    seen = []
    for total, v0, vmax, a, up, cr, dn, vp in items:
        sh = stage.move_shape(total, v0, vmax, a)
        want = (sh.n_up, sh.n_cruise, sh.n_down, sh.v_peak)
        got = (up, cr, dn, vp)
        assert got == want, f"E3: ss_move_shape({total}, {v0}, {vmax}, {a}) returns {got}, expected {want}"
        seen.append((total, v0, vmax, a))
    assert seen == [(1000, 200, 2000, 10000), (200, 200, 2000, 10000),
                    (0, 100, 1900, 20000), (1, 100, 1900, 20000),
                    (2, 100, 1900, 20000)], f"E3: calls {seen}"


def e4(block):
    items = []
    for line in data_lines(block):
        m = re.fullmatch(r"(\d+)=(\d+)", line)
        if m:
            items.append((int(m.group(1)), int(m.group(2))))
    assert len(items) == 5, f"E4: {len(items)} intervals, expected 5"
    sh = stage.move_shape(1000, stage.V_START, stage.V_MAX, stage.ACCEL)
    ns = []
    for n, got in items:
        want = stage.step_interval_us(n, sh, stage.V_START, stage.ACCEL)
        assert got == want, f"E4: n {n} returns {got}, expected {want}"
        ns.append(n)
    assert ns[:3] == [0, 1, 2], f"E4: first three {ns[:3]}"
    assert any(sh.n_up <= n < sh.n_up + sh.n_cruise for n in ns), "E4: no cruise interval"
    assert ns[-1] == 999, f"E4: last interval n {ns[-1]}"
    assert stage.step_interval_us(999, sh, stage.V_START, stage.ACCEL) == 6180


def e5(block):
    items = []
    for line in data_lines(block):
        m = re.fullmatch(r"ss_move_deadline_us\(1000,(false|true)\)=(\d+)", line)
        if m:
            items.append((m.group(1) == "true", int(m.group(2))))
    assert len(items) == 2, f"E5: {len(items)} calls, expected 2"
    ideal = stage.ideal_time_us(1000)
    for rev, got in items:
        want = stage.move_deadline_us(1000, rev)
        assert got == want, f"E5: ss_move_deadline_us(1000,{str(rev).lower()}) returns {got}, expected {want}"
        assert str(ideal) in block and str(stage.move_deadline_us(1000, False)) in block
    assert [rev for rev, _ in items] == [False, True], "E5: calls"


@pytest.mark.parametrize("level", LEVELS)
def test_t3_examples(level):
    found = examples(text(level))
    want = ["E1", "E2", "E3", "E4", "E5", "E6"] + (["E7", "E8"] if level == 2 else [])
    assert sorted(found) == want, f"level {level}: examples {sorted(found)}"
    for name, fn in (("E1", e1), ("E2", e2), ("E3", e3), ("E4", e4), ("E5", e5)):
        try:
            fn(found[name])
        except (ValueError, IndexError, TypeError, KeyError, AssertionError) as error:
            if str(error).startswith(name):
                raise
            raise AssertionError(f"{name}: cannot be read or is wrong: {error}") from error


# --- T4: every quoted log line is a line of a flown seed 1 reference log, in the file's order.

def flown(level):
    with gzip.open(DATA / f"ref{level}_s1.stage.log.gz", "rt", encoding="ascii") as f:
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
    own = flown(level)
    blocks = log_blocks(body)
    assert blocks, "no log block"
    for block in blocks:
        assert in_order(block, own), f"not the lines of this level's flown log: {block}"
    found = examples(body)
    e6 = log_blocks(found["E6"])[0]
    assert in_order(e6, own), "E6: not from this level's log"
    kinds = {x.split()[1] for x in e6}
    assert {"REQ", "DIR", "EN", "STEP", "ANS"} <= kinds, f"E6: kinds {kinds}"
    if level == 2:
        e7 = log_blocks(found["E7"])[0]
        assert in_order(e7, own), "E7: not from this level's log"
        assert any("SWITCH" in x and "name=home" in x and x.endswith("val=1") for x in e7)
        assert any("SWITCH" in x and "name=home" in x and x.endswith("val=0") for x in e7)
        assert any(" ANS " in x and " st=done " in x for x in e7), "E7: no home answer"
        e8 = log_blocks(found["E8"])[0]
        assert in_order(e8, own), "E8: not from this level's log"
        assert any(" SLIP " in x for x in e8), "E8: no SLIP line"
        assert any("SWITCH" in x and "name=mark" in x and x.endswith("val=1") for x in e8)
        assert any(" ANS " in x and " st=fault " in x for x in e8), "E8: no fault answer"
    all_kinds = {x.split()[1] for block in blocks for x in block}
    need = {"MODEL", "REQ", "ANS", "EN", "DIR", "STEP", "STAMP", "END"}
    if level == 2:
        need |= {"SWITCH", "SLIP", "STOP"}
    assert all_kinds >= need, f"a kind of line is not shown: {sorted(need - all_kinds)}"


# --- T5: terms, plain ASCII and words that must not be there.

TERMS = ["stepper motor", "step", "step pulse", "STEP", "DIR", "ENABLE", "rotor", "lost step",
         "start-stop speed", "top speed", "acceleration", "ramp", "cruise", "peak speed",
         "interval", "trapezoid", "soft limit", "target", "request", "answer", "reversal",
         "ideal move", "tick"]
TERMS2 = ["home", "home switch", "bounce", "debounce", "back-off", "reference mark", "slip",
          "fault", "line move", "minor axis", "stop request"]
USE = {"step": r"steps?", "lost step": r"lost step", "start-stop speed": r"start-stop speed",
       "top speed": r"top speed", "peak speed": r"peak speed", "soft limit": r"soft limits?",
       "ideal move": r"ideal moves?", "home switch": r"home switch(es)?",
       "reference mark": r"reference marks?", "line move": r"line moves?",
       "minor axis": r"minor ax(es|is)", "stop request": r"stop requests?",
       "stepper motor": r"stepper motors?", "step pulse": r"step pulses?"}


@pytest.mark.parametrize("level", LEVELS)
def test_t5_terms_and_words(level):
    body = text(level)
    terms = TERMS + (TERMS2 if level == 2 else [])
    defined = re.findall(r"^- \*\*([^*]+)\*\*", section(body, "Terms"), re.M)
    assert [t for t in terms if t not in defined] == [], "terms without a line"
    before = body[body.index("\n## What you get"):body.index("\n## Terms")]
    before = re.sub(r"`[^`]*`", " ", before)   # code identifiers are not prose uses
    early = []
    for t in terms:
        pat = USE.get(t, re.escape(t) + r"s?")
        if re.search(rf"\b{pat}\b", before, re.I):
            early.append(t)
    assert early == [], f"used before Terms: {early}"
    assert "next build step" not in body
    plain = body.replace("`TODO(level 2)`", "") if level == 2 else body
    assert "TODO" not in plain
    if level == 1:
        for cid in checks.ONLY_LEVEL_2:
            assert f"`{cid}`" not in body, f"level 2 check {cid} in level 1"
        assert not re.search(r"\bR1[0-3]\b", body), "a level 2 rule in level 1"


# --- T6: every prototype of ss.h is in a table, every enum member is explained.

def header_code():
    code = re.sub(r"/\*.*?\*/", "", HEADER.read_text(encoding="ascii"), flags=re.S)
    return code


@pytest.mark.parametrize("level", LEVELS)
def test_t6_prototypes_and_enums(level):
    lines = text(level).splitlines()
    rows = [" ".join(x.split()) for x in lines if x.startswith("|")]
    code = header_code()
    protos = re.findall(r"^(?:void|int|uint32_t|int32_t)\s+ss_\w+\([^;{]*\)(?=;)", code, re.M)
    protos = [" ".join(p.split()) for p in protos]
    assert len(protos) == 18, f"ss.h holds {len(protos)} prototypes"
    for proto in protos:
        assert any(f"`{proto}`" in row for row in rows), f"not in a table: {proto}"
    members = [m for body in re.findall(r"enum \w+ \{([^}]*)\}", code)
               for m in re.findall(r"SS_\w+", body)]
    assert members == ["SS_DONE", "SS_REFUSED", "SS_FAULT"]
    for member in members:
        assert any(x.startswith(f"| `{member}` |") and len(x.split()) >= 7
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
