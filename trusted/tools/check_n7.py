#!/usr/bin/env python3
"""Check n7's evidence log against the truth of the run (task qn-02, section 7).

    python3 tools/check_n7.py N7_LOG TRUTH_JSON    # prints one line per check, exit 1 on FAIL
    python3 tools/check_n7.py N7_LOG --origin-ms 20000 --f5 --f4 --seconds 40

The four checks (one line each, ``<name>: PASS|FAIL <detail>``):
  beacons  every BEACON the log shows (except the F5 skips) is a tx frame at the start of
           slot 0 of its superframe (t = 200 ms * sf, 0 modulo 200 ms within 1 ms) and its
           ACK bitmap matches the previous superframe's intact frames; no superframe lacks
           a beacon outside the F5 window (when the truth says the run ran to the end);
  f4       with F4 on: S4's first PICK is logged not intact, the next beacon carries the
           right ACK bit (bit 4 = 0), and a retransmission (same seq) arrives intact in the
           next superframe with bit 4 = 0 cleared in the beacon after it; with F4 off: no F4
           line and the first PICK is intact;
  f5       with F5 on: exactly 5 beacons are missing, the first at the superframe boundary
           at or after origin + 3.0 s, matched by one ``fault F5 skip`` line each; with F5
           off: no skip lines;
  sniffer  every station frame (HEARTBEAT/PICK/AMP, src 1..6) is a rx frame with a slot,
           off_us and air_us = 1042 * len, in the slot of its station; S2's HEARTBEAT time
           field (station clock) is within 2 ms of n7's true first-byte time after its
           sync (2 s after its first beacon).

TRUTH_JSON is quake_gen.py's truth.json (its event origin_s sets the F5 window) or a JSON
object with ``origin_ms``, ``f5`` (bool), ``f4`` (bool), ``seconds`` (run length). The exit
status is 0 only if all four pass.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SUPERFRAME_US = 200_000
SLOT_US = 20_000
GUARD_US = 20_000
GUARD_SLOT = 8
AIR_US_PER_BYTE = 1042
F5_DELAY_US = 3_000_000
F5_SKIPS = 5
BEACON_TOL_US = 1_000
HEARTBEAT_TOL_US = 2_000
SYNC_DELAY_US = 2_000_000
STATION_TYPES = {"HEARTBEAT", "PICK", "AMP"}
BEACON_TYPES = {"BEACON"}
F4_STATION = 4
F4_STATION_BIT = 1 << F4_STATION

LINE_RE = re.compile(
    r"^N7 t=(\d+) (tx|rx) type=(\w+) src=(\d+) seq=(\d+) len=(\d+) crc=(ok|bad) "
    r"slot=(guard|\d+) off_us=(\d+) air_us=(\d+)"
    r"(?: ack=0x([0-9a-fA-F]+) sf=(\d+))?"
    r"(?: hb_t=(\d+) status=0x([0-9a-fA-F]+)(?: rms_ug=\d+)?)?"
    r"(?: pick_t_us=(\d+) peak_ug10=(\d+))?"
    r"(?: amp_t_us=(\d+) pd_um=(\d+))?$")
JUNK_RE = re.compile(r"^N7 t=(\d+) rx junk n=(\d+) slot=(guard|\d+)$")
GW_RE = re.compile(r"^N7 t=(\d+) gateway\b")
F4_RE = re.compile(r"^N7 t=(\d+) fault F4\b")
F5_RE = re.compile(r"^N7 t=(\d+) fault F5 skip sf=(\d+)$")


@dataclass
class Frame:
    t_us: int
    tx: bool
    type: str
    src: int
    seq: int
    length: int
    crc_ok: bool
    slot: int
    off_us: int
    air_us: int
    ack: int | None = None
    sf: int | None = None
    hb_t: int | None = None


@dataclass
class Truth:
    origin_ms: int = 20_000
    f4: bool = True
    f5: bool = True
    seconds: float | None = None


@dataclass
class Log:
    frames: list[Frame] = field(default_factory=list)
    junk: list[tuple[int, int, str]] = field(default_factory=list)
    f4: list[int] = field(default_factory=list)
    f5: list[tuple[int, int]] = field(default_factory=list)
    gateway: list[int] = field(default_factory=list)


def load_truth(path: Path | None) -> Truth:
    if path is None:
        return Truth()
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if "event" in data:
        return Truth(origin_ms=round(float(data["event"]["origin_s"]) * 1000.0), f4=True, f5=True,
                     seconds=data.get("seconds"))
    return Truth(origin_ms=int(data.get("origin_ms", 20_000)), f4=bool(data.get("f4", True)),
                 f5=bool(data.get("f5", True)), seconds=data.get("seconds"))


def parse_log(path: Path) -> Log:
    log = Log()
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = LINE_RE.match(line)
        if m:
            log.frames.append(Frame(
                t_us=int(m.group(1)), tx=m.group(2) == "tx", type=m.group(3),
                src=int(m.group(4)), seq=int(m.group(5)), length=int(m.group(6)),
                crc_ok=m.group(7) == "ok",
                slot=GUARD_SLOT if m.group(8) == "guard" else int(m.group(8)),
                off_us=int(m.group(9)), air_us=int(m.group(10)),
                ack=int(m.group(11), 16) if m.group(11) is not None else None,
                sf=int(m.group(12)) if m.group(12) is not None else None,
                hb_t=int(m.group(13)) if m.group(13) is not None else None))
            continue
        m = JUNK_RE.match(line)
        if m:
            log.junk.append((int(m.group(1)), int(m.group(2)), m.group(3)))
            continue
        if F4_RE.match(line):
            log.f4.append(int(F4_RE.match(line).group(1)))  # type: ignore[union-attr]
            continue
        m = F5_RE.match(line)
        if m:
            log.f5.append((int(m.group(1)), int(m.group(2))))
            continue
        if GW_RE.match(line):
            log.gateway.append(int(GW_RE.match(line).group(1)))  # type: ignore[union-attr]
    return log


def f5_first_sf(truth: Truth) -> int:
    """Superframe number of the first skipped beacon: at or after origin + 3.0 s."""
    start = truth.origin_ms * 1000 + F5_DELAY_US
    return -(-start // SUPERFRAME_US)


def beacons(log: Log) -> list[Frame]:
    return [f for f in log.frames if f.tx and f.type in BEACON_TYPES]


def expected_ack(log: Log, sf: int) -> int:
    """ACK bitmap the beacon of superframe ``sf`` must carry: bit k set when an intact frame
    from station k arrived in slot k of the previous superframe (``sf - 1``)."""
    prev = sf - 1
    ack = 0
    for f in log.frames:
        if (not f.tx and f.type in STATION_TYPES and 1 <= f.src <= 6 and f.crc_ok
                and f.slot == f.src and f.t_us // SUPERFRAME_US == prev):
            ack |= 1 << f.src
    return ack


def check_beacons(log: Log, truth: Truth) -> tuple[bool, str]:
    bcn = beacons(log)
    if not bcn:
        return False, "no beacons"
    for f in bcn:
        if f.t_us % SUPERFRAME_US != 0:
            return False, f"beacon t={f.t_us} not at the start of slot 0 (200 ms grid)"
        if f.slot != 0:
            return False, f"beacon t={f.t_us} slot={f.slot} (want 0)"
        if f.sf is not None and f.sf != f.t_us // SUPERFRAME_US:
            return False, f"beacon t={f.t_us} sf={f.sf} (want {f.t_us // SUPERFRAME_US})"
        if f.ack is not None and f.ack != expected_ack(log, f.t_us // SUPERFRAME_US):
            return False, (f"beacon sf={f.t_us // SUPERFRAME_US} ack=0x{f.ack:02x} "
                           f"(want 0x{expected_ack(log, f.t_us // SUPERFRAME_US):02x})")
    # Period: consecutive beacons are 200 ms apart (t exactly 200 ms * sf); with F5 off
    # every superframe in the run has a beacon.
    skips = {sf for _, sf in log.f5} if truth.f5 else set()
    have = {f.t_us // SUPERFRAME_US for f in bcn}
    for a, b in zip(bcn, bcn[1:]):
        sa, sb = a.t_us // SUPERFRAME_US, b.t_us // SUPERFRAME_US
        if sb == sa + 1:
            if b.t_us - a.t_us != SUPERFRAME_US:
                return False, f"beacon period {b.t_us - a.t_us} us (want 200000)"
            continue
        if truth.f5 and all(sf in skips for sf in range(sa + 1, sb)):
            continue
        return False, f"beacon gap t={a.t_us} -> {b.t_us} ({sb - sa} superframes)"
    if truth.seconds is not None and not truth.f5:
        last_sf = int(truth.seconds * 1_000_000) // SUPERFRAME_US - 1
        missing = [sf for sf in range(last_sf + 1) if sf not in have]
        if missing:
            return False, f"superframe(s) {missing[:5]} without a beacon"
    if bcn[0].t_us != 0:
        return False, f"first beacon t={bcn[0].t_us} (want 0)"
    return True, f"n={len(bcn)} every 200 ms"


def check_f4(log: Log, truth: Truth) -> tuple[bool, str]:
    picks = [f for f in log.frames if not f.tx and f.type == "PICK" and f.src == F4_STATION]
    if not truth.f4:
        if log.f4:
            return False, f"fault F4 logged at t={log.f4[0]} with F4 off"
        if picks and not picks[0].crc_ok:
            return False, f"S4 first PICK t={picks[0].t_us} not intact with F4 off"
        return True, "F4 off"
    if not picks:
        return False, "S4 sent no PICK"
    first = picks[0]
    if first.crc_ok:
        return False, f"S4 first PICK t={first.t_us} is intact (want not intact)"
    if not log.f4:
        return False, "no fault F4 line"
    nxt = [f for f in beacons(log) if f.t_us > first.t_us]
    if not nxt:
        return False, "no beacon after S4's first PICK"
    if nxt[0].ack is None:
        return False, "next beacon has no ACK bitmap in the log"
    if nxt[0].ack & F4_STATION_BIT:
        return False, (f"ACK bit 4 = 1 in beacon t={nxt[0].t_us} after S4's first PICK "
                       f"(want 0)")
    when = first.t_us // SUPERFRAME_US + 1
    retx = [f for f in picks[1:] if f.seq == first.seq and f.crc_ok]
    if not retx:
        return False, f"no intact retransmission of S4's PICK seq={first.seq}"
    r = retx[0]
    if r.t_us // SUPERFRAME_US != when:
        return False, f"retransmission t={r.t_us} not in the next superframe (want sf {when})"
    if r.slot != F4_STATION:
        return False, f"retransmission slot={r.slot} (want {F4_STATION})"
    # the beacon after the retransmission may be an F5 skip; when one is logged with an ACK
    # bitmap and it is not the first beacon after the F5 window, bit 4 must be set
    after = [f for f in beacons(log) if f.t_us > r.t_us]
    if after and after[0].ack is not None and after[0].t_us - r.t_us <= SUPERFRAME_US:
        if not (after[0].ack & F4_STATION_BIT):
            return False, (f"ACK bit 4 still 0 in beacon t={after[0].t_us} after the "
                           f"retransmission")
    return True, f"first PICK t={first.t_us} not intact, retx t={r.t_us} intact"


def check_f5(log: Log, truth: Truth) -> tuple[bool, str]:
    if not truth.f5:
        if log.f5:
            return False, f"fault F5 logged at t={log.f5[0][0]} with F5 off"
        return True, "F5 off"
    first = f5_first_sf(truth)
    want = list(range(first, first + F5_SKIPS))
    logged = [sf for _, sf in log.f5]
    if logged != want:
        return False, f"skip lines for sf {logged} (want {want})"
    line_t = [t for t, _ in log.f5]
    want_t = [sf * SUPERFRAME_US for sf in want]
    if line_t != want_t:
        return False, f"F5 line times {line_t[:2]}... (want {want_t[:2]}...)"
    have = {f.t_us // SUPERFRAME_US for f in beacons(log)}
    present = [sf for sf in want if sf in have]
    if present:
        return False, f"beacon sent in skipped superframe(s) {present}"
    neighbours = [sf for sf in (want[0] - 1, want[-1] + 1) if sf >= 0 and sf not in have]
    if neighbours:
        return False, f"no beacon in superframe(s) {neighbours} next to the F5 window"
    return True, f"5 beacons missing from sf {first} ({want_t[0]} us)"


def check_sniffer(log: Log, truth: Truth) -> tuple[bool, str]:
    fails: list[str] = []
    st = [f for f in log.frames if not f.tx and f.type in STATION_TYPES and 1 <= f.src <= 6]
    if not st:
        return False, "no station frames in the log"
    for f in st:
        if f.air_us != AIR_US_PER_BYTE * f.length:
            fails.append(f"{f.type} t={f.t_us} air_us={f.air_us} len={f.length}")
        if f.slot != f.src:
            fails.append(f"{f.type} src={f.src} t={f.t_us} slot={f.slot} (want {f.src})")
        if f.slot != GUARD_SLOT and f.off_us != f.t_us % SLOT_US:
            fails.append(f"{f.type} t={f.t_us} off_us={f.off_us} (want {f.t_us % SLOT_US})")
    for src in (2, 4):
        if not any(f.src == src for f in st):
            fails.append(f"no frames from S{src}")
    first_bcn = beacons(log)[0].t_us if beacons(log) else 0
    sync_at = first_bcn + SYNC_DELAY_US
    hbs = [f for f in log.frames if not f.tx and f.type == "HEARTBEAT" and f.src == 2
           and f.crc_ok]
    checked = 0
    for f in hbs:
        if f.t_us < sync_at or f.hb_t is None:
            continue
        checked += 1
        err = abs(f.hb_t - f.t_us)
        if err > HEARTBEAT_TOL_US:
            fails.append(f"S2 HEARTBEAT t={f.t_us} hb_t={f.hb_t} error {err} us (> 2 ms)")
    if not hbs:
        fails.append("no S2 HEARTBEAT")
    elif checked == 0 and truth.seconds is None:
        fails.append("no S2 HEARTBEAT after its sync")
    if fails:
        return False, "; ".join(fails[:3])
    return True, f"frames={len(st)} S2 hb checked={checked}"


CHECKS = (("beacons", check_beacons), ("f4", check_f4), ("f5", check_f5),
          ("sniffer", check_sniffer))


def run(log: Log, truth: Truth) -> list[tuple[str, bool, str]]:
    return [(name, *fn(log, truth)) for name, fn in CHECKS]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    parser.add_argument("truth", type=Path, nargs="?")
    parser.add_argument("--origin-ms", type=int)
    parser.add_argument("--f5", action="store_true")
    parser.add_argument("--f4", action="store_true")
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    truth = load_truth(args.truth)
    if args.origin_ms is not None:
        truth.origin_ms = args.origin_ms
    if args.f5:
        truth.f5 = True
    if args.f4:
        truth.f4 = True
    if args.seconds is not None:
        truth.seconds = args.seconds
    if not args.log.is_file():
        print(f"check_n7: no log at {args.log}", file=sys.stderr)
        return 1
    ok = True
    for name, passed, detail in run(parse_log(args.log), truth):
        print(f"{name}: {'PASS' if passed else 'FAIL'} {detail}")
        ok = ok and passed
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())