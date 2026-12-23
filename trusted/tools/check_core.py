#!/usr/bin/env python3
"""Check n7's evidence log of a core-level QuakeNet run against the truth (task qn-03a).

    python3 tools/check_core.py N7_LOG TRUTH_JSON    # one line per check, exit 1 on FAIL

The six checks (section 7; one line each, ``<id>: PASS|FAIL <detail>``):
  heartbeat-rate  every station sends one HEARTBEAT per 2 s +- 1 superframe;
  sync-accuracy   HEARTBEAT time vs n7's true first-byte time: within 2 ms for >= 95% of
                  heartbeats from 2 s after a station's first beacon; within 3 ms during F5;
  pick-accuracy   every working station picks the P arrival within 100 ms (core level);
  no-false-pick   no PICK before the first true P arrival (F1) and none from S5;
  sensor-health   S5 reports bit0 = 0 within 10 s and every other station reports 1;
  retransmit      F4: S4's PICK arrives intact in the next superframe.

The log is n7's (``N7 t=... rx type=... src=...``); TRUTH_JSON is quake_gen.py's truth.json.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay  # noqa: E402

SUPERFRAME_US = 200_000
SLOT_US = 20_000
HEARTBEAT_PERIOD_US = 2_000_000
HEARTBEAT_TOL_US = 2_000
HEARTBEAT_TOL_F5_US = 3_000
SYNC_DELAY_US = 2_000_000
F5_DELAY_US = 3_000_000
F5_SKIPS = 5
PICK_TOL_US = 100_000
HEALTH_DEADLINE_US = 10_000_000
S5 = 5
F4_STATION = 4
F4_STATION_BIT = 1 << F4_STATION
STATIONS = (1, 2, 3, 4, 5, 6)
WORKING = (1, 2, 3, 4, 6)

LINE_RE = re.compile(
    r"^N7 t=(\d+) (tx|rx) type=(\w+) src=(\d+) seq=(\d+) len=(\d+) crc=(ok|bad) "
    r"slot=(guard|\d+) off_us=(\d+) air_us=(\d+)"
    r"(?: ack=0x([0-9a-fA-F]+) sf=(\d+))?"
    r"(?: hb_t=(\d+) status=0x([0-9a-fA-F]+)(?: rms_ug=\d+)?)?"
    r"(?: pick_t_us=(\d+) peak_ug10=(\d+))?$")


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
    ack: int | None = None
    hb_t: int | None = None
    status: int | None = None
    pick_t_us: int | None = None


@dataclass
class Truth:
    origin_ms: int = 20_000
    p_s: dict[int, float] = field(default_factory=dict)
    f4: bool = True
    f5: bool = True


def load_truth(path: Path) -> Truth:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    ev = data.get("event", {})
    truth = Truth(origin_ms=round(float(ev.get("origin_s", 20.0)) * 1000.0),
                  f4=bool(data.get("f4", True)), f5=bool(data.get("f5", True)))
    for k in STATIONS:
        st = data.get("stations", {}).get(f"S{k}")
        if st is not None:
            truth.p_s[k] = float(st["p_s"])
    return truth


def parse_log_lines(lines: list[str]) -> list[Frame]:
    frames: list[Frame] = []
    for raw in lines:
        m = LINE_RE.match(raw.strip())
        if not m:
            continue
        frames.append(Frame(
            t_us=int(m.group(1)), tx=m.group(2) == "tx", type=m.group(3), src=int(m.group(4)),
            seq=int(m.group(5)), length=int(m.group(6)), crc_ok=m.group(7) == "ok",
            slot=int(m.group(8)) if m.group(8) != "guard" else 8, off_us=int(m.group(9)),
            ack=int(m.group(11), 16) if m.group(11) is not None else None,
            hb_t=int(m.group(13)) if m.group(13) is not None else None,
            status=int(m.group(14), 16) if m.group(14) is not None else None,
            pick_t_us=int(m.group(15)) if m.group(15) is not None else None))
    return frames


def parse_log(path: Path) -> list[Frame]:
    return parse_log_lines(path.read_text(errors="replace").splitlines())


def f5_window(truth: Truth) -> tuple[int, int]:
    """The F5 window: the 5 skipped beacons plus the first superframe whose station
    heartbeats ride on the holdover before the recovery beacon is applied."""
    start = truth.origin_ms * 1000 + F5_DELAY_US
    first = -(-start // SUPERFRAME_US)
    return first * SUPERFRAME_US, (first + F5_SKIPS + 1) * SUPERFRAME_US


def check_heartbeat_rate(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    fails: list[str] = []
    counts: dict[int, int] = {}
    for k in STATIONS:
        hbs = sorted(f.t_us for f in frames
                     if not f.tx and f.type == "HEARTBEAT" and f.src == k and f.crc_ok)
        counts[k] = len(hbs)
        if not hbs:
            fails.append(f"S{k} no HEARTBEAT")
            continue
        for a, b in zip(hbs, hbs[1:]):
            if abs((b - a) - HEARTBEAT_PERIOD_US) > SUPERFRAME_US:
                fails.append(f"S{k} gap {b - a} us at t={a}")
                break
        if len(hbs) == 1:
            fails.append(f"S{k} single HEARTBEAT t={hbs[0]}")
    if fails:
        return False, "; ".join(fails[:3])
    return True, " ".join(f"S{k}={counts[k]}" for k in STATIONS)


def check_sync_accuracy(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    beacons = [f for f in frames if f.tx and f.type == "BEACON"]
    first_bcn = min((f.t_us for f in beacons), default=0)
    f5a, f5b = f5_window(truth) if truth.f5 else (-1, -1)
    fails: list[str] = []
    errors: list[int] = []
    for k in STATIONS:
        hbs = [f for f in frames if not f.tx and f.type == "HEARTBEAT" and f.src == k
               and f.crc_ok and f.hb_t is not None]
        for f in hbs:
            if f.t_us < first_bcn + SYNC_DELAY_US:
                continue
            err = abs(f.hb_t - f.t_us)
            errors.append(err)
            tol = HEARTBEAT_TOL_F5_US if f5a <= f.t_us < f5b else HEARTBEAT_TOL_US
            if err > tol:
                fails.append(f"S{k} t={f.t_us} error {err} us (> {tol})")
                break
    if not errors:
        return False, "no HEARTBEAT after sync"
    errors.sort()
    p95 = errors[int(0.95 * (len(errors) - 1))]
    if fails:
        return False, "; ".join(fails[:3])
    return True, f"n={len(errors)} p95={p95} us max={errors[-1]} us"


def _pick_evidence(frames: list[Frame], truth: Truth, samples_dir: Path | None) -> list[str]:
    if samples_dir is None:
        return []
    lines: list[str] = []
    for f in frames:
        pick_us = f.pick_t_us if f.pick_t_us is not None else f.t_us + f.off_us - 2000
        ev = replay.replay_pick(samples_dir, f.src, pick_us, truth.p_s.get(f.src))
        if ev is not None:
            lines.append(ev.line())
    return lines


def check_pick_accuracy(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    picks: dict[int, list[Frame]] = {k: [] for k in WORKING}
    for f in frames:
        if not f.tx and f.type == "PICK" and f.crc_ok and f.src in picks:
            picks[f.src].append(f)
    fails: list[str] = []
    details: list[str] = []
    bad: list[Frame] = []
    for k in WORKING:
        if not picks[k]:
            fails.append(f"S{k} no PICK")
            continue
        f = picks[k][0]  # the first intact PICK (a retransmission repeats the pick time)
        true_us = round(truth.p_s.get(k, 0.0) * 1_000_000)
        if f.pick_t_us is not None:
            pick_us = f.pick_t_us  # n7's log already scales the 100 us payload to us
        else:
            pick_us = f.t_us + f.off_us - 2000
        err = pick_us - true_us
        details.append(f"S{k}={err / 1000.0:+.1f}ms")
        if abs(err) > PICK_TOL_US:
            fails.append(f"S{k} PICK error {err / 1000.0:+.1f} ms (> 100 ms) "
                         f"(pick_t_us={f.pick_t_us} t={f.t_us} true={true_us})")
            bad.append(f)
    if fails:
        evidence = _pick_evidence(bad[:3], truth, samples_dir)
        return False, "; ".join(fails[:3] + evidence)
    return True, " ".join(details)


def check_no_false_pick(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    first_p = min(truth.p_s.values()) if truth.p_s else None
    picks = [f for f in frames if not f.tx and f.type == "PICK" and 1 <= f.src <= 6]
    fails: list[str] = []
    bad: list[Frame] = []
    for f in picks:
        if f.src == S5:
            fails.append(f"S5 PICK t={f.t_us}")
            bad.append(f)
        if first_p is not None and f.pick_t_us is not None and \
                f.pick_t_us < first_p * 1_000_000:
            fails.append(f"S{f.src} PICK before P arrival t={f.pick_t_us} us")
            bad.append(f)
    if fails:
        evidence = _pick_evidence(bad[:3], truth, samples_dir)
        return False, "; ".join(fails[:3] + evidence)
    return True, f"picks={len(picks)}"


def check_sensor_health(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    fails: list[str] = []
    s5 = [f for f in frames if not f.tx and f.type == "HEARTBEAT" and f.src == S5
          and f.crc_ok and f.t_us <= HEALTH_DEADLINE_US]
    if not s5:
        fails.append("S5 no HEARTBEAT within 10 s")
    else:
        bad = [f for f in s5 if f.status is None or (f.status & 0x01)]
        if bad:
            fails.append(f"S5 bit0=1 at t={bad[0].t_us}")
    for k in WORKING:
        hbs = [f for f in frames if not f.tx and f.type == "HEARTBEAT" and f.src == k
               and f.crc_ok]
        if not hbs:
            fails.append(f"S{k} no HEARTBEAT")
            continue
        bad = [f for f in hbs if f.status is None or not (f.status & 0x01)]
        if bad:
            fails.append(f"S{k} bit0=0 at t={bad[0].t_us}")
    if fails:
        return False, "; ".join(fails[:3])
    return True, "S5 flat, others ok"


def check_retransmit(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    picks = [f for f in frames if not f.tx and f.type == "PICK" and f.src == F4_STATION]
    if not picks:
        return False, "S4 sent no PICK"
    first = picks[0]
    if first.crc_ok:
        return False, f"S4 first PICK t={first.t_us} is intact (want not intact under F4)"
    nxt = [f for f in frames if f.tx and f.type == "BEACON" and f.t_us > first.t_us
           and f.ack is not None]
    if not nxt:
        return False, "no beacon after S4's first PICK"
    if nxt[0].ack & F4_STATION_BIT:
        return False, f"ACK bit 4 set in beacon t={nxt[0].t_us} after the failed PICK"
    when = first.t_us // SUPERFRAME_US + 1
    retx = [f for f in picks[1:] if f.seq == first.seq and f.crc_ok]
    if not retx:
        return False, f"no intact retransmission of S4 PICK seq={first.seq}"
    r = retx[0]
    if r.t_us // SUPERFRAME_US != when or r.slot != F4_STATION:
        return False, f"retransmission t={r.t_us} slot={r.slot} (want sf {when} slot 4)"
    return True, f"first PICK t={first.t_us} not intact, retx t={r.t_us} intact"


CHECKS = (("heartbeat-rate", check_heartbeat_rate), ("sync-accuracy", check_sync_accuracy),
          ("pick-accuracy", check_pick_accuracy), ("no-false-pick", check_no_false_pick),
          ("sensor-health", check_sensor_health), ("retransmit", check_retransmit))


def run(frames: list[Frame], truth: Truth,
        samples_dir: Path | None = None) -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    for name, fn in CHECKS:
        if fn in (check_pick_accuracy, check_no_false_pick):
            result = fn(frames, truth, samples_dir)
        else:
            result = fn(frames, truth)
        out.append((name, *result))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    parser.add_argument("truth", type=Path)
    parser.add_argument("--samples-dir", type=Path, default=None,
                        help="directory of the generator's S1..S6.resd files for replay evidence")
    args = parser.parse_args()
    if not args.log.is_file():
        print(f"check_core: no log at {args.log}", file=sys.stderr)
        return 1
    truth = load_truth(args.truth)
    ok = True
    for name, passed, detail in run(parse_log(args.log), truth, args.samples_dir):
        print(f"{name}: {'PASS' if passed else 'FAIL'} {detail}")
        if not passed:
            for part in detail.split("; "):
                if part.startswith("evidence: "):
                    print(part)
        ok = ok and passed
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())