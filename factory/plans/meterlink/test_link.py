"""Tests of the host model of MeterLink."""
import pytest

import link

SEEDS = tuple(range(1, 21))

# What a row names beside its named check: the checks that fail on every one of SEEDS.
ROWS1 = {
    "crc_init_zero": "framing connect reads split sequence ignores",
    "fcs_high_first": "framing connect reads split sequence ignores",
    "no_unstuff": "reads split sequence ignores",
    "no_stuff": "framing reads split",
    "fcs_unchecked": "reads ignores",
    "address_ignored": "reads sequence ignores",
    "nr_stuck": "reads split sequence ignores",
    "ns_zero": "sequence",
    "seq_not_reset": "reads split sequence",
    "no_reassembly": "reads split",
    "no_partial_rr": "split",
    "cached_value": "reads split ignores",
    "no_refuse": "connect sequence",
    "disc_ignored": "connect sequence",
    "flag_not_reused": "reads split sequence ignores",
    "dup_accepted": "once sequence",
    "no_idle": "idle-end sequence",
    "idle_500ms": "idle-end reads",
    "idle_from_connect": "idle-end reads split ignores",
    "idle_keeps_numbers": "idle-end reads sequence",
    "dup_advances": "reads split sequence ignores",
    "arm_no_unstuff": "reads split sequence ignores",
    "arm_fcs_unchecked": "ignores",
}


def judged(level, seed, name="reference"):
    plan = link.draw(level, seed)
    result, meas, verdict = link.evaluate(link.fly(plan, name), plan)
    return {c for c, why in result.items() if why}, result, meas, verdict


# ---- known answers, computed outside the code under test ----------------------------------------
def test_check_value_of_the_named_parameter_set():
    # CRC-16/X-25 (IBM-SDLC): polynomial 0x1021 reflected (0x8408), start 0xFFFF, input and
    # output reflected, final XOR 0xFFFF. Its published check value over "123456789" is 0x906E.
    assert link.fcs(b"123456789") == 0x906E


def test_frame_known_answer_by_hand():
    # CRC-16/X-25 of a single byte 0x00, by hand: c = 0xFFFF; c ^= 0 -> 0xFFFF; eight times
    # "shift right, XOR 0x8408 if a one fell out":
    #   FFFF -> 7FFF^8408=FBF7 -> 7DFB^8408=F9F3 -> 7CF9^8408=F8F1 -> 7C78^8408=F870
    #   -> 7C38 (0 fell out) -> 3E1C -> 1F0E -> 0F87;  final XOR: 0F87 ^ FFFF = F078.
    assert link.fcs(b"\x00") == 0xF078
    # stuffing: 7E -> 7D 5E, 7D -> 7D 5D, others unchanged
    assert link.stuff(bytes((0x11, 0x7E, 0x7D, 0x22))) == bytes.fromhex("117d5e7d5d22")


def unstuffed(frame_body):
    d = link.Deframer()
    out, esc = bytearray(), False
    for b in frame_body:
        d.feed(b)
        if b == link.ESC:
            esc = True
            continue
        out.append(b ^ link.XOR if esc else b)
        esc = False
    return bytes(out)


def test_stuffing_then_unstuffing_gives_every_one_and_two_byte_input():
    cases = [bytes((a,)) for a in range(256)] + [bytes((a, b)) for a in range(256) for b in range(256)]
    assert len(cases) == 65_792
    for data in cases:
        wire = link.stuff(data)
        assert link.FLAG not in wire and unstuffed(wire) == data


def test_every_one_and_two_byte_payload_passes_the_receiver():
    d = link.Deframer()
    for n in range(256):
        for info in (bytes((n,)), bytes((0x7E, n)), bytes((n, 0x7D))):
            got = [d.feed(b) for b in link.build(0x21, 0x00, info)]
            assert [g for g in got if g] == [(0x21, 0x00, info)]


