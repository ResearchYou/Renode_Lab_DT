"""Tests of the model of TurnKeeper (copied from hub commit a9245ae7 with bus.py)."""
import pytest

import bus

SEEDS = (1, 2, 3, 24)


def judged(level, seed, name="reference"):
    plan = bus.draw(level, seed)
    return plan, bus.evaluate(bus.fly(level, plan, name), plan)


def failed(result):
    return {c for c, why in result.items() if why}


def test_check_values():
    # bn01-q3a's frames and residues (mstp-probe/MSTP-FACTS.md)
    assert bus.build(bus.TOKEN, 5, 3).hex() == "55ff00050300 00fa".replace(" ", "")
    f = bus.build(bus.DER, 5, 2, bytes.fromhex("010400003039"))
    assert f.hex() == "55ff05050200 0 6f8010400003039 54c4".replace(" ", "")
    assert bus.header_crc(f[2:8]) == 0x55 and bus.data_crc(f[8:]) == 0xF0B8


def feed(rx, frame, gap_at=None, gap=0):
    got = [rx.feed(b, i * bus.BYTE_US + (gap if gap_at is not None and i >= gap_at else 0))
           for i, b in enumerate(frame)]
    return [f for f in got if f]


def test_receive_machine():
    f = bus.build(bus.DER, 3, 8, bytes((1, 0x12, 7)))
    want = [(bus.DER, 3, 8, bytes((1, 0x12, 7)))]
    assert feed(bus.Rx(), f) == want
    assert feed(bus.Rx(), b"\x00\x55\x55" + f[1:]) == want
    assert feed(bus.Rx(), f, gap_at=5, gap=12_000) == want
    assert feed(bus.Rx(), f, gap_at=5, gap=130_000) == []
    assert feed(bus.Rx(), f[:-1] + bytes((f[-1] ^ 1,))) == []
    long = bus.build(bus.DATA, 9, 8, bytes(60) + bus.build(bus.TOKEN, 3, 8) + bytes(232))
    rx = bus.Rx()
    assert feed(rx, long + f) == want          # the long frame is counted through, not parsed


def test_next_address_and_slot():
    assert [bus.next_address(a, 3) for a in (2, 4, 15)] == [4, 5, 0]
    assert bus.slot_start(2) == 520_000


@pytest.mark.parametrize("level", (1, 2))
def test_draw_is_repeatable_and_has_its_guarantees(level):
    for seed in range(1, 100):
        plan = bus.draw(level, seed)
        assert plan == bus.draw(level, seed)
        kinds = [e["kind"] for e in plan["events"]]
        noise = {e["what"] for e in plan["events"] if e["kind"] == "noise"}
        assert noise == set(bus.NOISE)
        assert kinds.count("keep") >= 1 and kinds.count("cut") >= 1 and kinds.count("out") >= 3
        assert plan["ns"] == plan["ts"] + 2 and min(plan["masters"]) > plan["ts"]
        assert max(plan["masters"]) <= bus.MAX_MASTER
        points = [e["point"] for e in plan["events"] if e["kind"] == "req"]
        if level == 1:
            assert len(points) >= 4 and all(p < 0x80 for p in points)
        else:
            assert sum(p >= 0x80 for p in points) >= 3 and sum(p < 0x80 for p in points) >= 3
            assert kinds.count("lose") == 2 and kinds.count("join") == 2
            assert kinds.count("die") == 1 and kinds.count("killall") == 1


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("seed", SEEDS)
def test_reference_passes(level, seed):
    _, (result, _, verdict) = judged(level, seed)
    assert failed(result) == set() and verdict == "pass"


@pytest.mark.parametrize("level,name", [(1, n) for n in bus.MUTANTS1] + [(2, n) for n in bus.MUTANTS2])
def test_mutant_fails_its_named_check(level, name):
    named = (bus.MUTANTS1 if level == 1 else bus.MUTANTS2)[name]
    for seed in SEEDS[:2]:
        _, (result, _, verdict) = judged(level, seed, name)
        assert verdict == "fail" and failed(result), (seed, result)
        if name != "hangs_on_bad_data":
            assert named in failed(result), (seed, result)


