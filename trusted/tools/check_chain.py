#!/usr/bin/env python3
"""Check a chain-only run's CMU logs.

    check_chain.py /tmp/vc-chain/dump     # one line per item, exit 1 on a failure

Items: every CMU addresses, every PING comes back with its counter, and each forwarded frame
leaves its CMU 200 to 260 us after the frame it forwards arrived (on that CMU's own clock).
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

UNITS = (1, 2, 3, 4)
HOLD_US = (200, 260)
FRAME = re.compile(r"^(RX|TX) (UP|DOWN|PHY) t_us=(\d+) ([0-9a-f]+)$")
AUTO_ADDRESS = 0x01
PING = 0x06
READ_ALL = 0x03


def frames(path: Path) -> list[tuple[str, str, int, tuple[int, int, bytes] | None]]:
    out = []
    for line in path.read_text(errors="replace").splitlines():
        match = FRAME.match(line)
        if not match:
            continue
        data = bytes.fromhex(match.group(4))
        parsed = None
        if len(data) >= 6 and data[0] == 0xA5 and len(data) == data[1] + 4:
            parsed = (data[2], data[3], data[4:-2])
        out.append((match.group(1), match.group(2), int(match.group(3)), parsed))
    return out


def forward_ok(rx: tuple[int, int, bytes], tx: tuple[int, int, bytes]) -> bool:
    rcmd, raddr, rpay = rx
    tcmd, taddr, tpay = tx
    if rcmd == tcmd == AUTO_ADDRESS:
        return taddr == 0 and len(rpay) == len(tpay) == 1 and tpay[0] == (rpay[0] + 1) & 0xFF
    if rcmd == tcmd == PING:
        return taddr == raddr and len(rpay) == len(tpay) == 1 and tpay[0] == (rpay[0] + 1) & 0xFF
    if rcmd == tcmd == (0x80 | READ_ALL):
        return tpay.startswith(rpay) and len(tpay) > len(rpay)
    return (rcmd, raddr, rpay) == (tcmd, taddr, tpay)


def holds(directory: Path) -> list[tuple[int, int]]:
    out = []
    for unit in UNITS:
        events = [e for e in frames(directory / f"n{unit}.log") if e[1] in ("UP", "DOWN")]
        for i, (direction, line, t_us, parsed) in enumerate(events):
            if direction != "TX" or parsed is None:
                continue
            for d0, l0, t0, p0 in reversed(events[:i]):
                if d0 != "RX" or l0 == line:
                    continue
                if t_us - t0 > 2000:
                    break
                if p0 is not None and forward_ok(p0, parsed):
                    out.append((t_us - t0, unit))
                    break
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    directory = args.directory
    failed = 0

    for unit in UNITS:
        addressed = (directory / f"n{unit}.log").read_text(errors="replace").count("ADDRESSED")
        ok = addressed == 1
        failed += not ok
        print(f"addressed n{unit}: {'ok' if ok else f'{addressed} ADDRESSED lines'}")

    for unit in UNITS:
        want = f"RSP cmd=6 addr={unit} st={unit}"
        ok = want in (directory / "n0.log").read_text(errors="replace")
        failed += not ok
        print(f"ping {unit}: {'ok' if ok else 'no answer with counter ' + str(unit)}")

    pairs = holds(directory)
    bad = [f"n{u} {h}" for h, u in pairs if not HOLD_US[0] <= h <= HOLD_US[1]]
    print(f"hop_hold: {len(pairs)} forwarded frames, {len(bad)} outside {HOLD_US[0]}-{HOLD_US[1]} us"
          + (" " + " ".join(bad[:3]) if bad else ""))
    failed += not pairs or bool(bad)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())