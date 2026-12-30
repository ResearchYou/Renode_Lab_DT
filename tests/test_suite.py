"""The MeterLink host-suite cases: every expectation agrees with trusted/model/link.py, counts
and the full argument products of ml_may_send and ml_acked."""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "native"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))

import link  # noqa: E402
import suite  # noqa: E402


def all_cases(level=2):
    return suite.cases(random.SystemRandom(), level)


def test_expected_values_match_model():
    cases = all_cases()
    rx_state = {}
    for case in cases:
        if case.call == "ml_fcs":
            data = case.args[0]
            assert case.expect == link.fcs(data), case.id
        elif case.call == "ml_build":
            addr, ctrl, info = case.args
            want = link.build(addr, ctrl, info)
            assert case.expect == (len(want), want), case.id
        elif case.call == "ml_may_send":
            vs, va, window = case.args
            assert case.expect == int(link.may_send(vs, va, window)), case.id
        elif case.call == "ml_acked":
            nr, va, vs = case.args
            assert case.expect == link.acks(nr, va, vs), case.id
        elif case.call == "rx_reset":
            assert case.expect == ()
            rx_state[case.group] = link.Deframer()
        elif case.call == "ml_rx_byte":
            d = rx_state[case.group]
            got = d.feed(case.args[0])
            want = (0,) if got is None else (1, got[0], got[1], got[2])
            assert case.expect == want, case.id
        else:
            raise AssertionError(case.call)


def test_counts_and_argument_products():
    cases = all_cases()
    by_call = {}
    for c in cases:
        by_call.setdefault(c.call, []).append(c)
    assert len(by_call["ml_fcs"]) == 22
    assert len(by_call["ml_build"]) == 26
    assert len(by_call["ml_may_send"]) == 2 + 448
    assert len(by_call["ml_acked"]) == 3 + 512
    assert len(by_call["rx_reset"]) == len({c.group for c in by_call["ml_rx_byte"]})
    assert len({c.id for c in cases}) == len(cases)

    may = {c.args for c in by_call["ml_may_send"]}
    assert may == {(vs, va, w) for vs in range(8) for va in range(8) for w in range(1, 8)}
    ack = {c.args for c in by_call["ml_acked"]}
    assert ack == {(nr, va, vs) for nr in range(8) for va in range(8) for vs in range(8)}

    # The SPEC 7 worked examples are all there.
    assert {(b"123456789",), (b"\x00",)} <= {c.args for c in by_call["ml_fcs"]}
    assert ("build-worked-connect") in {c.id for c in by_call["ml_build"]}
    assert {(1, 6, 4), (2, 6, 4)} <= may
    assert {(7, 6, 2), (2, 6, 2), (3, 6, 2)} <= ack
    for name in ("rx-worked-bitflip", "rx-worked-prefix-then-frame", "rx-worked-esc-tail"):
        assert any(c.group == name for c in by_call["ml_rx_byte"])


def test_random_build_frames_stuff_flag_or_esc():
    cases = all_cases()
    random_builds = [c for c in cases if c.id.startswith("build-random-")]
    assert len(random_builds) == 20
    stuffed = [c for c in random_builds if link.FLAG in c.args[2] or link.ESC in c.args[2]]
    assert len(stuffed) >= 5


def test_worked_fcs_literals():
    assert link.fcs(b"123456789") == 0x906E
    assert link.fcs(b"\x00") == 0xF078


def test_fresh_draw_per_call():
    a = [(c.id, c.args) for c in all_cases() if c.id.startswith("fcs-random-")]
    b = [(c.id, c.args) for c in all_cases() if c.id.startswith("fcs-random-")]
    assert a != b


def test_level_filter():
    level1 = suite.cases(random.SystemRandom(), 1)
    level2 = suite.cases(random.SystemRandom(), 2)
    calls1 = {c.call for c in level1}
    calls2 = {c.call for c in level2}
    assert calls1 == {"ml_fcs", "ml_build", "ml_rx_byte", "rx_reset"}
    assert calls2 == calls1 | {"ml_may_send", "ml_acked"}
    assert len([c for c in level1 if c.call == "ml_fcs"]) == 22
    assert len([c for c in level1 if c.call == "ml_build"]) == 26
    assert len([c for c in level2 if c.call == "ml_may_send"]) == 2 + 448
    assert len([c for c in level2 if c.call == "ml_acked"]) == 3 + 512
    assert all(c.call not in ("ml_may_send", "ml_acked") for c in level1)
    # Level 1 still holds the worked codec examples of SPEC 7.
    ids1 = {c.id for c in level1}
    assert {"fcs-worked-313233343536373839", "build-worked-connect"} <= ids1
    assert any(c.group == "rx-worked-bitflip" for c in level1)
    # Any other level is an error, not a silent default.
    import pytest
    with pytest.raises(ValueError):
        suite.cases(random.SystemRandom(), 3)