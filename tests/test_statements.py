"""Each statement names every check of its level, gives its numbers from motor.py's constants,
holds no line of a reference and no wrong firmware's name; the hints are 8 to 12 and name the
checks they help with."""
import gzip
import re
from pathlib import Path

import pytest

from conftest import ROOT

import grade
import judge
import motor
import table

STATEMENT = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md"}
HINTS = {1: "docs/hints-l1.md", 2: "docs/hints-l2.md"}
READING = {
    1: ["build", "host-tests", "trusted-inputs", "run-completes", "idle", "no-start",
        "commutation", "speed-band", "stop", "overshoot"],
    2: ["build", "host-tests", "trusted-inputs", "run-completes", "idle", "no-start",
        "commutation", "speed-band", "stop", "stall-trip", "hall-trip", "restart",
        "peak-current", "over-current-time", "overshoot"],
}
PRIMITIVES = ("k_timer", "k_sem", "k_msgq", "K_TIMER", "K_SEM", "K_MSGQ", "k_thread", "k_msleep")


def text(level):
    return (ROOT / STATEMENT[level]).read_text()


def checks(level):
    return [r.id for r in table.rows(level)]


def req_rows(level):
    rows = {}
    for line in text(level).splitlines():
        m = re.match(r"\| (R\d+) \|", line)
        if m:
            rows[m.group(1)] = line
    return rows


def test_statement_sizes_are_90_to_160_lines():
    for level in (1, 2):
        n = len(text(level).splitlines())
        assert 90 <= n <= 160, (level, n)


@pytest.mark.parametrize("level", [1, 2])
def test_every_check_is_named(level):
    t = text(level)
    assert [c for c in checks(level) if f"`{c}`" not in t] == []


@pytest.mark.parametrize("level", [1, 2])
def test_reading_order_is_the_statements(level):
    t = text(level)
    block = t[t.index("which to read first"):t.index("A red host suite")]
    assert re.findall(r"^\d+\. `([a-z-]+)`", block, re.M) == READING[level]


@pytest.mark.parametrize("level", [1, 2])
def test_the_requirements_carry_motor_pys_numbers(level):
    rows = req_rows(level)
    assert set(rows) == ({f"R{n}" for n in (1, 2, 3, 4, 5, 17)} |
                         ({f"R{n}" for n in (6, 7, 8, 9, 10)} if level == 2 else set()))
    edge = motor.MIN_EDGES
    band_ms = motor.BAND_SAMPLES * motor.LOG_US // 1000
    want = {
        "R1": [f"{motor.LAG_US} us", f"{edge} edges"],
        "R2": [f"{band_ms} ms", f"{motor.BAND_PCT:g} %", f"{motor.SETTLE_US / 1e6:g} s",
               f"{motor.MIN_WINDOWS} windows"],
        "R3": [f"{motor.OVERSHOOT_PCT:g} %", "two raised commands"],
        "R4": [f"{motor.START_US // 1000} ms", "0 us"],
        "R5": [f"{motor.STOP_US // 1000} ms", f"{motor.STOP_PRE_US // 1000} ms"],
        "R17": ["half"],
    }
    if level == 2:
        want.update({
            "R6": [f"{motor.PEAK_A} A", "half of the first command"],
            "R7": [f"{motor.RATED_A} A", f"{motor.OVER_US // 1000} ms",
                   f"{motor.OVER_WINDOW_US // 1000} ms"],
            "R8": [f"{motor.TRIP_US // 1000} ms", f"{motor.PRE_US // 1000} ms"],
            "R9": [f"{motor.INVALID_US} us", f"{motor.HALL_US // 1000} ms",
                   f"{motor.PRE_US // 1000} ms"],
            "R10": [f"{motor.RESTART_US // 1000} ms", f"{motor.PRE_US // 1000} ms"],
        })
    for row, tokens in want.items():
        for token in tokens:
            assert token in rows[row], (level, row, token)


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_carries_the_budget_the_spans_and_the_idle_words(level):
    t = text(level)
    flat = " ".join(t.split())
    assert f"{grade.CPU_BUDGET_S[level]:g} s of processor time" in flat
    assert f"busy more than {grade.BUSY_LIMIT:.0%}".replace("%", " %") in flat
    assert "fails when your firmware used it up: no look was reached" in flat
    assert "your processor was busy for more than half of the time (R17), or the run got stuck later in a loop that never sleeps" in flat
    assert "Otherwise it is not judged" in flat
    assert "jumps to an address where the chip has neither RAM nor flash; the report names the address" in flat
    assert "R17 still grades the whole run" in flat
    assert f"{judge.LOAD_SPAN_US / 1e6:g} s of log" in t
    assert "at most half of a never-idle processor's in the time simulated" in t
    assert "Wait in a blocking call or a sleep" in t
    assert "only the layer `sc_*` drives the bridge and reads the sensors" in flat.lower()
    assert "the motor, its load and the plan" in t.lower()
    assert "the lab's model and are not yours to change" in flat