@pytest.mark.parametrize("level,name", [(1, n) for n in bus.ALTS1] + [(2, n) for n in bus.ALTS2])
def test_alternative_passes(level, name):
    for seed in SEEDS[:2]:
        _, (result, _, verdict) = judged(level, seed, name)
        assert verdict == "pass", (seed, result)


@pytest.mark.parametrize("name", ("silent", "dead"))
def test_a_node_that_does_nothing_passes_no_check_that_owes_a_frame(name):
    for level in (1, 2):
        _, (result, _, verdict) = judged(level, 1, name)
        assert verdict == "fail" and failed(result) == set(result) - {"run-completes"}


def test_never_sleeping_node_fails_completion():
    _, (result, _, verdict) = judged(2, 1, "never_sleeps")
    assert verdict == "fail" and result["run-completes"]


def test_truncated_log_is_void():
    plan = bus.draw(1, 1)
    log = bus.fly(1, plan, "reference")
    assert bus.evaluate(log[:len(log) // 2], plan)[2] == "void"


def as_byte_lines(log):
    """The same run as BusPeer writes it: a line a byte."""
    out = []
    for line in log:
        w = line.split()
        if w[1] == "TXF":
            out += [f"{int(w[0]) + i * bus.BYTE_US} TX {w[2]} {b:02x}"
                    for i, b in enumerate(bytes.fromhex(w[3]))]
        elif w[1] == "RXF":
            out += [f"{w[3]} RX {b:02x}" for b in bytes.fromhex(w[2])]
        else:
            out.append(line)
    return sorted(out, key=lambda x: int(x.split()[0]))


@pytest.mark.parametrize("name", ("reference", "two_frames", "successor_unwatched"))
def test_judges_byte_lines_read_back_from_files(tmp_path, name):
    plan = bus.draw(2, 3)
    log = bus.fly(2, plan, name)
    (tmp_path / "bus.log").write_text("\n".join(as_byte_lines(log)) + "\n")
    (tmp_path / "plan.txt").write_text(bus.plan_text(plan))
    read = bus.load_plan(tmp_path / "plan.txt")
    with open(tmp_path / "bus.log") as f:
        result = bus.evaluate(f, read)[0]
    assert failed(result) == failed(bus.evaluate(log, plan)[0])


@pytest.mark.parametrize("name", list(bus.TOLERATED2))
def test_tolerated_row_passes(name):
    for seed in SEEDS:
        _, (result, _, verdict) = judged(2, seed, name)
        assert verdict == "pass", (seed, result)


@pytest.mark.parametrize("name", list(bus.MUTANTS1))
def test_level_1_mistake_is_seen_at_level_2(name):
    for seed in SEEDS[:2]:
        _, (result, _, verdict) = judged(2, seed, name)
        assert verdict == "fail", (seed, result)


def test_rows_are_of_one_kind():
    for wrong, accepted, tolerated in ((bus.MUTANTS1, bus.ALTS1, bus.TOLERATED1),
                                       (bus.MUTANTS2, bus.ALTS2, bus.TOLERATED2)):
        assert not set(wrong) & set(accepted) and not set(wrong) & set(tolerated)
        assert not set(accepted) & set(tolerated)
    assert "relative_waits" not in bus.ALTS1 and "wait_20ms" not in bus.ALTS2


def test_measured_constants():
    log = bus.fly(1, bus.draw(1, 1), "reference")
    spans = {(len(w[2]) // 2, int(w[3]) - int(w[0])) for w in (x.split() for x in log) if w[1] == "RXF"}
    assert (8, 1) in spans and all(d == (n - 1) // bus.TX_BYTES_PER_US for n, d in spans)
    assert (21 - 1) // bus.TX_BYTES_PER_US == 5
    assert bus.SLOW_READ == 300_497 and bus.SPIN_SECONDS == 34