def test_receive_machine():
    def feed(data):
        d = link.Deframer()
        return [f for f in map(d.feed, data) if f]

    f = link.build(0x21, 0x22, b"\x01\x02\x7e\x7d")
    want = (0x21, 0x22, b"\x01\x02\x7e\x7d")
    assert feed(f) == [want]
    assert feed(f[1:]) == []                          # no opening flag yet
    assert feed(b"\x00\x13" + f) == [want]            # noise before the flag
    assert feed(f + f[1:]) == [want, want]            # one flag closes and opens
    assert feed(b"\x7e\x7e\x7e" + f) == [want]        # idle flags
    assert feed(f[:5] + f) == [want]                  # a cut frame costs only itself
    assert feed(f[:-1] + b"\x7d\x7e" + f) == [want]   # an escape before a flag aborts
    assert feed(f[:3] + bytes((f[3] ^ 1,)) + f[4:]) == []
    assert feed(link.build(0x21, 0, bytes(65))) == []  # longer than the buffer
    assert feed(b"\x7e\x21\x00\x11\x7e" + f) == [want]


def test_window_arithmetic():
    assert link.may_send(1, 6, 4) and not link.may_send(2, 6, 4)
    assert [link.acks(nr, 6, 2) for nr in (6, 7, 0, 2, 3, 5)] == [0, 1, 2, 4, 0, 0]
    assert link.ctrl_i(9, 10) == 0x42 and link.ctrl_s(link.RNR, 3) == 0x65
    assert not link.message_complete(b"\x01\x02\x10") and link.message_complete(b"\x01\x02\x10\x00")


# ---- the draw -----------------------------------------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_draw_is_repeatable_and_has_its_guarantees(level):
    for seed in range(1, 300):
        plan = link.draw(level, seed)
        assert plan == link.draw(level, seed)
        c = link.facts(plan)
        assert c["badfcs"] == c["foreign"] == c["cut"] == 1 and c["split requests"] >= 1
        assert c["short reads"] >= 6 and c["connects"] >= 2
        assert c["probe"] == (2 if level == 1 else 1)
        windows = [s["window"] for s in plan["steps"] if s["kind"] == "connect"]
        assert all(1 <= w <= 4 for w in windows)
        reads = [s for s in plan["steps"] if s["kind"] == "read"]
        assert len({s["reg"] for s in reads}) < len(reads)          # a register read twice
        assert c["dup"] == c["long silences"] == c["probe after long quiet"] == 1
        if level == 2:
            assert c["long reads"] == 5 and c["lost frames"] == 2 and c["not ready"] == 2
            assert c["lost acknowledgements"] == 1 and c["long silences"] == 1 and c["dup"] == 1
            assert 4 in windows and min(windows) <= 2
            assert all(200 <= s["n"] <= 900 for s in reads if s["n"] > 16)


def test_weights_of_the_levels():
    # build and host-tests are the harness's checks and not in the host model
    one = sum(link.WEIGHT[c] for c in ("build", "host-tests", *link.CHECKS1))
    assert one == 26 and one + sum(link.WEIGHT[c] for c in link.CHECKS2) == 43


def test_a_register_read_twice_gives_new_bytes():
    assert link.value(7, 0x1234, 1, 8) != link.value(7, 0x1234, 2, 8)
    assert {0x7E, 0x7D} <= set(link.value(7, 0x1234, 1, 300))


# ---- reference, mutants, alternatives, silent ---------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_reference_passes(level):
    for seed in SEEDS:
        failed, result, _, verdict = judged(level, seed)
        assert verdict == "pass" and not failed, (seed, {k: v for k, v in result.items() if v})


def test_every_mutant_has_a_row():
    assert set(ROWS1) == set(link.MUTANTS1) and set(ROWS2) == set(link.MUTANTS2)
    assert len(link.MUTANTS1) >= 12 and len(link.MUTANTS2) >= 14


ROWS2 = {
    "stop_and_wait": "window-used",
    "window_4": "window-limit",
    "maxi_ignored": "frame-size",
    "rnr_as_rr": "not-ready",
    "no_resume": "not-ready long reads window-used ignores split idle-end once",
    "no_retransmit": "retransmit long reads window-used ignores split idle-end once",
    "t1_50ms": "retransmit",
    "t1_600ms": "retransmit",
    "t1_not_restarted": "retransmit",
    "ack_one": "window-used",
    "resend_newest": "retransmit long",
    "resend_oldest": "retransmit",
    "resend_wrong_data": "long",
    "no_modulo": "window-used",
    "dup_accepted": "once sequence",
    "no_idle": "idle-end sequence",
    "idle_500ms": "idle-end reads long window-used ignores split not-ready once",
    "idle_from_connect": "idle-end reads split ignores once",
    "idle_keeps_sending": "idle-end",
    "arm_no_modulo": "window-used",
    "arm_acked_one": "window-used",
    "arm_acked_any": "once",
}