R17 = ("| R17 | Wait without keeping the processor busy: it is idle for at least half of the run | "
       "instructions executed at most half of a never-idle processor's in the time simulated | `idle` |")


@pytest.mark.parametrize("level", [1, 2])
def test_r17_rows_stay_word_for_word(level):
    assert R17 in (ROOT / STATEMENT[level]).read_text().splitlines()


@pytest.mark.parametrize("level", [1, 2])
def test_the_worked_examples_are_motor_pys_results(level):
    t = text(level)
    for call, args, res in [
        ("sc_commutate(5, 1)", (5, 1), motor.sc_commutate(5, 1)),
        ("sc_commutate(3, -1)", (3, -1), motor.sc_commutate(3, -1)),
        ("sc_rpm(1000, 200)", (1000, 200), motor.sc_rpm(1000, 200)),
        ("sc_rpm(2500, 2500)", (2500, 2500), motor.sc_rpm(2500, 2500)),
        ("sc_rpm(1000, 20000)", (1000, 20000), motor.sc_rpm(1000, 20000)),
    ]:
        assert call in t
        if call.startswith("sc_commutate"):
            assert f"`{call}` gives `{res}`" in t
        else:
            assert f"`{call}` is {res}" in t
    assert motor.sc_commutate(7, 1) is None and "`sc_commutate(7, 1)` is false" in t
    if level == 2:
        for args, res in [((100000, 30000, 60000), True), ((100000, 50000, 60000), False),
                          ((100000, 100005, 60000), False)]:
            assert motor.sc_stalled(*args) is res
            assert f"`sc_stalled({args[0]}, {args[1]}, {args[2]})` is {str(res).lower()}" in t
        assert 12 == 6 * motor.PP
        assert "12 edges a turn" in t
        assert "out of order" in t and "unsigned" in t


@pytest.mark.parametrize("level", [1, 2])
def test_the_log_excerpt_is_real_lines_of_the_committed_log(level):
    t = text(level)
    block = t.split("```")[3] if level == 1 else t.split("```")[3]
    data = "l1s1-reference.motor.log.gz" if level == 1 else "l2s1-reference.motor.log.gz"
    with gzip.open(ROOT / "tests/data" / data, "rt", encoding="ascii") as f:
        lines = set(f.read().splitlines())
    excerpt = [re.split(r"\s{2,}", row, maxsplit=1)[0] for row in block.splitlines() if row.strip()]
    assert len(excerpt) >= 4
    for row in excerpt:
        assert row in lines, row
    assert "ten-thousandths" in t
    assert 1000 * 10 == 10000
    if level == 2:
        assert round((4889821 - 4829000) / 1000, 1) == 60.8
        assert 9021591 - 9021586 == 5


