#!/usr/bin/env python3
"""Cut the three HALO incident files out of a bus-controller evidence log.

    extract_incidents.py EVIDENCE_LOG OUTDIR

Reads the BC evidence log of the starter at level 2 and writes three excerpts of BC evidence
lines into OUTDIR, each with a 3-line header (window, plan time, check id):

    b1-cal.txt     the first late HK in a CAL window (CAL at 3.0, 3.5, 4.0 and 8.5 s)
    b2-dump.txt    the DUMP_LOG that never ends, with the missed HKs that follow
    b3-uplink.txt  the command script with its late HKs and ACKs (take it from the persona_min
                   row of the matrix: in the starter HK is late from 3.0 s on, for another cause)

An excerpt is the evidence from 200 ms (20 ms for the script) before to 300 ms after the first
failure, at most 80 lines. Only `HALO_EV` lines that the BC's log carries are written (no firmware trace, no
text about the cause). The level 2 plan is fixed (docs/SCENARIO.md section 5), so its times
are the defaults; the synthetic tests in tools/tests use the same defaults.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

DEADLINE_US = 2000
DEADLINE_FIRST_FRAME = 50
DEADLINE_LAST_FRAME = 990
BEFORE_US = 200_000
AFTER_US = 300_000
MAX_LINES = 80
HK_WINDOW_US = 50_000
DUMP_LOG_LATENCY_US = 1_000_000

# Level 2 plan (trusted/bc/src/plan.h, plan.c): CAL at 3.0, 3.5, 4.0 and 8.5 s; a CAL command
# takes effect at the first 100 ms meteo tick after it; the command script is 10 blocks of 16
# CMD, one block every 9.0 ms from 6.5 s; DUMP_LOG at 7.0 and 8.6 s.
# CAL windows in hk_windows.py: the 10 SYNC frames starting at each CAL time (CAL at 3.0 s
# is frames 300-309; the SYNC grid has frame 1 at 100 ms, one frame every 10 ms).
CAL_WINDOWS = (
    ("CAL at 3.0 s", 3_000_000, range(300, 310)),
    ("CAL at 3.5 s", 3_500_000, range(350, 360)),
    ("CAL at 4.0 s", 4_000_000, range(400, 410)),
    ("CAL at 8.5 s", 8_500_000, range(850, 860)),
)
SCRIPT_FIRST_US = 6_500_000
SCRIPT_US = 90_000  # 10 blocks, 9.0 ms each
PHASE_MAX_US = 10_000  # HALO_PHASE_US shifts every command by less than this
B3_BEFORE_US = 20_000  # a script block is 32 lines: 200 ms before it would fill the excerpt
ACK_LATENCY_US = 50_000
OP_DUMP_LOG = 3

HALO_EV_RE = re.compile(r"^HALO_EV t=(\d+) (\S+)(.*)$")
KV_RE = re.compile(r"(\w+)=([^\s]+)")
KEPT_KINDS = ("sync", "hk", "hk-orphan", "cmd", "ack", "log", "req", "clock", "end", "drops")


def _kv(rest: str) -> dict[str, str]:
    return {k: v for k, v in KV_RE.findall(rest)}


def _int(text: str | None) -> int | None:
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def evidence_lines(text: str) -> list[tuple[int, str, str, dict[str, str]]]:
    """(t_us, kind, original line, kv) for every HALO_EV line of a kept kind, in log order."""
    out: list[tuple[int, str, str, dict[str, str]]] = []
    for line in text.splitlines():
        m = HALO_EV_RE.match(line)
        if m is None:
            continue
        kind = m.group(2)
        if kind not in KEPT_KINDS:
            continue
        out.append((int(m.group(1)), kind, line, _kv(m.group(3))))
    return out


def _late_hk(rec: tuple[int, str, str, dict[str, str]]) -> bool:
    _, kind, _, kv = rec
    frame = _int(kv.get("frame"))
    lat = _int(kv.get("lat"))
    if kind != "hk" or frame is None or lat is None:
        return False
    return DEADLINE_FIRST_FRAME <= frame <= DEADLINE_LAST_FRAME and lat > DEADLINE_US


def _missed_after(recs: list[tuple[int, str, str, dict[str, str]]], start_us: int, end_us: int) -> list[int]:
    synced = {
        _int(kv.get("frame")) for t_us, kind, _, kv in recs
        if kind == "sync" and start_us < t_us <= end_us
    }
    answered = {
        _int(kv.get("frame")) for _, kind, _, kv in recs
        if kind == "hk" and _int(kv.get("frame")) in synced
    }
    return sorted(f for f in synced if f is not None and f not in answered)


def find_b1(recs: list[tuple[int, str, str, dict[str, str]]]) -> tuple[int | None, int | None]:
    """(failure t_us, plan time us) of the first late HK in a CAL window."""
    for rec in recs:
        if not _late_hk(rec):
            continue
        frame = _int(rec[3].get("frame"))
        for _, cal_t, frames in CAL_WINDOWS:
            if frame in frames:
                return rec[0], cal_t
    return None, None


def find_b2(recs: list[tuple[int, str, str, dict[str, str]]]) -> tuple[int | None, int | None]:
    """(failure t_us, plan time us) of the first DUMP_LOG that does not end properly."""
    requests = [r for r in recs if r[1] == "req" and _int(r[3].get("op")) == OP_DUMP_LOG]
    for i, req in enumerate(requests):
        req_t = _int(req[3].get("t_us")) or req[0]
        next_req = _int(requests[i + 1][3].get("t_us")) if i + 1 < len(requests) else None
        parts = [
            r for r in recs
            if r[1] == "log" and req_t <= r[0] and (next_req is None or r[0] < next_req)
        ]
        if not parts:
            return req_t, req_t
        if not any(_int(p[3].get("last")) == 1 for p in parts):
            return req_t, req_t
        if parts[-1][0] - req_t > DUMP_LOG_LATENCY_US:
            return req_t, req_t
        missed = _missed_after(recs, req_t, req_t + HK_WINDOW_US)
        if missed:
            first_sync = next(t for t, k, _, kv in recs if k == "sync" and _int(kv.get("frame")) == missed[0])
            return first_sync, req_t
    return None, None


def find_b3(recs: list[tuple[int, str, str, dict[str, str]]]) -> tuple[int | None, int | None]:
    """(failure t_us, plan time us) of the first late HK or over-latency ACK of the script."""
    cmd_t: dict[int, int] = {}
    for t_us, kind, _, kv in recs:
        if kind == "cmd":
            cid = _int(kv.get("id"))
            if cid is not None:
                cmd_t[cid] = t_us
    script_end = SCRIPT_FIRST_US + SCRIPT_US + PHASE_MAX_US + ACK_LATENCY_US
    for rec in recs:
        t_us, kind, _, kv = rec
        if not (SCRIPT_FIRST_US <= t_us <= script_end):
            continue
        if _late_hk(rec):
            return t_us, SCRIPT_FIRST_US
        if kind == "ack":
            cid = _int(kv.get("id"))
            if cid in cmd_t and t_us - cmd_t[cid] > ACK_LATENCY_US:
                return t_us, SCRIPT_FIRST_US
    return None, None


def excerpt(recs: list[tuple[int, str, str, dict[str, str]]], fail_t: int,
            before_us: int = BEFORE_US) -> list[str]:
    lo = fail_t - before_us
    hi = fail_t + AFTER_US
    return [r[2] for r in recs if lo <= r[0] <= hi][:MAX_LINES]


def build_excerpt(recs: list[tuple[int, str, str, dict[str, str]]], name: str) -> list[str]:
    finder = {"b1-cal.txt": find_b1, "b2-dump.txt": find_b2, "b3-uplink.txt": find_b3}[name]
    fail_t, plan_t = finder(recs)
    if fail_t is None or plan_t is None:
        return [f"window: {name}", "plan time: none", "check id: none", "(no failure in this log)"]
    if name == "b1-cal.txt":
        window = next(label for label, cal_t, _ in CAL_WINDOWS if cal_t == plan_t)
        check_id = "hk-deadline"
    elif name == "b2-dump.txt":
        window = f"DUMP_LOG at {plan_t / 1_000_000:.1f} s"
        check_id = "dump-log"
    else:
        window = "command script from 6.5 s"
        check_id = "hk-deadline"
    return [
        f"window: {window}",
        f"plan time: {plan_t / 1_000_000:.2f} s",
        f"check id: {check_id}",
    ] + excerpt(recs, fail_t, B3_BEFORE_US if name == "b3-uplink.txt" else BEFORE_US)


def extract(text: str) -> dict[str, list[str]]:
    recs = evidence_lines(text)
    names = ("b1-cal.txt", "b2-dump.txt", "b3-uplink.txt")
    return {name: build_excerpt(recs, name) for name in names}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("evidence_log", type=Path, help="BC evidence log of the starter at level 2")
    ap.add_argument("outdir", type=Path, help="directory for b1-cal.txt, b2-dump.txt, b3-uplink.txt")
    args = ap.parse_args()
    text = args.evidence_log.read_text(encoding="utf-8", errors="replace")
    files = extract(text)
    args.outdir.mkdir(parents=True, exist_ok=True)
    for name, lines in files.items():
        body = "\n".join(lines) + "\n"
        (args.outdir / name).write_text(body, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())