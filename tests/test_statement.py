"""Statement checks T1 to T8: check table, model constants, examples E1 to E6, terms and
forbidden text, the level 2 starter sentence, every header prototype in the tables, and the steps of level 2."""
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
import checks  # noqa: E402
import grade  # noqa: E402
import panel  # noqa: E402
import yaml  # noqa: E402

DOC = yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="ascii"))
STATEMENTS = {
    1: ROOT / "ide" / "problem" / "problem.md",
    2: ROOT / "levels" / "2" / "problem" / "problem.md",
}
DATA = Path(__file__).parent / "data" / "statement"


def text(level):
    return STATEMENTS[level].read_text(encoding="ascii")


def section(body, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    assert m, f"no section {title!r}"
    return m.group(1)


# T1: each statement's check table holds exactly the ids the level has, in scenario.yaml
# order, with the points the report gives (weights from checks.TABLE, trusted-inputs 1).
def check_table(body):
    sec = section(body, "The checks")
    rows = []
    for line in sec.splitlines():
        m = re.match(r"\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|", line)
        if m:
            rows.append((m.group(1), int(m.group(2))))
    return rows


def weights():
    out = {"trusted-inputs": 1}
    for cid, w in panel.WEIGHT.items():
        out[cid] = w
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_t1_check_table(level):
    w = weights()
    emitted = set(checks.ids(level)) | {"trusted-inputs"}
    expected = [(cid, w[cid]) for cid in DOC["checks"] if cid in emitted]
    got = check_table(text(level))
    assert got == expected, f"level {level}: got {got}, expected {expected}"
    assert sum(p for _, p in got) == (17 if level == 1 else 36)


def ms(us):
    return f"{us / 1000:g} ms"


def sc(us):
    return f"{us / 1_000_000:.1f} s"


# T2: every threshold, time and limit in the conditions table and the rule lines equals the
# model's constant (read from panel / grade), and the formatted constants are where they belong.
@pytest.mark.parametrize("level", [1, 2])
def test_t2_constants(level):
    body = text(level)
    conds = section(body, "The conditions")
    units = {"OCCL": "mmHg", "AIR": "uL", "RES": "mL", "BAT": "%"}
    for c in panel.CONDS:
        row = next((ln for ln in conds.splitlines()
                    if panel.FULL[c] in ln and ln.lstrip().startswith("|")), None)
        assert row, f"level {level}: no condition row for {panel.FULL[c]}"
        cells = [x.strip() for x in row.strip().strip("|").split("|")]
        assert units[c] in cells, f"{panel.FULL[c]} unit missing in {row!r}"
        assert f"{panel.TRIP[c]}" in [x.strip("`") for x in cells], f"{panel.TRIP[c]} missing in {row!r}"
        assert panel.PRIO[c] in [x.strip("`") for x in cells], f"priority {panel.PRIO[c]} missing"
        if level == 2:
            assert f"{panel.CLEAR[c]}" in [x.strip("`") for x in cells], f"{panel.CLEAR[c]} missing in {row!r}"

    rules = section(body, "The rules")
    lines = {}
    for line in rules.splitlines():
        m = re.search(r"\*\*(R\d+)\b", line)
        if m:
            lines[m.group(1)] = line
    required = {
        "R1": [ms(panel.REACT)],
        "R2": [ms(panel.REACT)],
        "R3": [ms(panel.ALARM_LIMIT)],
        "R15": [ms(panel.REACT), f"{panel.STEP_LOW} mL/h", f"{panel.STEP_HIGH} mL/h"],
    }
    if level == 2:
        required.update({
            "R5": [ms(panel.ALARM_LIMIT), ms(panel.MIN_DUR)],
            "R6": [ms(panel.ALARM_LIMIT), ms(panel.REACT)],
            "R7": [ms(panel.MIN_DUR)],
            "R8": [ms(panel.REACT)],
            "R9": [ms(panel.REACT)],
            "R10": [ms(panel.REACT), sc(panel.SILENCE), sc(panel.SILENCE_MIN)],
            "R11": [sc(panel.SILENCE), sc(panel.SILENCE_MIN), sc(panel.SILENCE_MAX)],
            "R12": [ms(panel.BUZZ_HALF["H"]), ms(panel.BUZZ_HALF["M"]),
                    ms(panel.BUZZ_HALF["L"])],
            "R13": [ms(panel.REACT)],
            "R14": [ms(panel.STAMP)],
        })
    for rid, wants in required.items():
        assert rid in lines, f"level {level}: rule {rid} missing"
        for want in wants:
            assert want in lines[rid], f"level {level} {rid}: {want!r} not in {lines[rid]!r}"
    allowed = {
        ms(panel.MIN_DUR), ms(panel.REACT), ms(panel.ALARM_LIMIT),
        ms(panel.BOUNCE[0]), ms(panel.BOUNCE[1]), ms(panel.DEBOUNCE), ms(panel.LOOP),
        ms(panel.BUZZ_HALF["H"]), ms(panel.BUZZ_HALF["M"]), ms(panel.BUZZ_HALF["L"]),
        ms(panel.STAMP), sc(panel.SILENCE), sc(panel.SILENCE_MIN), sc(panel.SILENCE_MAX),
        f"{grade.CPU_BUDGET_S[level]} s",
        f"{panel.RATE_STEP} mL/h", f"{panel.RATE_INIT} mL/h", f"{panel.RATE_MIN} mL/h",
        f"{panel.RATE_MAX} mL/h", f"{panel.STEP_LOW} mL/h", f"{panel.STEP_HIGH} mL/h",
    }
    for c in panel.CONDS:
        allowed.add(f"{panel.TRIP[c]} {units[c]}")
        allowed.add(f"{panel.CLEAR[c]} {units[c]}")
    allowed.add("25 %")
    allowed.update({"75 %", "125 %", "1 s", "1.4 s"})  # panel.evaluate: buzzer 0.75/1.25, spike +1 s, silence sample 1.4 s
    for rid, line in lines.items():
        for num, unit in re.findall(r"(\d+(?:\.\d+)?) (ms|s|us|mmHg|uL|mL/h|mL|%)\b", line):
            assert f"{num} {unit}" in allowed, f"level {level} {rid}: {num} {unit} not a model constant"
    assert f"{panel.TICK} us" in body, f"level {level}: tick {panel.TICK} us missing"
    assert f"{panel.DEBOUNCE} us" in body, f"level {level}: debounce boundary missing"
    assert f"{grade.CPU_BUDGET_S[level]} s" in body, f"level {level}: processor budget missing"
    assert "10 to 20 ms" in body, f"level {level}: loop sentence missing"


def example_blocks(body):
    out = {}
    parts = re.split(r"<!-- example (E\d) -->", body)
    for i in range(1, len(parts), 2):
        rest = parts[i + 1]
        out[parts[i]] = re.split(r"\n## ", rest)[0]
    return out


# T3: E1 to E4 recomputed with panel.decode_step / Debounce / row0 / priority_idx / row1.
@pytest.mark.parametrize("level", [1, 2])
def test_t3_examples_e1_e4(level):
    blocks = example_blocks(text(level))
    for name in ("E1", "E2", "E3", "E4"):
        assert name in blocks, f"missing marker {name}"

    e1 = re.findall(r"\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([+-]?\d+)\s*\|", blocks["E1"])
    assert len(e1) == 4, "E1 needs four quarter steps"
    states = [int(e1[0][0])] + [int(cur) for _, cur, _ in e1]
    assert states == [0, 2, 3, 1, 0], f"E1 states {states} are not one clockwise detent"
    for prev, cur, want in e1:
        got = int(panel.decode_step(int(prev), int(cur)))
        assert got == int(want), f"E1 decode ({prev},{cur}) returns {want}, model says {got}"

    e2 = re.findall(r"\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", blocks["E2"])
    assert e2, "E2 has no sample rows"
    d = panel.Debounce()
    out = 0
    accepted = 0
    for t, raw, ret, want_out in e2:
        got = 1 if d.step(int(raw), int(t)) else 0
        if got:
            out = d.stable
            accepted += 1
        assert (got, out) == (int(ret), int(want_out)), (
            f"E2 at {t} us raw {raw}: got returned={got} out={out}, "
            f"example says returned={ret} out={want_out}")
    assert accepted == 1, f"E2 needs exactly one true return, got {accepted}"

    e3 = re.findall(r"\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*`([^`]*)`\s*\|", blocks["E3"])
    assert len(e3) == 2, "E3 needs two row 0 examples"
    for rate, flow, step, shown in e3:
        got = panel.row0(int(rate), int(flow), int(step))
        assert len(shown) == panel.COLUMNS, f"E3 row has {len(shown)} columns, not 24"
        assert shown == got, f"E3 row 0 for rate {rate} flow {flow} step {step}: example {shown!r}, model {got!r}"

    e4 = re.findall(r"\|\s*([0-9, ]+)\s*\|\s*(-?\d+)\s*\|\s*`([^`]*)`\s*\|", blocks["E4"])
    assert e4, "E4 has no row"
    for conds, idx, shown in e4:
        active = [int(c) in {int(x) for x in conds.split(",") if x.strip()} for c in range(4)]
        got = int(panel.priority_idx(active))
        assert got == int(idx), f"E4 mp_priority {active}: example {idx}, model {got}"
        row = panel.row1(got)
        assert len(shown) == panel.COLUMNS, f"E4 row 1 has {len(shown)} columns, not 24"
        assert shown == row, f"E4 row 1 for {conds}: example {shown!r}, model {row!r}"


# T4: E5 and E6 quote lines of the flown l2 seed 1 reference log, in the file's order.
def test_t4_examples_e5_e6_log_lines():
    blocks = example_blocks(text(2))
    for name in ("E5", "E6"):
        assert name in blocks, f"level 2 has no {name}"
    with gzip.open(DATA / "l2s1-ref.panel.log.gz", "rt", encoding="ascii") as f:
        log = [ln.strip() for ln in f.read().splitlines()]
    pos = {}
    for i, ln in enumerate(log):
        pos.setdefault(ln, []).append(i)
    for name in ("E5", "E6"):
        quoted = [ln.strip() for ln in blocks[name].splitlines()
                  if re.match(r"^\d+ (S|EV|IN|D|BZ|LAMP|STAMP|END)\b", ln.strip())]
        assert len(quoted) >= 3, f"{name} quotes too few log lines: {quoted}"
        last = -1
        for q in quoted:
            assert q in pos, f"{name} line not in the flown log: {q!r}"
            nxt = next((i for i in pos[q] if i > last), None)
            assert nxt is not None, f"{name} line out of order: {q!r}"
            last = nxt


# T5: required terms, ASCII only, no TODO outside the starter sentence, no placeholder,
# level 1 names no level 2 check id and none of R5..R14.
TERMS_1 = ["quarter step", "detent", "quadrature (A and B)", "contact bounce", "debounce",
           "trip threshold", "raw condition", "priority (H, M, L)"]
TERMS_2 = TERMS_1 + ["clear threshold", "hysteresis", "minimum duration", "active", "latch",
                     "annunciated", "acknowledge", "silence", "re-sound", "half-period"]


def terms_of(body):
    sec = section(body, "Terms")
    out = {}
    for line in sec.splitlines():
        m = re.match(r"\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|", line)
        if m and not set(m.group(1)) <= set("-: "):
            term = m.group(1).strip().strip("`")
            if term == "Term":
                continue
            out[term] = m.group(2).strip()
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_t5_terms_and_text(level):
    body = text(level)
    raw = STATEMENTS[level].read_bytes()
    raw.decode("ascii")
    assert not re.search(r"\bTODO\b(?!\(level 2\))", body), "TODO placeholder"
    assert "next build step" not in body
    got = terms_of(body)
    want = TERMS_1 if level == 1 else TERMS_2
    missing = set(want) - set(got)
    assert not missing, f"level {level} terms missing: {sorted(missing)}"
    for term, meaning in got.items():
        assert meaning and meaning.endswith("."), f"term {term!r} has no one-sentence definition"
    if level == 1:
        for cid in checks.ONLY_LEVEL_2:
            assert f"`{cid}`" not in body, f"level 1 names level 2 check {cid}"
        for n in range(5, 15):
            assert not re.search(rf"\bR{n}\b", body), f"level 1 names R{n}"


# T6: level 2's starter sentence names exactly the checks that are 0 of 20 in the run-anyway table.
def test_t6_starter_sentence():
    doc = (ROOT / "docs" / "MEASUREMENTS.md").read_text(encoding="utf-8")
    m = re.search(r"MP_RUN_ANYWAY=1[^\n]*\n(.*?)(?=\n## |\Z)", doc, re.S)
    assert m, "run-anyway table not found"
    zero = set()
    seen = 0
    for line in m.group(1).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4:
            for name, num in ((cells[0], cells[1]), (cells[2], cells[3])):
                if name and re.fullmatch(r"\d+", num):
                    seen += 1
                    if int(num) == 0:
                        zero.add(name)
    expected = set(checks.ids(2)) | {"trusted-inputs"}
    assert seen == len(expected), f"parsed {seen} cells of the run-anyway table, expected {len(expected)}"
    assert zero == set(checks.ONLY_LEVEL_2), f"zero cells {sorted(zero)}"
    body = text(2)
    sentences = re.split(r"(?<=\.)\s+", " ".join(body.split()))
    hit = [s for s in sentences if "0 of 20" in s]
    assert hit, "no sentence with 0 of 20"
    named = set()
    for s in hit:
        named |= set(re.findall(r"`([^`]+)`", s)) & set(DOC["checks"])
    assert named == zero, f"named {sorted(named)}, zeros {sorted(zero)}"


# T7: every prototype of mp_pure.h and medpanel.h appears in both statements' tables.
def prototypes(path):
    src = path.read_text(encoding="ascii")
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    return set(re.findall(r"\b[a-z_][a-z0-9_]*\s+([a-z_][a-z0-9_]*)\s*\(", src))


def table_names(body):
    names = set()
    for line in body.splitlines():
        if line.lstrip().startswith("|"):
            for tok in re.findall(r"`([^`]+)`", line):
                names.add(re.match(r"[a-z_][a-z0-9_]*", tok).group(0) if tok[:1].islower() else tok)
    return names


@pytest.mark.parametrize("level", [1, 2])
def test_t7_header_prototypes_in_tables(level):
    protos = prototypes(ROOT / "firmware" / "include" / "medpanel.h")
    protos |= prototypes(ROOT / "firmware" / "include" / "mp_pure.h")
    assert len(protos) == 14, f"parsed {sorted(protos)}"
    names = table_names(text(level))
    missing = set(protos) - names
    assert not missing, f"level {level}: prototypes missing from tables: {sorted(missing)}"


# T8: each step of level 2's "Where to start" turns green exactly the checks it names. A step is
# the reference without what the later steps add, flown in the host model.
STEPS_2 = {1: None,
           2: {"no_latch", "ack_ignored", "silence_ignored", "buzzer_never", "lamp_never"},
           3: {"no_latch", "ack_ignored", "silence_ignored"},
           4: {"silence_ignored"},
           5: set()}


def red_checks(missing, seeds=range(1, 6)):
    if missing is None:
        return set(checks.ONLY_LEVEL_2)          # the untouched starter, docs/MEASUREMENTS.md
    red = set()
    for seed in seeds:
        plan = panel.draw(2, seed)
        sim = panel.Sim(plan, "reference")
        sim.policy.m = set(missing)
        result, _, _ = panel.evaluate(sim.run(), plan)
        red |= {c for c, why in result.items() if why}
    return red


def test_t8_steps_turn_green_what_they_name():
    steps = dict(re.findall(r"^(\d)\. (.*)$", section(text(2), "Where to start"), re.M))
    for n in range(2, 6):
        named = set()
        for clause in re.findall(r"[^;.]*turns? green", steps[str(n)]):
            named |= set(re.findall(r"`([^`]+)`", clause)) & set(DOC["checks"])
        turned = red_checks(STEPS_2[n - 1]) - red_checks(STEPS_2[n])
        assert named == turned, f"step {n} names {sorted(named)}, the model turns {sorted(turned)}"


def test_no_run_starts_an_alarm_while_a_silence_is_running():
    """The statement of level 2 leaves this case open because no run has it."""
    assert "an alarm that begins while a silence is running" in text(2)
    for seed in (*range(1, 61), *range(50001, 50021)):
        plan = panel.draw(2, seed)
        samples, *_ = panel.parse(panel.fly(plan, "reference"), plan)
        annunciated = panel._annunciated_intervals(samples, plan["end"], plan, None)
        silences = [k["press"] for k in plan["keys"] if k["name"] == "silence"
                    and any(a <= k["press"] < b for spans in annunciated.values() for a, b in spans)]
        assert len(silences) == 1, seed
        onsets = [a for c in panel.CONDS for a, _ in panel._intervals(samples, plan["end"], c, "active")]
        assert not [a for a in onsets for t in silences if t <= a <= t + panel.SILENCE_MAX], seed


@pytest.mark.parametrize("level", (1, 2))
def test_t9_budget_reset_and_glossary(level):
    body = text(level)
    terms = terms_of(body)
    assert "gross edge" not in terms and "settle" not in terms
    assert "gross edge" not in body
    assert "last quarter step's first line change" in body
    assert "A reset of the chip starts your firmware again from flash and keeps the RAM" in body
    assert "less than a quarter of the run was reached" in body
    assert "busy for more than 60 % of the time" in body
    assert f"{grade.CPU_BUDGET_S[level]} s of processor time" in body