@pytest.mark.parametrize("level", [1, 2])
def test_the_numbers_are_all_accounted_for(level):
    derived = {
        "0", "1", "2", "3", "4", "5", "6", "7", "8", "10", "12", "16", "20", "21", "25", "30", "32",
        "50", "60", "60.8", "80", "90", "95", "100", "120", "150", "155", "180", "200", "250",
        "440", "440.117", "650",
        "1000", "1251", "2000", "2500", "4500", "5000", "10000", "20000", "30000", "50000",
        "60000", "100000", "100005", "0.5", "0.7", "0.790", "1.251", "2.903", "4.0", "4.767",
        "5.668", "8.9", "9.0", "10.5", "11", "250", "4.0", "282.000", "282000", "282170",
        "283020", "284020", "4829.000", "4829000", "4889821", "9021586", "9021591",
    }
    # values the prose derives from motor.py, grade.py, judge.py or the committed logs
    assert motor.LAG_US == 200 and motor.MIN_EDGES == 200
    assert motor.BAND_SAMPLES * motor.LOG_US // 1000 == 10 and motor.BAND_PCT == 10.0
    assert motor.SETTLE_US == 700_000 and motor.MIN_WINDOWS == 120
    assert motor.OVERSHOOT_PCT == 8.0 and motor.START_US == 50_000 and motor.STOP_US == 20_000
    assert motor.STOP_PRE_US == 100_000 and motor.PEAK_A == 9.0 and motor.RATED_A == 4.0
    assert motor.OVER_US == 20_000 and motor.OVER_WINDOW_US == 100_000
    assert motor.TRIP_US == 150_000 and motor.HALL_US == 5_000 and motor.INVALID_US == 100
    assert motor.RESTART_US == 50_000 and motor.PRE_US == 1_000
    assert motor.LOG_US == 1_000 and motor.STAMP_US == 100_000 and motor.LOAD_LIMIT == 0.50
    assert judge.LOAD_SPAN_US == 500_000
    assert grade.CPU_BUDGET_S == {1: 80.0, 2: 180.0}
    assert 6 * motor.PP == 12 and 60_000_000 // (6 * motor.PP) == 5_000_000
    tokens = set(re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", text(level)))
    assert tokens <= derived, sorted(tokens - derived)


@pytest.mark.parametrize("level", [1, 2])
def test_no_line_of_a_reference_and_no_wrong_name(level):
    t = text(level) + (ROOT / HINTS[level]).read_text()
    given = set()
    for p in (ROOT / "firmware/include").glob("*.h"):
        for line in p.read_text().splitlines():
            base = re.sub(r"\s*/\*.*?\*/", "", line).strip()
            if base:
                given.update((base, base.rstrip(";")))
    sources = list(ROOT.glob("reference/firmware-l*/src/*.c")) + list(
        ROOT.glob("reference/alternatives-l*/*/src/*.c"))
    for p in sources:
        for line in p.read_text().splitlines():
            line = line.strip()
            if len(line) >= 16 and not line.startswith(("/*", "*", "#", "//")) and line not in given:
                assert line not in t, (p, line)
    for name in motor.WRONG:
        assert name not in t
    assert [p for p in PRIMITIVES if p in t] == []
    assert "seed 1" not in t and "SC_SEED=1" not in t


@pytest.mark.parametrize("level", [1, 2])
def test_hints_are_8_to_12_and_name_a_check(level):
    t = (ROOT / HINTS[level]).read_text()
    hints = re.split(r"\n## Hint ", t)[1:]
    assert 8 <= len(hints) <= 12
    known = set(checks(level)) | {"all checks"}
    for n, hint in enumerate(hints, 1):
        named = re.match(rf"{n}\n\(([^)]*)\)", hint)
        assert named, n
        names = re.findall(r"`([a-z-]+)`", named[1]) or [named[1]]
        assert set(names) <= known, (n, names)
    assert f"`{checks(level)[-1]}`" in t
