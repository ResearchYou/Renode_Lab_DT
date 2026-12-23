#!/usr/bin/env python3
"""Check a gateway transfer run from the gateway log and the test station logs (sp-04a).

    check_transfer.py [--virt-s S] GW_LOG TS_LOG [TS_LOG ...]

Prints one line per station seen in the logs:
    st=<id> bytes=<n> done_s=<virtual s> sha=<ok|bad>
then the gateway's largest byte count in any 1 s window inside VIRT_S (over the tx frames it
logged, frame overhead included), then "transfer: PASS|FAIL" (exit 0 only on PASS).

VIRT_S is the virtual seconds the run lasted (default 30, the run_gateway.sh default). The
check judges within that time: every 1 s window it measures ends before VIRT_S, frames or
station events at or after VIRT_S are ignored, and a transfer still running at VIRT_S is a
FAIL that says so.

Rules for PASS:
  - every station present in the test station logs or served by the gateway is done with sha ok
    before VIRT_S;
  - every DATA in the gateway log answers a GET from the same station (same image id,
    offset; length <= min(max_bytes, image size - offset)), and every station gets DATA;
  - no 1 s of virtual time inside VIRT_S carries more than 1920 bytes of gateway tx airtime
    (19,200 baud 8N1; frame overhead counts);
  - no station aborts.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

AIR_BYTES_PER_S = 1920
FRAME_OVERHEAD = 11
DATA_HDR = 5
OFFER_LEN = 12
DEFAULT_VIRT_S = 50

GW_TX_RE = re.compile(r"^GW t=(\d+) tx (\S+) st=(\d+)(.*)$")
GW_RX_RE = re.compile(r"^GW t=(\d+) rx (\S+) st=(\d+)(.*)$")
TS_DONE_RE = re.compile(r"^TS t=(\d+) st=(\d+) done bytes=(\d+) sha=(ok|bad)")
TS_ABORT_RE = re.compile(r"^TS t=(\d+) ABORT st=(\d+) bytes=(\d+)")
TS_SEEN_RE = re.compile(r"^TS t=(\d+) (?:BOOT|HELLO|OFFER_RX) .*\bst=(\d+)\b")
KV_RE = re.compile(r"(\w+)=(\d+)")


def kv(rest: str) -> dict[str, int]:
    return {k: int(v) for k, v in KV_RE.findall(rest)}


def parse_gateway(lines: list[str], virt_s: int = DEFAULT_VIRT_S) -> tuple[
        list[tuple[int, int]], list[dict[str, int]],
        dict[int, dict[int, dict[str, int]]], dict[int, int]]:
    """Return (gateway tx air events, DATA frames, GETs by station, image sizes by image id).

    Frames stamped at or after virt_s are outside the run and are dropped.
    """
    air: list[tuple[int, int]] = []
    data: list[dict[str, int]] = []
    gets: dict[int, dict[int, dict[str, int]]] = {}
    sizes: dict[int, int] = {}
    limit_us = virt_s * 1_000_000
    for line in lines:
        m = GW_TX_RE.match(line)
        if m:
            t, ftype, st, rest = int(m.group(1)), m.group(2), int(m.group(3)), kv(m.group(4))
            if t >= limit_us:
                continue
            if ftype == "STATUS?":
                n = FRAME_OVERHEAD
            elif ftype == "OFFER":
                n = FRAME_OVERHEAD + OFFER_LEN
                if "id" in rest and "size" in rest:
                    sizes[rest["id"]] = rest["size"]
            elif ftype == "DATA":
                n = FRAME_OVERHEAD + DATA_HDR + rest.get("len", 0)
                rec = {"t": t, "st": st, **rest}
                data.append(rec)
            else:
                continue
            air.append((t, n))
            continue
        m = GW_RX_RE.match(line)
        if m:
            t, ftype, st, rest = int(m.group(1)), m.group(2), int(m.group(3)), kv(m.group(4))
            if t >= limit_us:
                continue
            if ftype == "GET":
                gets.setdefault(st, {})[rest.get("off", -1)] = rest
    return air, data, gets, sizes


def parse_station(lines: list[str], virt_s: int = DEFAULT_VIRT_S) -> tuple[
        dict[int, dict[str, object]], list[int], set[int]]:
    """Return (done by station, aborting stations, stations that logged anything) before virt_s."""
    done: dict[int, dict[str, object]] = {}
    abort_sts: list[int] = []
    seen: set[int] = set()
    limit_us = virt_s * 1_000_000
    for line in lines:
        m = TS_DONE_RE.match(line)
        if m:
            t, st = int(m.group(1)), int(m.group(2))
            if t < limit_us:
                done[st] = {"t": t, "bytes": int(m.group(3)), "sha": m.group(4)}
                seen.add(st)
            continue
        m = TS_ABORT_RE.match(line)
        if m:
            t, st = int(m.group(1)), int(m.group(2))
            if t < limit_us:
                abort_sts.append(st)
                seen.add(st)
            continue
        m = TS_SEEN_RE.match(line)
        if m and int(m.group(1)) < limit_us:
            seen.add(int(m.group(2)))
    return done, abort_sts, seen


def max_window(air: list[tuple[int, int]], virt_s: int = DEFAULT_VIRT_S) -> int:
    """Largest byte count in any 1 s window of (t_us, bytes) events that ends before virt_s."""
    limit_us = virt_s * 1_000_000
    events = sorted((t, n) for t, n in air if t < limit_us)
    best = 0
    total = 0
    start = 0
    for end, (t, n) in enumerate(events):
        total += n
        while events[start][0] <= t - 1_000_000:
            total -= events[start][1]
            start += 1
        if total > best:
            best = total
    return best


def check(gw_lines: list[str], ts_lines: list[str | list[str]],
          virt_s: int = DEFAULT_VIRT_S) -> tuple[bool, list[str]]:
    """Pure check over log text within virt_s; returns (passed, output lines)."""

    def split(text: str | list[str]) -> list[str]:
        return text.splitlines() if isinstance(text, str) else text

    air, data, gets, sizes = parse_gateway(gw_lines, virt_s)
    done: dict[int, dict[str, object]] = {}
    abort_sts: list[int] = []
    seen_ts: set[int] = set()
    for text in ts_lines:
        d, ast, seen = parse_station(split(text), virt_s)
        done.update(d)
        abort_sts.extend(ast)
        seen_ts |= seen

    out: list[str] = []
    ok = True
    stations = sorted(set(done) | {r["st"] for r in data} | seen_ts | set(abort_sts))
    if not done:
        ok = False
        out.append("no station done in the test station logs")
    for st in stations:
        d = done.get(st)
        if d is None:
            out.append(f"st={st} bytes=0 done_s=- sha=bad")
            out.append(f"not-done st={st} transfer still running at VIRT_S={virt_s}s")
            ok = False
            continue
        out.append(f"st={st} bytes={d['bytes']} done_s={int(d['t']) / 1_000_000:.3f} "
                   f"sha={d['sha']}")
        if d["sha"] != "ok":
            ok = False
    for rec in data:
        st, off = rec["st"], rec["off"]
        g = gets.get(st, {}).get(off)
        if g is None:
            out.append(f"data-without-get st={st} off={off}")
            ok = False
            continue
        img = rec.get("id", -1)
        if img != g.get("id", -2):
            out.append(f"data-id-mismatch st={st} off={off} data={img} get={g.get('id')}")
            ok = False
        limit = g.get("max", 0)
        size = sizes.get(img)
        if size is not None:
            limit = min(limit, max(0, size - off))
        if rec.get("len", 0) > limit:
            out.append(f"data-too-long st={st} off={off} len={rec.get('len')} max={limit}")
            ok = False
    for st in done:
        if not any(r["st"] == st for r in data):
            out.append(f"no-data st={st}")
            ok = False
    for ab in abort_sts:
        out.append(f"abort st={ab}")
        ok = False
    win = max_window(air, virt_s)
    out.append(f"window_max={win} limit={AIR_BYTES_PER_S} virt_s={virt_s}")
    if win > AIR_BYTES_PER_S:
        ok = False
    out.append("transfer: PASS" if ok else "transfer: FAIL")
    return ok, out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--virt-s", type=int, default=DEFAULT_VIRT_S,
                    help=f"virtual seconds the run lasted (default {DEFAULT_VIRT_S})")
    ap.add_argument("gw_log", type=Path)
    ap.add_argument("ts_logs", type=Path, nargs="+")
    args = ap.parse_args()
    if args.virt_s <= 0:
        ap.error("--virt-s must be a positive integer")
    gw_lines = args.gw_log.read_text(errors="replace").splitlines()
    ts_lines = [p.read_text(errors="replace") for p in args.ts_logs]
    ok, out = check(gw_lines, ts_lines, args.virt_s)
    print("\n".join(out))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())