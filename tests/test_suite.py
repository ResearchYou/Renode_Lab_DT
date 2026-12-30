"""The MeterLink host-suite cases: every expectation agrees with trusted/model/link.py, counts
and the full argument products of ml_may_send and ml_acked, and the helper that compiles a codec
with the trusted driver for the host-design tests."""
import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "native"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(KIT))

import link  # noqa: E402
import suite  # noqa: E402


def compile_producer(tmp_path, codec, level=1):
    """Compile a codec with trusted/native/driver.c as grade.py's hostjudge does."""
    exe = Path(tmp_path) / f"producer-{Path(codec).stem}-l{level}"
    cmd = ["cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", f"-DLEVEL={level}",
           "-I", str(ROOT / "firmware/tests/shim"),
           "-I", str(ROOT / "firmware/include"),
           "-I", str(KIT / "labkit/native"),
           str(ROOT / "trusted/native/driver.c"), str(codec), "-o", str(exe)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return exe


def _wire_args(args):
    out = []
    for value in args:
        if isinstance(value, (bytes, bytearray)):
            out.append("x" + value.hex())
        else:
            out.append(str(int(value)))
    return " ".join(out)


def _decode(word):
    return bytes.fromhex(word[1:]) if word[:1] == b"x" else int(word)


def run_suite_cases(exe, cases):
    """Run suite cases through the driver's CALL/RET protocol; return the failed case ids."""
    reader, writer = os.pipe()
    proc = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, pass_fds=(writer,),
                            env={**os.environ, "LABKIT_REPLY_FD": str(writer)})
    os.close(writer)
    failures = []
    try:
        reply = os.fdopen(reader, "rb")
        for seq, case in enumerate(cases, 1):
            line = f"CALL {seq} {case.call} {_wire_args(case.args)}\n".encode("ascii")
            proc.stdin.write(line)
            proc.stdin.flush()
            got = reply.readline()
            if not got:
                break
            words = got.split()
            assert words[:2] == [b"RET", str(seq).encode()], (case.id, got)
            values = tuple(_decode(w) for w in words[2:])
            want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
            if values != want:
                failures.append((case.id, values, want))
        reply.close()
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    return failures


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
    assert len(by_call["ml_may_send"]) == 2 + 280
    assert len(by_call["ml_acked"]) == 3 + 512
    assert len(by_call["rx_reset"]) == len({c.group for c in by_call["ml_rx_byte"]})
    assert len({c.id for c in cases}) == len(cases)

    may = {c.args for c in by_call["ml_may_send"]}
    assert may == {(vs, va, w) for vs in range(8) for va in range(8) for w in range(1, 8)
                   if (vs - va) % 8 <= w}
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
    assert len([c for c in level2 if c.call == "ml_may_send"]) == 2 + 280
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