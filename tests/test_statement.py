"""Statement checks T1 to T6: checks table, rule constants, examples E1 to E5, the flown
excerpt E6, terms and forbidden text, and the level 2 starter sentence."""
import gzip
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


def check_table(body):
    sec = section(body, "The checks")
    rows = []
    for line in sec.splitlines():
        m = re.match(r"\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|", line)
        if m:
            rows.append((m.group(1), int(m.group(2))))
    return rows


def weights(level):
    out = {}
    for cid in DOC["checks"]:
        if cid == "trusted-inputs":
            out[cid] = 1
        elif cid in link.WEIGHT:
            out[cid] = link.WEIGHT[cid]
    return out


# T1: the check table holds exactly the ids the grader emits, in scenario.yaml order, with points.
@pytest.mark.parametrize("level", [1, 2])
def test_t1_check_table(level):
    w = weights(level)
    emitted = set(checks.ids(level)) | {"trusted-inputs"}
    expected = [(cid, w[cid]) for cid in DOC["checks"] if cid in emitted]
    got = check_table(text(level))
    assert got == expected, f"level {level}: got {got}, expected {expected}"
    assert sum(p for _, p in got) == (27 if level == 1 else 44)
    assert sum(w[cid] for cid in emitted) == (27 if level == 1 else 44)


# T2: every number with a unit in a rule equals the model's constant.
@pytest.mark.parametrize("level", [1, 2])
def test_t2_rule_constants(level):
    body = text(level)
    rules = section(body, "The rules")
    lines = {}
    for line in rules.splitlines():
        m = re.search(r"\*\*(R\d+)\b", line)
        if m:
            lines[m.group(1)] = line
    ms = lambda us: f"{us / 1000:g} ms"
    sc = lambda us: f"{us / 1_000_000:g} s"
    required = {
        "R1": [f"{link.BODY_MAX} bytes", f"{link.BODY_MAX - 4} bytes"],
        "R2": [ms(link.V_ANSWER)],
        "R3": [ms(link.V_ANSWER)],
        "R4": [ms(link.V_ANSWER)],
        "R5": [ms(link.V_ANSWER)],
        "R10": [ms(link.V_BURST)],
        "R12": [ms(link.V_ANSWER)],
        "R13": [ms(link.T1), f"{link.V_T1[0] / 1000:g} to {link.V_T1[1] / 1000:g} ms"],
        "R15": [sc(link.T_IDLE), sc(link.V_SILENT)],
    }
    for rid, wants in required.items():
        if rid in ("R10", "R12", "R13") and level == 1:
            continue
        assert rid in lines, f"level {level}: rule {rid} missing"
        for want in wants:
            assert want in lines[rid], f"level {level} {rid}: {want!r} not in {lines[rid]!r}"
    allowed = {
        ms(link.V_ANSWER), ms(link.V_BURST), ms(link.T1), ms(link.V_T1[0]), ms(link.V_T1[1]),
        sc(link.T_IDLE), sc(link.V_SILENT), f"{link.BODY_MAX} bytes", f"{link.BODY_MAX - 4} bytes",
        "16 bytes",
        f"{link.SHORT_QUIET[0] / 1e6:g} s", f"{link.SHORT_QUIET[1] / 1e6:g} s",
        f"{link.LONG_QUIET[0] / 1e6:g} s", f"{link.LONG_QUIET[1] / 1e6:g} s",
    }
    for rid, line in lines.items():
        for num, unit in re.findall(r"(\d+(?:\.\d+)?) (ms|s|bytes)\b", line):
            assert f"{num} {unit}" in allowed, f"level {level} {rid}: {num} {unit} not a model constant"


def hex_runs(block):
    """Byte runs written as two-digit hex separated by spaces, in order; each frame is a run."""
    runs = []
    for line in block.splitlines():
        for m in re.finditer(r"(?<![0-9a-fA-F])(?:[0-9a-fA-F]{2} )+[0-9a-fA-F]{2}(?![0-9a-fA-F])", line):
            runs.append(bytes.fromhex(m.group(0)))
    return runs


def hex_frames(block):
    return [r for r in hex_runs(block) if len(r) >= 4 and r[0] == 0x7E and r[-1] == 0x7E]


def example_blocks(body):
    out = {}
    parts = re.split(r"<!-- example (E\d) -->", body)
    for i in range(1, len(parts), 2):
        rest = parts[i + 1]
        out[parts[i]] = re.split(r"\n## ", rest)[0]
    return out


def deframe(frame):
    d = link.Deframer()
    got = None
    for b in frame:
        r = d.feed(b)
        if r is not None:
            got = r
    return got


