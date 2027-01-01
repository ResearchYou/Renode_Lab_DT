"""The flown reference cut, or with a trusted line missing, is void; without one connection's
DATA it is FAIL. One STAMP line less changes nothing."""
import struct
import sys
import tarfile
import io
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402
import judge  # noqa: E402
from test_capture import with_sender  # noqa: E402

DATA = Path(__file__).parent / "data"
REFERENCE = "l1s1-reference"


@lru_cache(maxsize=None)
def flown():
    with tarfile.open(DATA / f"{REFERENCE}.tar.xz") as tar:
        def read(name):
            return io.TextIOWrapper(tar.extractfile(name), encoding="ascii",
                                    errors="replace")
        plan_text = read("plan.txt").read()
        frames = tuple(with_sender(read("frames.txt").readlines()))
        plog = tuple(read("p.log").readlines())
    return plan_text, frames, plog


def verdict(frames, plog):
    result = judge.judge(flown()[0], list(frames), list(plog))
    if "void" in result:
        return "void"
    return "fail" if judge.failed(result) else "pass"


def cuts_of(lines):
    """Lengths kept: after every 50th line and at each of the last 30 lines."""
    n = len(lines)
    return sorted(k for k in set(range(50, n, 50)) | set(range(n - 30, n)) if 0 < k < n)


def kind_cap(line):
    w = line.split()
    return w[0] if w and w[0] in ("STAMP", "END", "MODEL") else "frame"


def kind_p(line):
    w = line.split()
    return w[1] if len(w) > 1 else "?"


def without(lines, i):
    return lines[:i] + lines[i + 1:]


def test_the_whole_logs_pass():
    _plan, frames, plog = flown()
    assert frames[-1].startswith("END ") and kind_p(plog[-1]) == "END"
    assert verdict(frames, plog) == "pass"


def test_cuts_are_void_never_pass_never_fail():
    _plan, frames, plog = flown()
    counts = {}
    for label, lines, is_cap in (("frames", frames, True), ("p.log", plog, False)):
        cuts = cuts_of(lines)
        got = {}
        for k in cuts:
            got[k] = verdict(lines[:k], plog) if is_cap else verdict(frames, lines[:k])
        assert cuts and [k for k in cuts if got[k] != "void"] == [], (label, got)
        counts[label] = (len(lines), len(cuts), sum(v == "void" for v in got.values()))
    print(counts)


def test_without_model_is_void():
    _plan, frames, plog = flown()
    model = [i for i, line in enumerate(plog) if kind_p(line) == "MODEL"]
    assert model
    for i in model:
        assert verdict(frames, without(plog, i)) == "void", plog[i]


def test_without_one_sensor_frame_is_void():
    _plan, frames, plog = flown()
    udp = [i for i, line in enumerate(frames) if " len=94 " in line]
    sensors = [i for i, line in enumerate(plog) if kind_p(line) == "SENSOR"]
    assert udp and sensors
    for pos in (udp[0], udp[len(udp) // 2], udp[-1]):
        assert verdict(without(frames, pos), plog) == "void", frames[pos]
    for pos in (sensors[0], sensors[len(sensors) // 2], sensors[-1]):
        assert verdict(frames, without(plog, pos)) == "void", plog[pos]


def test_without_one_connect_is_void():
    _plan, frames, plog = flown()
    for word in ("CONNECT", "CONNECT_RESULT"):
        found = [i for i, line in enumerate(plog) if kind_p(line) == word]
        assert found
        for pos in (found[0], found[len(found) // 2], found[-1]):
            assert verdict(frames, without(plog, pos)) == "void", plog[pos]


def test_without_end_is_void():
    _plan, frames, plog = flown()
    fi = [i for i, line in enumerate(frames) if kind_cap(line) == "END"]
    pi = [i for i, line in enumerate(plog) if kind_p(line) == "END"]
    assert len(fi) == 1 and len(pi) == 1
    assert verdict(without(frames, fi[0]), plog) == "void"
    assert verdict(frames, without(plog, pi[0])) == "void"


def test_one_missing_stamp_changes_nothing():
    """A STAMP is a clock line and no evidence: nothing is measured from it. A log that is cut is void
    (above), and so is one without any STAMP; one line less leaves every judged number as it was."""
    _plan, frames, plog = flown()
    got = {}
    for label, lines, is_cap in (("frames", frames, True), ("p.log", plog, False)):
        if is_cap:
            found = [i for i, l in enumerate(lines) if kind_cap(l) == "STAMP"]
        else:
            found = [i for i, l in enumerate(lines) if kind_p(l) == "STAMP"]
        assert found
        for pos in (found[0], found[len(found) // 2], found[-1]):
            got[(label, pos)] = verdict(without(lines, pos), plog) if is_cap else \
                verdict(frames, without(lines, pos))
    assert all(v == "pass" for v in got.values()), got


def tcp_info(line, t0):
    w = line.split()
    if line.startswith(("STAMP", "END")) or not w:
        return None
    t, b = int(w[0]) - t0, bytes.fromhex(w[3] if len(w) > 3 else w[2])
    if len(b) < 34 or b[12:14] != b"\x08\x00":
        return None
    ihl = (b[14] & 0x0F) * 4
    total = struct.unpack_from(">H", b, 16)[0]
    proto = b[23]
    src, dst = b[26:30], b[30:34]
    if proto != 6 or {src, dst} != {judge.P_IP, judge.S_IP}:
        return None
    body = b[14 + ihl:14 + total]
    sport, dport = struct.unpack_from(">HH", body)
    data_at = (body[12] >> 4) * 4
    data = body[data_at:]
    if src == judge.S_IP and sport == judge.gate.SERVER_PORT:
        return (dport, "sp", data)
    if src == judge.P_IP and dport == judge.gate.SERVER_PORT:
        return (sport, "ps", data)
    return None


def test_every_data_frame_of_one_connection_taken_out_is_fail():
    _plan, frames, plog = flown()
    t0 = gen_plan.header(flown()[0])["t0_us"]
    infos = [(i, tcp_info(line, t0)) for i, line in enumerate(frames)]
    ports = sorted({inf[0] for _i, inf in infos if inf and inf[1] == "sp" and inf[2]})
    assert len(ports) >= 10
    removed_any = 0
    for port in ports:
        drop = {i for i, inf in infos if inf and inf[0] == port and inf[1] == "sp" and inf[2]}
        assert drop
        kept = [line for i, line in enumerate(frames) if i not in drop]
        got = verdict(kept, plog)
        assert got == "fail", (port, got)
        removed_any += 1
    # and one DATA segment of one connection taken out: fail, not void
    port = ports[0]
    one = sorted(i for i, inf in infos if inf and inf[0] == port and inf[1] == "sp" and inf[2])[0]
    assert verdict(without(frames, one), plog) == "fail"
    print(f"{removed_any} connections: every server DATA segment removed -> fail, never void")
