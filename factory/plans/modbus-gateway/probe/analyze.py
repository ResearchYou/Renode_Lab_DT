#!/usr/bin/env python3
"""analyze.py OUTDIR...: what the clients, devices and the switch capture of each run say."""
import re
import sys
from pathlib import Path

CLIENT = {"10.0.0.11": 1, "10.0.0.12": 2}


def seconds(text):
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def tcp(data):
    if data[12:14] != b"\x08\x00" or data[23] != 6:
        return None
    ihl = (data[14] & 0x0F) * 4
    total = int.from_bytes(data[16:18], "big")
    t = 14 + ihl
    off = (data[t + 12] >> 4) * 4
    ip = lambda at: ".".join(str(b) for b in data[at:at + 4])
    return (ip(26), ip(30), int.from_bytes(data[t:t + 2], "big"), int.from_bytes(data[t + 2:t + 4], "big"),
            int.from_bytes(data[t + 4:t + 8], "big"), data[t + 13], data[t + off:14 + total])


def capture(path):
    open_req, seen = {}, set()
    requests, replies, overlap, mixed, retrans, syn, rst = {1: 0, 2: 0}, {1: 0, 2: 0}, {1: 0, 2: 0}, 0, 0, 0, 0
    example = []
    for line in path.read_text().splitlines():
        stamp, _, hexed = line.split(" ", 2)
        frame = tcp(bytes.fromhex(hexed))
        if frame is None:
            continue
        src, dst, sport, dport, seq, flags, payload = frame
        t = seconds(stamp)
        syn += bool(flags & 0x02)
        rst += bool(flags & 0x04)
        if not payload:
            continue
        retrans += (src, sport, seq) in seen
        seen.add((src, sport, seq))
        if dport == 502:
            cid = CLIENT[src]
            requests[cid] += 1
            overlap[cid] += (3 - cid) in open_req
            open_req[cid] = (t, payload)
            if 20 <= sum(requests.values()) < 28:
                example.append(f"  {t:.6f} request  c{cid} seq={payload[5]} unit={payload[0]}")
        elif sport == 502:
            cid = CLIENT[dst]
            replies[cid] += 1
            req = open_req.pop(cid, None)
            mixed += req is None or payload[1] != cid or payload[4:6] != req[1][4:6] or payload[0] != req[1][0]
            if 20 <= sum(requests.values()) < 28:
                example.append(f"  {t:.6f} answer   c{cid} seq={payload[5]} unit={payload[0]}")
    print(f"CAPTURE {path.parent.name} requests={requests} answers={replies} arrived_while_other_open={overlap} "
          f"mixed={mixed} retransmissions={retrans} syn={syn} rst={rst}")
    print("\n".join(example[:16]))


def main():
    for name in sys.argv[1:]:
        out = Path(name)
        for c in ("c1", "c2"):
            lines = (out / f"{c}.log").read_text(errors="replace").splitlines()
            head = [x for x in lines if re.search(r"BOOT|connect|DONE", x)]
            odd = [x for x in lines if re.search(r" (lost|bad) seq", x)]
            print(f"CLIENT {out.name} " + " | ".join(head) + (f" | odd lines {len(odd)}: {odd[:2]}" if odd else ""))
        gw = (out / "gw.log").read_text(errors="replace").splitlines()
        bus = [int(m[1]) for x in gw if (m := re.search(r"bus_us=(\d+)", x))]
        print(f"GW {out.name} " + " | ".join(x for x in gw if re.search(r"accept|fail|timeout|closed|errno=[1-9]", x))
              [:600] + f" | served={len(bus)} bus_us={min(bus, default=0)}..{max(bus, default=0)}")
        for d in ("d1", "d2"):
            text = (out / f"{d}.log").read_text(errors="replace")
            gaps = [int(x) for x in re.findall(r"gap_in_frame_us=(\d+)", text)]
            silence = [int(x) for x in re.findall(r"silence_before_us=(\d+)", text)]
            last = (re.findall(r"other=(\d+) resync=(\d+)", text) or [("-", "-")])[-1]
            print(f"DEVICE {out.name} {d} requests={len(gaps)} max_gap_in_frame_us={max(gaps, default=-1)} "
                  f"min_silence_before_us={min(silence[1:], default=-1)} other={last[0]} resync={last[1]}")
        capture(out / "frames.txt")


if __name__ == "__main__":
    main()