# T3: E1 to E5 are hex bytes that link.build / fcs / ctrl_i / ctrl_s rebuild and Deframer accepts.
@pytest.mark.parametrize("level", [1, 2])
def test_t3_examples_e1_e5(level):
    blocks = example_blocks(text(level))
    for name in ("E1", "E2", "E3", "E4", "E5"):
        assert name in blocks, f"missing marker {name}"
    e1 = blocks["E1"]
    data = hex_runs(e1)[0]
    assert data == b"123456789"
    assert "906E" in e1.upper()
    assert link.fcs(data) == 0x906E

    frames2 = hex_frames(blocks["E2"])
    assert frames2, "E2 has no frame"
    f = frames2[0]
    got = deframe(f)
    assert got is not None, f"E2 Deframer rejected {f.hex(' ')}"
    a, c, info = got
    assert f == link.build(a, c, info), f"E2 frame {f.hex(' ')} differs from link.build"
    assert c == link.ctrl_i(0, 0) and info == bytes.fromhex("0102107e")
    assert b"\x7d\x5e" in f

    frames3 = hex_frames(blocks["E3"])
    assert len(frames3) >= 2, "E3 needs the connect and its accepted"
    conn, acc = frames3[0], frames3[1]
    for i, fr in enumerate((conn, acc)):
        got = deframe(fr)
        assert got is not None, f"E3 frame {i} {fr.hex(' ')} rejected by Deframer"
        a, c, info = got
        want = link.build(a, link.CONNECT if i == 0 else link.ACCEPT, info)
        assert fr == want, f"E3 frame {i} {fr.hex(' ')} differs from link.build {want.hex(' ')}"
        assert info == bytes([4, 48])

    frames4 = hex_frames(blocks["E4"])
    assert len(frames4) >= 2, "E4 needs the request and its answer"
    for i, fr in enumerate((frames4[0], frames4[1])):
        got = deframe(fr)
        assert got is not None, f"E4 frame {i} {fr.hex(' ')} rejected by Deframer"
        a, c, info = got
        want_ctrl = link.ctrl_i(0, 0) if i == 0 else link.ctrl_i(0, 1)
        want = link.build(a, want_ctrl, info)
        assert fr == want, f"E4 frame {i} {fr.hex(' ')} differs from link.build {want.hex(' ')}"
        assert c == want_ctrl

    frames5 = hex_frames(blocks["E5"])
    assert len(frames5) >= 3, "E5 needs two request frames and the ready between"
    got_all = []
    for i, fr in enumerate(frames5[:3]):
        got = deframe(fr)
        assert got is not None, f"E5 frame {i} {fr.hex(' ')} rejected by Deframer"
        got_all.append(got)
    (a1, c1, i1), (a2, c2, i2), (a3, c3, i3) = got_all
    assert c1 == link.ctrl_i(0, 0) and i1 == bytes.fromhex("0102")
    assert c2 == link.ctrl_s(link.RR, 1)
    assert c3 == link.ctrl_i(1, 0) and i3 == bytes.fromhex("1042")
    for fr, (a, c, info) in zip(frames5[:3], got_all):
        assert fr == link.build(a, c, info)


# T4: E6 quotes lines of the flown reader.log, in the file's order.
def test_t4_example_e6_lines():
    body = text(2)
    blocks = example_blocks(body)
    assert "E6" in blocks, "level 2 has no E6"
    quoted = [ln.strip() for ln in blocks["E6"].splitlines()
              if re.match(r"^\d+ (TX|RX|EV|READ|STAMP|END)\b", ln.strip())]
    assert quoted, "E6 quotes no log lines"
    with gzip.open(DATA / "l2s1-ref.reader.log.gz", "rt", encoding="ascii") as f:
        log = f.read().splitlines()
    pos = {ln: i for i, ln in enumerate(log)}
    last = -1
    for q in quoted:
        assert q in pos, f"E6 line not in the flown log: {q!r}"
        assert pos[q] > last, f"E6 line out of order: {q!r}"
        last = pos[q]


def test_example_e7_not_ready_and_ready_quotes_the_flown_log():
    body = text(2)
    blocks = example_blocks(body)
    assert "E7" in blocks, "level 2 has no E7"
    quoted = [ln.strip() for ln in blocks["E7"].splitlines()
              if re.match(r"^\d+ (TX|RX|EV|READ|STAMP|END)\b", ln.strip())]
    assert quoted
    with gzip.open(DATA / "l2s1-ref.reader.log.gz", "rt", encoding="ascii") as f:
        log = f.read().splitlines()
    pos = {ln: i for i, ln in enumerate(log)}
    last = -1
    for q in quoted:
        assert q in pos, f"E7 line not in the flown log: {q!r}"
        assert pos[q] > last, f"E7 line in the log out of order: {q!r}"
        last = pos[q]
    joined = " ".join(quoted)
    for control in ("EV busy", "TX c5", "TX c1", "RX 6c"):
        assert control in joined, control