@pytest.mark.parametrize("level,name", [(1, n) for n in ROWS1] + [(2, n) for n in ROWS2])
def test_mutant_fails_the_checks_of_its_row(level, name):
    mutants, rows = (link.MUTANTS1, ROWS1) if level == 1 else (link.MUTANTS2, ROWS2)
    row = set(rows[name].split())
    assert mutants[name] in row
    for seed in SEEDS:
        failed, _, _, verdict = judged(level, seed, name)
        assert verdict == "fail" and row <= failed, (seed, sorted(row - failed), sorted(failed))


@pytest.mark.parametrize("level,name", [(1, n) for n in link.ALTS1] + [(2, n) for n in link.ALTS2])
def test_alternative_passes(level, name):
    for seed in SEEDS:
        failed, result, _, verdict = judged(level, seed, name)
        assert verdict == "pass", (seed, {k: v for k, v in result.items() if v})


@pytest.mark.parametrize("level", (1, 2))
def test_alternatives_differ_from_the_reference_on_the_wire_or_in_time(level):
    plan = link.draw(level, 1)
    ref = link.fly(plan)
    for name in link.ALTS1 if level == 1 else link.ALTS2:
        if name not in ("t1_250ms", "relative_waits", "idle_poll_100ms",
                        "other_codec", "stored_frames"):  # the same bytes: other code only
            assert link.fly(plan, name) != ref, name
    if level == 2:
        for name in ("t1_250ms", "relative_waits"):
            assert link.fly(plan, name) != ref, name


@pytest.mark.parametrize("level", (1, 2))
def test_a_silent_firmware_passes_only_run_completes(level):
    for seed in SEEDS:
        failed, result, _, verdict = judged(level, seed, "silent")
        assert verdict == "fail" and failed == set(result) - {"run-completes"}


# ---- the validator ------------------------------------------------------------------------------
def test_a_repetition_may_be_paced_up_to_its_limit(monkeypatch):
    # Renode, so02: a right design that paces its repetition was refused on 20 of 20 draws
    longest = 0
    for seed in SEEDS:
        failed, _, meas, _ = judged(2, seed, "paced_all_5ms")
        assert not failed, seed
        longest = max(longest, *meas["again"])
    assert 10_000 < longest <= 0.75 * link.V_AGAIN
    monkeypatch.setattr(link, "V_AGAIN", longest - 1_000)
    assert any(judged(2, seed, "paced_all_5ms")[0] == {"retransmit"} for seed in SEEDS)


def test_a_repetition_owes_what_is_neither_sent_nor_acknowledged():
    plan = link.draw(2, 5)
    log = link.fly(plan, "resend_oldest")
    why = link.evaluate(log, plan)[0]["retransmit"]
    assert "not sent again within 25 ms of the first" in why


@pytest.mark.parametrize("level", (1, 2))
def test_a_log_without_the_readers_own_lines_is_void(level):
    plan = link.draw(level, 3)
    log = link.fly(plan)
    for broken in ([x for x in log if " STAMP" not in x],
                   [x for x in log if " EV step " not in x],
                   [x for x in log if not x.endswith(" END")],
                   log[:len(log) // 2],
                   []):
        with pytest.raises(link.Void):
            link.evaluate(broken, plan)


def test_a_flood_after_the_log_is_judged_not_void():
    plan = link.draw(1, 3)
    log = link.fly(plan)
    end = plan["end"]
    extra = [f"{end - 10} RX 41"]
    result = link.evaluate(log[:-1] + extra + log[-1:], plan)[0]
    assert result["framing"]


@pytest.mark.parametrize("name", ("reference", "stop_and_wait", "resend_oldest"))
def test_judges_a_log_read_back_from_a_file(tmp_path, capsys, name):
    plan = link.draw(2, 5)
    log = link.fly(plan, name)
    (tmp_path / "reader.log").write_text("\n".join(log) + "\n")
    code = link.main(["--judge", str(tmp_path / "reader.log"), "--level", "2", "--seed", "5"])
    assert code == (0 if name == "reference" else 1)
    assert ("verdict pass" if name == "reference" else "verdict fail") in capsys.readouterr().out
