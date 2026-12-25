#!/usr/bin/env python3
"""Summarise the eth02 variants: echo results, cost, determinism, the disconnection, captured frames."""
import json
import re
import sys
from pathlib import Path

MACS = {"020000000001": "client", "020000000002": "server", "020000000003": "noise", "ffffffffffff": "bcast"}
FLAGS = ((0x02, "SYN"), (0x10, "ACK"), (0x08, "PSH"), (0x01, "FIN"), (0x04, "RST"))


def frames(path):
    """(seconds, length, hex) per captured frame."""
    out = []
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        stamp, length, data = line.split()
        h, m, s = stamp.split(":")
        out.append((int(h) * 3600 + int(m) * 60 + float(s), int(length[4:]), data))
    return out


def decode(data):
    b = bytes.fromhex(data)
    who = f"{MACS.get(data[12:24], data[12:24])}>{MACS.get(data[:12], data[:12])}"
    kind = data[24:28]
    if kind == "0806":
        return f"{who} ARP {'request' if b[21] == 1 else 'reply'}"
    if kind != "0800":
        return f"{who} ethertype=0x{kind}"
    ihl = (b[14] & 15) * 4
    total = int.from_bytes(b[16:18], "big")
    at = 14 + ihl
    if b[23] == 17:
        return f"{who} UDP dport={int.from_bytes(b[at + 2:at + 4], 'big')} payload={total - ihl - 8}"
    if b[23] != 6:
        return f"{who} IPv4 proto={b[23]}"
    seq, ack = (int.from_bytes(b[at + i:at + i + 4], "big") for i in (4, 8))
    payload = total - ihl - (b[at + 12] >> 4) * 4
    flags = "|".join(n for bit, n in FLAGS if b[at + 13] & bit)
    return f"{who} TCP {flags} seq={seq} ack={ack} payload={payload}"


def first_difference(a, b):
    x, y = a.read_text(errors="replace").splitlines(), b.read_text(errors="replace").splitlines()
    for i, (p, q) in enumerate(zip(x, y)):
        if p != q:
            return f"DIFFER line {i + 1}: {p[:120]!r} != {q[:120]!r}"
    if len(x) != len(y):
        return f"DIFFER lengths {len(x)} != {len(y)}"
    return f"identical ({len(x)} lines)"


def main():
    root = Path(sys.argv[1])
    variants = [v for v in sys.argv[2:] if (root / v).is_dir()]
    for v in variants:
        d = root / v
        info = json.loads((d / "run.json").read_text())
        client = (d / "client.log").read_text(errors="replace").splitlines()
        late = [l for l in client if " late " in l]
        bad = [l for l in client if " bad " in l or " send_fail " in l]
        done = [l for l in client if l.startswith("DONE") or " DONE " in l]
        cap = frames(d / "frames.txt")
        print(f"== {v}: wall_s={info['wall_seconds']} cpu_s={info['cpu_seconds']} "
              f"end_reached={info['end_reached']} frames={len(cap)} late_lines={len(late)} bad_lines={len(bad)}")
        print(done[0] if done else f"NO DONE LINE; last client line: {client[-1] if client else '(empty)'}")
        for line in bad[:5]:
            print(line)
        noise = d / "noise.log"
        if noise.exists():
            print(noise.read_text(errors="replace").strip().splitlines()[-1])
    if {"two-a", "two-b"} <= set(variants):
        for name in ("client.log", "server.log", "frames.txt"):
            print(f"DETERMINISM two-a vs two-b {name}: {first_difference(root / 'two-a' / name, root / 'two-b' / name)}")
    if "disturb" in variants:
        client = (root / "disturb" / "client.log").read_text(errors="replace").splitlines()
        late = [l for l in client if " late " in l]
        print(f"== disturb: client disconnected 10.0 to 10.5 s; {len(late)} requests more than 100 ms late")
        for line in late[:3] + (["..."] if len(late) > 6 else []) + late[3:][-3:]:
            print(line)
        first = next((m for l in late if (m := re.search(r"echo_t_us=(\d+)", l))), None)
        if first:
            print(f"FIRST_ECHO_AFTER_DISCONNECT t_us={first[1]} after_disconnect_ms={(int(first[1]) - 10_000_000) / 1000:.1f} "
                  f"after_reconnect_ms={(int(first[1]) - 10_500_000) / 1000:.1f}")
        cap = frames(root / "disturb" / "frames.txt")
        window = [f for f in cap if 9.97 <= f[0] <= 12.0]
        print(f"== disturb frames seen by the switch 9.97 to 12.0 s: {len(window)}; first 30")
        for t, n, data in window[:30]:
            print(f"{t:.6f} len={n} {decode(data)}")
        seen, again = set(), []
        for t, _, data in cap:
            text = decode(data)
            if "TCP" in text and not text.endswith("payload=0"):
                key = re.sub(r" ack=\d+", "", text)
                if key in seen:
                    again.append(f"{t:.6f} {text}")
                seen.add(key)
        print(f"== disturb: data segments the switch saw twice (retransmissions): {len(again)}")
        print("\n".join(again[:8]))
    if "two-a" in variants:
        print("== first ten captured frames (two-a)")
        for t, n, data in frames(root / "two-a" / "frames.txt")[:10]:
            print(f"{t:.6f} len={n} {decode(data)}\n  {data}")


if __name__ == "__main__":
    main()