@pytest.mark.parametrize("level", [1, 2])
def test_t8_new_statements_and_text_items(level):
    body = text(level)
    flat = " ".join(body.split())
    assert ("A run also ends at once, and fails, when your code jumps to an address where the chip "
            "has neither RAM nor flash; the report names the address.") in flat
    assert ("A run stopped at this limit fails when your firmware used it up: less than a quarter "
            "of the run was reached (a loop that reads a register or the clock again and again "
            "slows the emulation that much, also when it is short), your processor was found busy "
            "for more than half of the time, or the run got stuck later in a loop that never "
            "sleeps, for example one of resets. Otherwise it is not judged: the grading machine "
            "was probably busy, so run it again.") in flat
    assert ("A reset of the chip starts your firmware again from flash and keeps the RAM; the "
            "reader and its log carry on, and the run is not restarted.") in flat
    assert ("A run is stopped after %d s of processor time." % (150 if level == 1 else 280)) in flat
    assert ("compiles only `src/ml_frame.c`; an error in `src/meterlink.c` shows in the build of "
            "the grader") in flat
    assert "the length of the body in bytes" in flat
    assert "no information when answering a disconnect" in flat
    assert "The 68 bytes between flags are 64 of information and 4 of address, control and check." in flat
    if level == 2:
        rules = section(body, "The rules")
        r12 = next(ln for ln in rules.splitlines() if ln.startswith("- **R12**"))
        r13 = next(ln for ln in rules.splitlines() if ln.startswith("- **R13**"))
        assert "A repeated frame carries the current `R` with its old `S`." in r12
        assert "A repeated frame carries the current `R` with its old `S`." in r13


# T5: terms, ASCII only, no TODO or placeholder, level 1 names no level 2 check or R8..R15.
TERMS_1 = ["flag", "byte stuffing", "check (CRC)", "address", "control byte", "send number",
           "receive number", "modulo 8", "information frame", "ready", "not ready", "acknowledge",
           "message", "request", "answer", "repeated request", "good frame", "silence"]
TERMS = ["HDLC", "CRC-16/X-25", "validator"]

TERMS_2 = TERMS_1 + ["window", "outstanding", "time-out", "cumulative"]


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
    want = (TERMS_1 if level == 1 else TERMS_2) + TERMS
    missing = set(want) - set(got)
    assert not missing, f"level {level} terms missing: {sorted(missing)}"
    for t, meaning in got.items():
        assert meaning and meaning.endswith("."), f"term {t!r} has no one-sentence definition"
    if level == 1:
        for cid in checks.ONLY_LEVEL_2:
            assert f"`{cid}`" not in body, f"level 1 names level 2 check {cid}"
        for n in range(8, 14):
            assert not re.search(rf"\bR{n}\b", body), f"level 1 names R{n}"


# T6: level 2's starter sentence names exactly the checks the model predicts red and green.
MODEL_STARTER_RED = {
    "reads", "split", "ignores", "long", "frame-size", "window-limit", "window-used",
    "not-ready", "retransmit", "once", "idle-end",
}
MODEL_STARTER_GREEN = {"framing", "connect", "sequence", "run-completes"}


def test_t6_starter_sentence():
    body = text(2)
    sentences = re.split(r"(?<=\.)\s+", " ".join(body.split()))
    red_hit = [s for s in sentences if "fails in the model on exactly these checks" in s]
    assert red_hit, "no startup model sentence"
    red_named = set(re.findall(r"`([^`]+)`", red_hit[0])) & set(DOC["checks"])
    assert red_named == MODEL_STARTER_RED, f"named {sorted(red_named)}"
    green_hit = [s for s in sentences if "It passes " in s]
    assert green_hit, "no starter green sentence"
    green_named = set(re.findall(r"`([^`]+)`", green_hit[0])) & set(DOC["checks"])
    assert green_named == MODEL_STARTER_GREEN, f"named {sorted(green_named)}"
    assert "20 seeds" in " ".join(body.split())
    assert "graded starter stays 2 of 44" in body


# T7: statement length limits.
@pytest.mark.parametrize("level,limit", [(1, 2700), (2, 3800)])
def test_t7_statement_length(level, limit):
    assert len(text(level).split()) <= limit
