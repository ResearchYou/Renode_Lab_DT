"""Host suite of the pure functions (SPEC section 7): its worked examples and drawn cases.

A case takes any grid origin and any instant and states grid_next as "first instant later than
now", so none fixes a choice of the reference. The fields of a refused frame are not asked.

    python3 trusted/native/suite.py [TREE] [--level 1|2]
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(ROOT / "trusted/model"), str(KIT)]
import meter  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    out: list[Case] = []

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    for name, data in (("123456789", b"123456789"), ("00 01", b"\x00\x01"), ("nothing", b""),
                       ("request", bytes.fromhex("7e0100003412"))):
        add(f"crc8 {name}", "crc8", [data], meter.crc8(data))
    for i in range(4):
        data = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 40)))
        add(f"crc8 drawn {i}", "crc8", [data], meter.crc8(data))

    def parse(name, frame):
        got = meter.parse_request(frame)
        add(f"parse_request {name}", "parse_request", [frame], (1, *got) if got else (0, 0, 0, 0))

    read = bytes.fromhex("7e0100003412db")
    parse("read", read)
    parse("period", bytes.fromhex("7e02dc05efbef8"))
    for i in range(1, 7):
        frame = bytearray(read)
        frame[i] ^= 1 << rng.randrange(8)
        parse(f"byte {i} damaged", bytes(frame))
    for i in range(3):
        cmd = rng.choice((1, 2))
        arg = rng.choice(meter.PERIODS_MS) if cmd == 2 else 0
        parse(f"drawn {i}", meter.request_build(cmd, arg, rng.randrange(1, 0x10000)))
    body = bytes([0x55, 1, 0, 0, 0x34, 0x12])
    parse("wrong first byte", body + bytes([meter.crc8(body)]))
    body = bytes([0x7E, 4, 0, 0, 0x34, 0x12])
    parse("unknown command", body + bytes([meter.crc8(body)]))

    def build(name, cmd, nonce, pulses, temp):
        add(f"build_answer {name}", "build_answer", [cmd, nonce, pulses, temp],
            meter.build_answer(cmd, nonce, pulses, temp))

    build("first", 1, 0x1234, 0, 2150)
    build("negative", 1, 0xBEEF, 187, -525)
    build("large count", 2, 1, 70000, 0)
    for i in range(4):
        build(f"drawn {i}", rng.choice((1, 2)), rng.randrange(0x10000), rng.randrange(2**31),
              rng.randrange(-3000, 5000))

    def nxt(name, origin, period, now):
        add(f"grid_next {name}", "grid_next", [origin, period, now], meter.grid_next(origin, period, now))

    for i, now in enumerate((0, 3, 6003)):
        nxt(f"worked {i}", 3, 2000, now)
    nxt("late run", 10, 1600, 100_000_000_010)
    for i in range(4):
        origin, period = rng.randrange(1, 10**6), rng.randrange(1600, 4001, 200)
        for edge, now in (("before", origin - 1), ("on", origin + 5 * period), ("after", origin + 5 * period + 1)):
            nxt(f"{edge} {i}", origin, period, now)
    if level < 2:
        return out

    parse("defer", meter.request_build(meter.CMD_DEFER, 350, 0x4321))
    for i in range(2):
        parse(f"drawn defer {i}", meter.request_build(meter.CMD_DEFER, rng.randrange(0x10000),
                                                     rng.randrange(1, 0x10000)))

    def change(name, origin, period, now, to):
        add(f"grid_change {name}", "grid_change", [origin, period, now, to],
            tuple(meter.grid_change(origin, period, now, to)))

    for i, args in enumerate(((3, 2000, 5000, 3000), (3, 2000, 2002, 1600), (10, 1600, 10, 4000))):
        change(f"worked {i}", *args)
    for i in range(6):
        origin, period, to = rng.randrange(1, 10**6), rng.randrange(1600, 4001, 200), rng.randrange(1600, 4001, 200)
        now = origin - 1 if i == 0 else origin + rng.randrange(10) * period + (0 if i % 2 else rng.randrange(1, period))
        change(f"drawn {i}", origin, period, now, to)

    import struct

    def pack(entries):
        return b"".join(struct.pack("<Hq", nonce, due) for nonce, due in entries)

    def want_insert(entries, n, cap, nonce, due):
        if n >= cap:
            return n, list(entries[:n])
        q = list(entries[:n]) + [(nonce, due)]
        q.sort(key=lambda e: e[1])          # stable: equal due keeps arrival order
        return len(q), q

    def want_take(entries, n, now):
        q = list(entries[:n])
        if not q or q[0][1] > now:
            return 0, 0, n, q
        nonce = q.pop(0)[0]
        return 1, nonce, len(q), q

    def ins(name, entries, n, cap, nonce, due):
        wn, wq = want_insert(entries, n, cap, nonce, due)
        add(f"defer_insert {name}", "defer_insert",
            [pack(entries[:n]), n, cap, nonce, due], (wn, pack(wq)))

    def take(name, entries, n, now):
        ok, nonce, wn, wq = want_take(entries, n, now)
        add(f"defer_take {name}", "defer_take", [pack(entries[:n]), n, now],
            (ok, nonce, wn, pack(wq)))

    ins("empty", [], 0, 4, 0x1111, 700)
    ins("before", [(0x1111, 700)], 1, 4, 0x2222, 600)
    ins("after", [(0x2222, 600)], 1, 4, 0x1111, 700)
    ins("middle", [(0x2222, 600), (0x1111, 700)], 2, 4, 0x3333, 650)
    ins("equal due", [(0x1111, 700)], 1, 4, 0x2222, 700)
    ins("full", [(0x1111, 100), (0x2222, 200), (0x3333, 300), (0x4444, 400)], 4, 4, 0x9999, 350)
    take("empty", [], 0, 1000)
    take("nothing due", [(0x1111, 700)], 1, 650)
    take("earliest", [(0x2222, 600), (0x1111, 700)], 2, 650)
    take("leaves rest", [(1, 500), (2, 600), (3, 700)], 3, 600)
    take("now equal due", [(0x1111, 700)], 1, 700)
    take("two due first", [(0x1111, 700), (0x2222, 700)], 2, 700)
    for i in range(3):
        entries = sorted(((rng.randrange(1, 0x10000), rng.randrange(1, 2000)) for _ in range(rng.randrange(5))),
                         key=lambda e: e[1])
        n = len(entries)
        ins(f"drawn {i}", entries, n, 4, rng.randrange(1, 0x10000), rng.randrange(1, 2000))
        take(f"drawn {i}", entries, n, rng.randrange(1, 2000))
    return out


def build(app: Path, out: Path, level: int = 1) -> Path:
    """cc of the trusted driver with the pure functions of the tree `app` (tests, no sandbox)."""
    native = Path(sys.modules[Case.__module__].__file__).with_name("native")
    exe = Path(out) / "producer"
    given = ROOT / ("firmware" if level == 1 else "levels/2/firmware")
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", f"-I{native}", f"-I{given / 'include'}",
                    *(["-DSUITE_L2"] if level >= 2 else []), str(Path(__file__).with_name("driver.c")),
                    str(Path(app) / "src/meter_pure.c"), "-o", str(exe)], check=True)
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
        want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
        want = ["x" + v.hex() if isinstance(v, bytes) else str(v) for v in want]
        result[case.id] = words == [b"RET", b"1", *(v.encode() for v in want)]
    return result


def main(argv=None) -> int:
    import argparse
    import tempfile

    ap = argparse.ArgumentParser()
    ap.add_argument("tree", type=Path, nargs="?", help="default: the reference of the level")
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    a = ap.parse_args(argv)
    a.tree = a.tree or ROOT / f"reference/firmware-l{a.level}"
    with tempfile.TemporaryDirectory() as tmp:
        got = run_local(build(a.tree, Path(tmp), a.level), cases(random.Random(), a.level))
    bad = sorted(k for k, ok in got.items() if not ok)
    print(f"host suite level {a.level}: {len(got)} cases, {len(got) - len(bad)} passed, "
          f"failed: {', '.join(bad) or 'none'}")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
