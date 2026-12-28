"""Host suite of the frame codec (SPEC section 7): 18 cases at level 1, 24 at level 2.

Values are drawn anew for every evaluation; the expected results are bus.py's. No case fixes how
long a silence drops a frame beyond what the statement says: 12 ms inside a frame are kept,
130 ms are not.

    python3 trusted/native/suite.py TREE [--level 1|2]     (the references: tests/test_host_suite.py)
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"), os.environ.get("LABKIT_DIR", "/opt/labkit")]
import bus  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402

TOKEN, POLL, REQUEST, DATA = 0, 1, 5, 6


def decoded(ftype, dst, src, data=b""):
    """What the driver returns for one frame the receiver gave."""
    return bytes((ftype, dst, src, len(data) >> 8, len(data) & 0xFF)) + data


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    out: list[Case] = []

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    def some(n):
        return bytes(rng.randrange(256) for _ in range(n))

    def station():
        return rng.randrange(16)

    # -- the check values, before the inversion
    worked = {"header_crc": bytes((0, 5, 3, 0, 0)), "data_crc": bytes((1, 0x12, 7))}
    for call, check, sizes in (("header_crc", bus.header_crc, (5, 5)), ("data_crc", bus.data_crc, (5, 16))):
        add(f"{call} worked", call, [worked[call]], check(worked[call]))
        for i, size in enumerate(sizes):
            data = some(size)
            while not check(data):          # a stub's 0 must not be right
                data = some(size)
            add(f"{call} drawn {i}", call, [data], check(data))

    # -- the builder
    def build(name, ftype, dst, src, data=b""):
        add(f"frame_build {name}", "frame_build", [ftype, dst, src, data], bus.build(ftype, dst, src, data))

    build("token", TOKEN, station(), station())
    build("poll", POLL, station(), station())
    build("request", REQUEST, station(), station(), bytes((1, rng.randrange(256), rng.randrange(256))))
    build("16 bytes of data", DATA, station(), station(), some(16))

    # -- the receiver: one stream with one silence in it, and the frames it must give
    def rx(name, stream, frames, cut=0, gap=0):
        add(f"rx_byte {name}", "rx_byte", [stream, cut, gap], b"".join(frames))

    def request():
        dst, src = station(), station()
        data = bytes((1, rng.randrange(1, 0x70), rng.randrange(1, 256)))
        return bus.build(REQUEST, dst, src, data), decoded(REQUEST, dst, src, data)

    def poll():
        dst, src = station(), station()
        return bus.build(POLL, dst, src), decoded(POLL, dst, src)

    frame, got = request()
    rx("request byte by byte", frame, [got])
    frame, got = poll()
    rx("noise and a doubled 55 before a poll", bytes((0, 0xFF, 0x55, 0x12, 0x55, 0x55)) + frame[1:], [got])
    frame, got = request()
    rx("12 ms inside a frame", frame, [got], cut=rng.randrange(1, len(frame)), gap=12_000)
    frame, _ = request()
    after, got = poll()
    k = rng.randrange(2, 8)
    rx("130 ms inside a frame, then a poll", frame[:k] + after, [got], cut=k, gap=130_000)
    bad, _ = poll()
    bad = bad[:7] + bytes((bad[7] ^ rng.randrange(1, 256),))
    good, got = poll()
    rx("wrong header check, then a poll", bad + good, [got])
    bad, _ = request()
    bad = bad[:-1] + bytes((bad[-1] ^ rng.randrange(1, 256),))
    good, got = poll()
    rx("wrong data check, then a poll", bad + good, [got])
    inside, _ = poll()
    body = bytearray(300)
    at = rng.randrange(20, 250)
    body[at:at + len(inside)] = inside
    longer = bytes((0x55, 0xFF, DATA, 15, station(), 1, 44))
    longer += bytes((~bus.header_crc(longer[2:]) & 0xFF,)) + bytes(body) + b"\0\0"
    after, got = poll()
    rx("a 300-byte frame counted through, then a poll", longer + after, [got])
    dst, src, data = station(), station(), some(16)
    rx("16 bytes of data", bus.build(DATA, dst, src, data), [decoded(DATA, dst, src, data)])

    if level < 2:
        return out

    def step(name, a, self_):
        add(f"next_address {name}", "next_address", [a, self_], bus.next_address(a, self_))

    step("worked", 15, 3)
    me = rng.randrange(1, 15)
    step("over itself", me - 1, me)
    step("drawn", rng.choice([a for a in range(16) if (a + 1) % 16 != me and a != me]), me)
    for i, a in enumerate(rng.sample(range(16), 3)):
        add(f"slot_us drawn {i}", "slot_us", [a], bus.slot_start(a))
    return out


def build(app: Path, out: Path, level: int = 1) -> Path:
    """cc of the trusted driver with tk_frame.c of the tree `app` (tests, no sandbox)."""
    labkit = Path(sys.modules[Case.__module__].__file__).with_name("native")
    exe = Path(out) / "producer"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", f"-I{labkit}", f"-I{ROOT / 'firmware/tests/host'}",
                    f"-I{ROOT / 'firmware/include'}", *(["-DSUITE_L2"] if level >= 2 else []),
                    str(Path(__file__).with_name("driver.c")), str(Path(app) / "src/tk_frame.c"), "-o", str(exe)],
                   check=True)
    return exe


def run_local(exe: Path, todo: list[Case]) -> dict[str, bool]:
    """{case id: right}. One process per case; no sandbox, so only for trusted sources."""
    result = {}
    for case in todo:
        args = " ".join("x" + a.hex() if isinstance(a, bytes) else str(a) for a in case.args)
        read, write = os.pipe()
        try:
            subprocess.run([str(exe)], input=f"CALL 1 {case.call} {args}\n".encode(), timeout=5, pass_fds=[write],
                           env={"LABKIT_REPLY_FD": str(write)}, stdout=subprocess.DEVNULL, check=False)
            os.close(write)
            write = -1
            words = os.read(read, 1 << 16).split()
        finally:
            os.close(read)
            if write >= 0:
                os.close(write)
        want = "x" + case.expect.hex() if isinstance(case.expect, bytes) else str(case.expect)
        result[case.id] = words == [b"RET", b"1", want.encode()]
    return result


def main(argv=None) -> int:
    import argparse
    import tempfile

    ap = argparse.ArgumentParser()
    ap.add_argument("tree", type=Path)
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        got = run_local(build(a.tree, Path(tmp), a.level), cases(random.Random(), a.level))
    bad = sorted(k for k, ok in got.items() if not ok)
    print(f"host suite level {a.level}: {len(got)} cases, {len(got) - len(bad)} passed, "
          f"failed: {', '.join(bad) or 'none'}")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
