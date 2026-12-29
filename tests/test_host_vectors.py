"""Every expected byte in firmware/tests/test_frame.c is recomputed from trusted/model/link.py."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))

import link  # noqa: E402

SRC = (ROOT / "firmware" / "tests" / "test_frame.c").read_text(encoding="ascii")


def arrays():
    out = {}
    for m in re.finditer(r"static const uint8_t (\w+)\[\] = \{([^}]*)\};", SRC):
        out[m.group(1)] = [int(x.strip(), 0) for x in m.group(2).split(",") if x.strip()]
    return out


def table(struct_name):
    m = re.search(r"static const struct " + struct_name + r" \w+\[\] = \{(.*?)\n\};", SRC, re.S)
    assert m, struct_name
    rows = []
    for line in m.group(1).splitlines():
        line = line.strip().rstrip(",")
        if not line.startswith("{"):
            continue
        assert line.endswith("}")
        body = line[1:-1].split(",")
        name = body[0].strip().strip('"')
        rows.append((name, [x.strip() for x in body[1:]]))
    return rows


def arr(A, name, n):
    assert name in A, name
    v = bytes(A[name][:n])
    assert len(A[name]) == n, f"{name}: {len(A[name])} bytes, case says {n}"
    return v


def test_host_vectors_match_model():
    A = arrays()
    seen_names = []

    fcs = table("fcs_case")
    assert len(fcs) == 2
    for name, f in fcs:
        seen_names.append(name)
        data = arr(A, f[0], int(f[1]))
        want = int(f[2], 0)
        assert data == b"123456789" if name.endswith("123456789") else data == b"\x00"
        assert link.fcs(data) == want, f"{name}: link.fcs={link.fcs(data):04x}, case={want:04x}"

    builds = table("build_case")
    assert len(builds) == 6
    for name, f in builds:
        seen_names.append(name)
        addr, ctrl = int(f[0], 0), int(f[1], 0)
        info_n = int(f[3])
        info = arr(A, f[2], info_n) if info_n else b""
        want_n = int(f[5])
        want = arr(A, f[4], want_n)
        got = link.build(addr, ctrl, info)
        assert got == want, f"{name}: link.build={got.hex()} case={want.hex()}"

    rx_vecs = table("rx_vec")
    assert len(rx_vecs) == 6
    for _, f in rx_vecs:
        addr, ctrl = int(f[0], 0), int(f[1], 0)
        info_n = int(f[3])
        info = arr(A, f[2], info_n) if info_n else b""
        frame_n = int(f[5])
        frame = arr(A, f[4], frame_n)
        assert link.build(addr, ctrl, info) == frame
        d = link.Deframer()
        got = None
        for b in frame:
            got = d.feed(b)
        assert got == (addr, ctrl, info)

    connect = bytes(A["B_CONNECT_OUT"])
    assert len(A["B_CONNECT_OUT"]) == 8
    flip = bytes(A["RX_BITFLIP"])
    assert len(flip) == len(connect)
    diff = [i for i, (a, b) in enumerate(zip(connect, flip)) if a != b]
    assert len(diff) == 1 and (connect[diff[0]] ^ flip[diff[0]]).bit_count() == 1
    d = link.Deframer()
    assert [d.feed(b) for b in connect][-1] == (0x21, 0x93, bytes((0x04, 0x30)))
    d = link.Deframer()
    assert not any(d.feed(b) for b in flip)

    prefix = bytes(A["RX_PREFIX"])
    assert len(prefix) == 5 and prefix == connect[:5]
    refused = bytes(A["B_REFUSED_OUT"])
    assert refused == link.build(0x21, 0x1F, b"")
    d = link.Deframer()
    assert not any(d.feed(b) for b in prefix)
    assert [d.feed(b) for b in refused][-1] == (0x21, 0x1F, b"")

    esc = bytes(A["RX_ESC_TAIL"])
    assert len(esc) == 9 and esc[:7] == connect[:7] and esc[7:] == bytes((0x7D, 0x7E))
    d = link.Deframer()
    assert not any(d.feed(b) for b in esc)
    d = link.Deframer()
    assert [d.feed(b) for b in connect][-1] == (0x21, 0x93, bytes((0x04, 0x30)))

    may = table("may_case")
    assert len(may) == 2
    for name, f in may:
        seen_names.append(name)
        vs, va, window, want = int(f[0]), int(f[1]), int(f[2]), f[3] == "true"
        assert link.may_send(vs, va, window) is want, name

    ack = table("ack_case")
    assert len(ack) == 3
    for name, f in ack:
        seen_names.append(name)
        nr, va, vs, want = int(f[0]), int(f[1]), int(f[2]), int(f[3])
        assert link.acks(nr, va, vs) == want, name

    expected = {"ml_fcs_examples", "ml_build_examples", "ml_rx_byte_examples",
                "ml_may_send_examples", "ml_acked_examples"}
    runner = SRC[SRC.index("/* ---- runner"):]
    named = set(re.findall(r'"(ml_\w+_examples)"', runner))
    assert named == expected
    assert set(seen_names) == {r[0] for t in (fcs, builds, may, ack) for r in t}