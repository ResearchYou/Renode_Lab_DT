#!/usr/bin/env python3
"""Check n7's evidence log of a core-level QuakeNet run against the truth.

    python3 tools/check_core.py N7_LOG TRUTH_JSON [--samples-dir DIR] [--json OUT]

One line per check, ``<id>: PASS|FAIL <detail>`` (docs/SCENARIO.md section 7):
  heartbeat-rate   one HEARTBEAT every 10th superframe, from the first beacons to the end, its seq
                   that superframe's number / 10;
  sync-accuracy    HEARTBEAT time within 2 ms of n7's true first-byte time, also after 8 s
                   without a beacon (F5), and status bit 1 set;
  tdma-discipline  every station frame intact, at most 15 bytes, its air time inside its slot, and
                   sent by the station whose number it carries (n<k>.radio, what station k's
                   transmitter gave out);
  pick-accuracy    every working station picks its P arrival within 100 ms and sends the PICK
                   within 2 s of it;
  no-false-pick    no PICK from the dead sensor, before the station's P, sent before the arrival
                   it reports, or a second one;
  sensor-health    the dead station reports bit 0 = 0 from 10 s after boot, every other station
                   1; the noise RMS in the HEARTBEAT is that of the station's samples;
  retransmit       F4: S4's collided PICK is repeated intact in the next superframe; F6: S1's
                   never acknowledged PICK is sent 1 + 3 times; nobody repeats an acknowledged one.

Everything judged is what n7 logged from the radio. What n7 itself must have logged (its boot
line, every beacon, every fault) is verified first: if it is missing or contradicts the truth
file, the run is void. Exit status: 0 all pass, 1 a check failed, 3 void.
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
import gen_resc  # noqa: E402
import replay  # noqa: E402

SUPERFRAME_US = 200_000
SLOT_US = 20_000
HEARTBEAT_EVERY_SF = 10
HEARTBEAT_PERIOD_US = HEARTBEAT_EVERY_SF * SUPERFRAME_US
# Halfway between "on time" and "one superframe late": the instants a heartbeat can go out are
# 200 ms apart, so no jitter of the radio or the scheduler decides the verdict.
HEARTBEAT_TOL_US = SUPERFRAME_US // 2
SYNC_TOL_US = 2_000
SYNC_DELAY_US = 2_000_000
F5_DELAY_US = 3_000_000
F5_SKIPS = 5
PICK_TOL_US = 100_000
PICK_LATENCY_US = 2_000_000
HEALTH_DELAY_US = 10_000_000
# The 5 s window is free of the truck (F1 ends at 19 s) from here on.
RMS_FROM_US = 25_000_000
RMS_WINDOW = 500
RMS_TOL = 0.20
RMS_FLAT_UG = 50
FIFO_US = 260_000  # samples reach the firmware in bursts of 25
STATION_FRAME_MAX = 15
MAX_RETRANSMITS = 3
F4_STATION = 4
F6_STATION = 1
STATUS_SENSOR_OK = 0x01
STATUS_SYNCED = 0x02
STATIONS = (1, 2, 3, 4, 5, 6)
STATION_TYPES = {"HEARTBEAT": 0x10, "PICK": 0x11}
FRAME_SYNC = 0x7E

LINE_RE = re.compile(
    r"^N7 t=(\d+) (tx|rx) type=(\w+) src=(\d+) seq=(\d+) len=(\d+) crc=(ok|bad) "
    r"slot=(guard|\d+) off_us=(\d+) air_us=(\d+)"
    r"(?: ack=0x([0-9a-fA-F]+) sf=(\d+))?"
    r"(?: hb_t=(\d+) status=0x([0-9a-fA-F]+)(?: rms_ug=(\d+))?)?"
    r"(?: pick_t_us=(\d+) peak_ug10=(\d+))?"
    r"(?: amp_t_us=\d+ pd_um=\d+)?$")
JUNK_RE = re.compile(r"^N7 t=(\d+) rx junk n=(\d+) slot=(guard|\d+)$")
FAULT_RE = re.compile(r"^N7 t=(\d+) fault (F\d)\b(?:.*\bsf=(\d+))?")
BOOT_RE = re.compile(r"^N7 boot role=0x[0-9a-f]+ origin_ms=(\d+) f5_origin_ms=(\d+) "
                     r"flags=0x([0-9a-f]+)$")


class InfrastructureError(Exception):
    """The trusted side did not deliver the evidence: the run is void, nobody passed or failed."""

    def __init__(self, text: str, t: float | None = None, events: list[str] | None = None) -> None:
        super().__init__(text)
        self.t = t
        self.events = events or []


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
    air_us: int = 0
    ack: int | None = None
    hb_t: int | None = None
    status: int | None = None
    rms_ug: int | None = None
    pick_t_us: int | None = None
    peak_ug10: int | None = None

    @property
    def sf(self) -> int:
        return self.t_us // SUPERFRAME_US


@dataclass
class Truth:
    origin_ms: int = 20_000
    p_s: dict[int, float] = field(default_factory=dict)
    f4: bool = True
    f5: bool = True
    f6: bool = False
    dead: int = 5
    f5_first_sf: int | None = None
    f5_skips: int = F5_SKIPS
    seconds: float = 45.0

    @property
    def working(self) -> tuple[int, ...]:
        return tuple(k for k in STATIONS if k != self.dead)

    @property
    def f5_sfs(self) -> range:
        """Superframes whose beacon n7 leaves out."""
        if not self.f5:
            return range(0)
        first = self.f5_first_sf
        if first is None:
            first = -(-(self.origin_ms * 1000 + F5_DELAY_US) // SUPERFRAME_US)
        return range(first, first + self.f5_skips)

    @property
    def last_sf(self) -> int:
        return round(self.seconds * 1e6) // SUPERFRAME_US - 1


def load_truth(path: Path) -> Truth:
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        first = data.get("f5_first_sf")
        return Truth(
            origin_ms=round(float(data["event"]["origin_s"]) * 1000.0),
            p_s={k: float(data["stations"][f"S{k}"]["p_s"]) for k in STATIONS},
            f4=bool(data.get("f4", True)), f5=bool(data.get("f5", True)),
            f6=bool(data.get("f6", False)), dead=int(str(data.get("dead_station", "S5"))[1:]),
            f5_first_sf=None if first is None else int(first),
            f5_skips=int(data.get("f5_skips", F5_SKIPS)), seconds=float(data["seconds"]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InfrastructureError(f"unusable truth file {path.name}: {exc!r}") from exc


def parse_log_lines(lines: list[str]) -> list[Frame]:
    frames: list[Frame] = []
    for raw in lines:
        m = LINE_RE.match(raw.strip())
        if not m:
            continue

        def num(group: int, base: int = 10) -> int | None:
            return None if m.group(group) is None else int(m.group(group), base)

        frames.append(Frame(
            t_us=int(m.group(1)), tx=m.group(2) == "tx", type=m.group(3), src=int(m.group(4)),
            seq=int(m.group(5)), length=int(m.group(6)), crc_ok=m.group(7) == "ok",
            slot=int(m.group(8)) if m.group(8) != "guard" else 8, off_us=int(m.group(9)),
            air_us=int(m.group(10)), ack=num(11, 16), hb_t=num(13), status=num(14, 16),
            rms_ug=num(15), pick_t_us=num(16), peak_ug10=num(17)))
    return frames


def read_lines(path: Path) -> list[str]:
    try:
        return path.read_text(errors="replace").splitlines()
    except OSError as exc:
        raise InfrastructureError(f"no evidence log: {exc}") from exc


def parse_log(path: Path) -> list[Frame]:
    return parse_log_lines(read_lines(path))


def last_beacon_s(lines: list[str]) -> float | None:
    """Virtual time (s) of the last beacon n7 logged."""
    return next((f.t_us / 1e6 for f in reversed(parse_log_lines(lines))
                 if f.tx and f.type == "BEACON"), None)


def verify_evidence(lines: list[str], frames: list[Frame], truth: Truth) -> None:
    """Raise unless n7 ran to the end, sent its beacons and played the faults of the truth file.

    None of this depends on what the stations do."""
    boot = next((m for m in map(BOOT_RE.match, map(str.strip, lines)) if m), None)
    if boot is None:
        raise InfrastructureError("n7 logged no boot line", events=lines[:5])
    flags = int(boot.group(3), 16)
    want = 0x80000000 | truth.f4 << 0 | truth.f5 << 1 | truth.f6 << 2
    if flags & 0x80000007 != want or int(boot.group(1)) != truth.origin_ms:
        raise InfrastructureError("n7's event table is not that of the truth file",
                                  events=[boot.group(0)])
    faults: dict[str, list[tuple[int, int | None]]] = {}
    for m in filter(None, map(FAULT_RE.match, map(str.strip, lines))):
        faults.setdefault(m.group(2), []).append(
            (int(m.group(1)), None if m.group(3) is None else int(m.group(3))))
    gap = list(truth.f5_sfs)
    skipped = [sf for _t, sf in faults.get("F5", [])]
    if skipped != gap:
        raise InfrastructureError(
            f"n7 skipped the beacons of superframes {skipped[:1]}..{skipped[-1:]}, the truth file "
            f"says {gap[:1]}..{gap[-1:]}")
    sent = [f.sf for f in frames if f.tx and f.type == "BEACON"]
    expected = [sf for sf in range(truth.last_sf + 1) if sf not in truth.f5_sfs]
    if sent != expected:
        missing = sorted(set(expected) - set(sent))
        first = missing[0] if missing else 0
        raise InfrastructureError(
            f"n7's log is incomplete: {len(missing)} of {len(expected)} beacons missing, the first "
            f"in superframe {first}", t=first * SUPERFRAME_US / 1e6, events=lines[-5:])
    for on, name, station in ((truth.f4, "F4", F4_STATION), (truth.f6, "F6", F6_STATION)):
        hit = [f for f in station_frames(frames, station, "PICK") if f.slot == station]
        if on and hit and name not in faults:
            raise InfrastructureError(f"n7 did not play fault {name} on the PICK of S{station}",
                                      t=hit[0].t_us / 1e6)


def station_frames(frames: list[Frame], station: int, kind: str) -> list[Frame]:
    return [f for f in frames if not f.tx and f.type == kind and f.src == station]


def heartbeats(frames: list[Frame], station: int) -> list[Frame]:
    return [f for f in station_frames(frames, station, "HEARTBEAT") if f.crc_ok]


def first_beacon_us(frames: list[Frame], station: int) -> int:
    """n7's first beacon after the station's boot: the earliest one it can have heard."""
    boot = gen_resc.BOOT_OFFSET_MS[station] * 1000
    return min((f.t_us for f in frames if f.tx and f.type == "BEACON" and f.t_us > boot),
               default=boot)


class Detail(str):
    """A sentence of a verdict with the pair that disagreed and when (s), for the report."""

    expected: str = ""
    actual: str = ""
    at: float | None = None


def why(text: str, expected: str, actual: str, t_us: float | None = None) -> Detail:
    detail = Detail(text)
    detail.expected, detail.actual = expected, actual
    detail.at = None if t_us is None else t_us / 1e6
    return detail


def join(fails: list[str], evidence: list[str] | None = None) -> str:
    """At most three failures in one sentence; it keeps the pair of the first one."""
    text = Detail("; ".join([*fails[:3], *(evidence or [])]))
    text.__dict__.update(getattr(fails[0], "__dict__", {}))
    return text


def verdict(fails: list[str], detail: str) -> tuple[bool, str]:
    return (False, join(fails)) if fails else (True, detail)


def check_heartbeat_rate(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    fails: list[str] = []
    counts: dict[int, int] = {}
    end = (truth.last_sf + 1) * SUPERFRAME_US
    longest = HEARTBEAT_PERIOD_US + HEARTBEAT_TOL_US
    for k in STATIONS:
        hbs = sorted(f.t_us for f in heartbeats(frames, k))
        counts[k] = len(hbs)
        if not hbs:
            fails.append(why(f"S{k} no HEARTBEAT", "one every 2 s", "none in the run"))
            continue
        due = first_beacon_us(frames, k) + SYNC_DELAY_US + longest
        if hbs[0] > due:
            fails.append(why(f"S{k} first HEARTBEAT at t={hbs[0]} us (due by {due})",
                             f"by {due / 1e6:.2f} s", f"at {hbs[0] / 1e6:.2f} s", hbs[0]))
        for a, b in zip(hbs, hbs[1:]):
            if abs((b - a) - HEARTBEAT_PERIOD_US) > HEARTBEAT_TOL_US:
                fails.append(why(f"S{k} gap {b - a} us at t={a} "
                                 f"(want {HEARTBEAT_PERIOD_US} +- {HEARTBEAT_TOL_US})",
                                 "1.9 to 2.1 s between HEARTBEATs", f"{(b - a) / 1e6:.3f} s", a))
                break
        if end - hbs[-1] > longest:
            fails.append(why(f"S{k} silent after t={hbs[-1]} us (the run ends at {end})",
                             "a HEARTBEAT every 2 s to the end", "none", hbs[-1]))
        for f in heartbeats(frames, k):
            want = f.sf // HEARTBEAT_EVERY_SF & 0xFF
            if f.seq != want:
                fails.append(why(f"S{k} HEARTBEAT t={f.t_us} has seq {f.seq}, not {want} "
                                 f"(superframe {f.sf} / 10)", f"seq {want}", f"seq {f.seq}", f.t_us))
                break
    return verdict(fails, " ".join(f"S{k}={counts[k]}" for k in STATIONS))


def check_sync_accuracy(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    fails: list[str] = []
    errors: list[int] = []
    holdover: list[int] = []
    for k in STATIONS:
        start = first_beacon_us(frames, k) + SYNC_DELAY_US
        for f in heartbeats(frames, k):
            if f.t_us < start:
                continue
            if f.hb_t is None or f.status is None:
                fails.append(f"S{k} t={f.t_us} HEARTBEAT without its 7-byte payload")
                break
            err = abs(f.hb_t - f.t_us)
            errors.append(err)
            in_gap = f.sf in truth.f5_sfs
            if in_gap:
                holdover.append(err)
            if err > SYNC_TOL_US:
                where = " in the beacon gap" if in_gap else ""
                fails.append(why(f"S{k} t={f.t_us} error {err} us (> {SYNC_TOL_US}){where}",
                                 f"network time within {SYNC_TOL_US} us", f"{err} us off", f.t_us))
                break
            if not f.status & STATUS_SYNCED:
                fails.append(why(f"S{k} t={f.t_us} status bit 1 (synced) is 0", "bit 1 = 1",
                                 f"status 0x{f.status:02x}", f.t_us))
                break
    if not errors and not fails:
        return False, "no HEARTBEAT after sync"
    errors.sort()
    if fails:
        return verdict(fails, "")
    return True, (f"n={len(errors)} p95={errors[int(0.95 * (len(errors) - 1))]} us "
                  f"max={errors[-1]} us, in the beacon gap n={len(holdover)} "
                  f"max={max(holdover, default=0)} us")


def _carries(tx: bytes, at: int, f: Frame) -> bool:
    """Whether the transmitter's bytes from ``at`` on are the frame n7 logged."""
    p = tx[at + 5:at + f.length - 2]

    def u(first: int, size: int) -> int:
        return int.from_bytes(p[first:first + size], "little")

    if f.hb_t is not None and f.rms_ug is not None:
        return (u(0, 4), u(4, 1), u(5, 2)) == (f.hb_t, f.status, f.rms_ug)
    if f.pick_t_us is not None:
        return (u(0, 4) * 100 & 0xFFFFFFFF, u(4, 2)) == (f.pick_t_us, f.peak_ug10)
    return True


def foreign_frames(frames: list[Frame], sent_by: dict[int, bytes]) -> list[str]:
    """Intact station frames that the station they name never sent, in the order of the air.

    All stations run one ELF and ``src`` is what the frame says; ``sent_by`` is what each
    machine's own transmitter gave out."""
    fails: list[str] = []
    senders = 0
    for k in STATIONS:
        at = 0
        named = [f for f in frames if not f.tx and f.src == k and f.crc_ok
                 and f.type in STATION_TYPES]
        senders += bool(named)
        for f in named:
            head = bytes((FRAME_SYNC, f.length - 4, STATION_TYPES[f.type], k, f.seq))
            tx, found = sent_by[k], sent_by[k].find(head, at)
            while found >= 0 and not _carries(tx, found, f):
                found = tx.find(head, found + 1)
            if found < 0:
                fails.append(why(f"S{k} {f.type} t={f.t_us} was not sent by S{k}: another station "
                                 f"used its number", f"src {k} from station {k} only",
                                 "another station's frame", f.t_us))
                break
            at = found + 1
    if senders > 1 and len(fails) == senders:
        # then it is the records that are wrong: whoever sent the frames is in none of them
        raise InfrastructureError("the records of the transmitters do not match n7's log",
                                  events=fails[:3])
    return fails


def read_transmitters(run_dir: Path, frames: list[Frame]) -> dict[int, bytes]:
    out: dict[int, bytes] = {}
    for k in STATIONS:
        try:
            out[k] = (run_dir / f"n{k}.radio").read_bytes()
        except OSError as exc:
            raise InfrastructureError(f"no record of what S{k} transmitted: {exc}") from exc
    if any(not f.tx for f in frames) and not any(out.values()):
        raise InfrastructureError("n7 received frames, the records of the transmitters are empty")
    return out


def check_tdma_discipline(frames: list[Frame], truth: Truth,
                          junk: list[tuple[int, int, str]],
                          sent_by: dict[int, bytes] | None = None) -> tuple[bool, str]:
    fails: list[str] = foreign_frames(frames, sent_by) if sent_by is not None else []
    starts: list[int] = []
    ends: list[int] = []
    per_slot: dict[tuple[int, int], list[str]] = {}
    collided = False
    rx = [f for f in frames if not f.tx]
    for f in rx:
        who = f"S{f.src} {f.type} t={f.t_us}"
        if f.src not in STATIONS or f.type not in STATION_TYPES:
            fails.append(why(f"frame type={f.type} src={f.src} t={f.t_us} is not a station's",
                             "HEARTBEAT or PICK of S1..S6", f"{f.type} src={f.src}", f.t_us))
            continue
        if not f.crc_ok:
            if truth.f4 and not collided and f.src == F4_STATION and f.type == "PICK":
                collided = True  # n7's own interference
            else:
                fails.append(why(f"{who} has a bad CRC", "an intact frame", "bad CRC", f.t_us))
        if f.length > STATION_FRAME_MAX:
            fails.append(why(f"{who} is {f.length} bytes (> {STATION_FRAME_MAX})",
                             f"at most {STATION_FRAME_MAX} bytes", f"{f.length} bytes", f.t_us))
        if f.slot != f.src:
            slot = "the guard" if f.slot == 8 else f"slot {f.slot}"
            fails.append(why(f"{who} started in {slot}", f"slot {f.src}", slot, f.t_us))
            continue
        sent = per_slot.setdefault((f.src, f.sf), [])
        if f.type in sent:
            fails.append(why(f"{who} is a second {f.type} in one slot", f"one {f.type} per slot",
                             "two", f.t_us))
        if not sent:
            # a HEARTBEAT right behind a PICK is allowed by the statement: only the first
            # frame's air time is held against the slot
            starts.append(f.off_us)
            ends.append(f.off_us + f.air_us)
            if ends[-1] > SLOT_US:
                fails.append(why(f"{who} started {f.off_us} us into the slot: its air time ends "
                                 f"{ends[-1] - SLOT_US} us after the slot",
                                 f"air time over {SLOT_US} us into the slot", f"{ends[-1]} us",
                                 f.t_us))
        sent.append(f.type)
    fails += [why(f"{n} bytes at t={t} are not a frame", "only frames on the air",
                  f"{n} other bytes", t) for t, n, _slot in junk]
    if not rx:
        return False, "no station frame"
    return verdict(fails, f"frames={len(rx)}, first byte {min(starts, default=0)}.."
                          f"{max(starts, default=0)} us into the slot, air time ends by "
                          f"{max(ends, default=0)} of {SLOT_US} us")


def _pick_evidence(frames: list[Frame], truth: Truth, samples_dir: Path | None) -> list[str]:
    if samples_dir is None:
        return []
    lines: list[str] = []
    for f in frames:
        if f.pick_t_us is None:
            continue
        ev = replay.replay_pick(samples_dir, f.src, f.pick_t_us, truth.p_s.get(f.src))
        if ev is None:
            raise InfrastructureError(f"no generated samples of S{f.src} to replay")
        if ev.line() not in lines:
            lines.append(ev.line())
    return lines


def check_pick_accuracy(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    fails: list[str] = []
    details: list[str] = []
    bad: list[Frame] = []
    for k in truth.working:
        sent = station_frames(frames, k, "PICK")
        intact = [f for f in sent if f.crc_ok and f.pick_t_us is not None]
        if not intact:
            fails.append(why(f"S{k} no PICK" if not sent else f"S{k} no intact PICK",
                             f"an intact PICK of the P arrival at {truth.p_s[k]:.2f} s",
                             "none" if not sent else "only a damaged one", truth.p_s[k] * 1e6))
            continue
        f = intact[0]  # a retransmission repeats the pick time
        true_us = round(truth.p_s[k] * 1e6)
        err = f.pick_t_us - true_us
        # S4's first transmission is the one the interference hits: it counts for the latency
        late = sent[0].t_us - true_us
        details.append(f"S{k}={err / 1000:+.1f}ms(sent {late / 1e6:+.2f}s)")
        if abs(err) > PICK_TOL_US:
            fails.append(why(f"S{k} PICK error {err / 1000.0:+.1f} ms (limit 100 ms)",
                             f"P arrival at {true_us / 1e6:.3f} s +- 0.1 s",
                             f"pick time {f.pick_t_us / 1e6:.3f} s", f.pick_t_us))
            bad.append(f)
        elif late > PICK_LATENCY_US:
            fails.append(why(f"S{k} PICK sent {late / 1e6:.2f} s after the P arrival (limit 2 s)",
                             "sent within 2 s", f"{late / 1e6:.2f} s", sent[0].t_us))
    if fails:
        return False, join(fails, _pick_evidence(bad[:3], truth, samples_dir))
    return True, " ".join(details)


def check_no_false_pick(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    fails: list[str] = []
    bad: list[Frame] = []
    total = 0
    for k in STATIONS:
        # a frame with a bad CRC has no trustworthy payload, except the one n7 collided with
        picks = [f for f in station_frames(frames, k, "PICK") if f.pick_t_us is not None
                 and (f.crc_ok or k == F4_STATION)]
        total += len(picks)
        if not picks:
            continue
        f = picks[0]
        if k == truth.dead:
            fails.append(why(f"S{k} PICK t={f.t_us}, its sensor is dead",
                             "no PICK from a dead sensor", "a PICK", f.t_us))
            bad.append(f)
            continue
        early = [p for p in picks if p.pick_t_us < truth.p_s[k] * 1e6 - PICK_TOL_US]
        if early:
            fails.append(why(f"S{k} PICK time {early[0].pick_t_us} us is before the P arrival "
                             f"({round(truth.p_s[k] * 1e6)} us)",
                             f"no pick before {truth.p_s[k] - 0.1:.2f} s",
                             f"pick time {early[0].pick_t_us / 1e6:.2f} s", early[0].pick_t_us))
            bad.append(early[0])
        ahead = [p for p in picks if p.t_us < p.pick_t_us]
        if ahead:
            fails.append(why(f"S{k} PICK sent at t={ahead[0].t_us} us, before the arrival it "
                             f"reports ({ahead[0].pick_t_us} us)", "sent after its pick time",
                             f"{(ahead[0].pick_t_us - ahead[0].t_us) / 1e6:.2f} s before",
                             ahead[0].t_us))
        if len({(p.seq, p.pick_t_us) for p in picks}) > 1:
            other = next(p for p in picks if (p.seq, p.pick_t_us) != (f.seq, f.pick_t_us))
            fails.append(why(f"S{k} sent more than one PICK (seq or pick time changed)",
                             f"copies of seq {f.seq}, pick time {f.pick_t_us} us",
                             f"seq {other.seq}, pick time {other.pick_t_us} us", other.t_us))
    if fails:
        return False, join(fails, _pick_evidence(bad[:3], truth, samples_dir))
    return True, f"picks={total}"


def _check_rms(hbs: list[Frame], k: int, truth: Truth, samples_dir: Path) -> str | None:
    judged = [f for f in hbs if RMS_FROM_US <= f.t_us < truth.p_s[k] * 1e6]
    if not judged:
        return None
    z = replay.station_z_ug(samples_dir, k)
    if z is None:
        raise InfrastructureError(f"no generated samples of S{k} to compare the noise RMS with")
    for f in judged:
        want = [replay.deviation_rms_ug(z, t // 10_000, RMS_WINDOW)
                for t in (f.t_us - FIFO_US, f.t_us)]
        low, high = min(want) * (1 - RMS_TOL), max(want) * (1 + RMS_TOL)
        if f.rms_ug is None or not low <= f.rms_ug <= high:
            return why(f"S{k} noise RMS {f.rms_ug} ug at t={f.t_us} (the last 500 samples have "
                       f"{want[1]:.0f} ug, limit +-20 %)", f"{low:.0f} to {high:.0f} ug",
                       f"{f.rms_ug} ug", f.t_us)
    return None


def check_sensor_health(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    fails: list[str] = []
    deadline = gen_resc.BOOT_OFFSET_MS[truth.dead] * 1000 + HEALTH_DELAY_US
    dead = [f for f in heartbeats(frames, truth.dead) if f.t_us >= deadline]
    if not dead:
        fails.append(f"S{truth.dead} (dead sensor) no HEARTBEAT from 10 s after boot")
    for f in dead:
        if f.status is None or f.status & STATUS_SENSOR_OK:
            fails.append(why(f"S{truth.dead} (dead sensor) status bit 0 = 1 at t={f.t_us}, more "
                             "than 10 s after boot", "bit 0 = 0", "bit 0 = 1", f.t_us))
            break
        if f.rms_ug is None or f.rms_ug >= RMS_FLAT_UG:
            fails.append(why(f"S{truth.dead} (dead sensor) noise RMS {f.rms_ug} ug at t={f.t_us}",
                             f"below {RMS_FLAT_UG} ug", f"{f.rms_ug} ug", f.t_us))
            break
    for k in truth.working:
        hbs = heartbeats(frames, k)
        if not hbs:
            fails.append(f"S{k} no HEARTBEAT")
            continue
        bad = [f for f in hbs if f.status is None or not f.status & STATUS_SENSOR_OK]
        if bad:
            fails.append(why(f"S{k} status bit 0 = 0 at t={bad[0].t_us}, its sensor works",
                             "bit 0 = 1", "bit 0 = 0", bad[0].t_us))
        elif samples_dir is not None:
            wrong = _check_rms(hbs, k, truth, samples_dir)
            if wrong:
                fails.append(wrong)
    return verdict(fails, f"S{truth.dead} flat, others ok")


def _check_f4(frames: list[Frame]) -> tuple[bool, str]:
    picks = station_frames(frames, F4_STATION, "PICK")
    if not picks:
        return False, "S4 sent no PICK"
    first = picks[0]
    if first.crc_ok:
        return False, f"S4 first PICK t={first.t_us} was not sent in slot 4"
    again = [f for f in picks[1:] if f.seq == first.seq and f.crc_ok]
    if not again:
        return False, why(f"S4 no intact retransmission of PICK seq={first.seq}",
                          f"the PICK again in superframe {first.sf + 1}", "none", first.t_us)
    if again[0].sf != first.sf + 1 or again[0].slot != F4_STATION:
        return False, why(f"S4 retransmission in superframe {again[0].sf} slot {again[0].slot} "
                          f"(want {first.sf + 1} slot 4)", f"superframe {first.sf + 1}, slot 4",
                          f"superframe {again[0].sf}, slot {again[0].slot}", again[0].t_us)
    copies = [f for f in picks if f.seq == first.seq]  # another seq is no-false-pick's business
    if len(copies) > 2:
        return False, why(f"S4 repeated its PICK after the ACK (t={copies[2].t_us})",
                          "2 transmissions", f"{len(copies)}", copies[2].t_us)
    return True, f"S4 collided t={first.t_us}, again t={again[0].t_us}"


def _check_f6(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    picks = station_frames(frames, F6_STATION, "PICK")
    if not picks:
        return False, "S1 sent no PICK"
    first = picks[0]
    want = [first.sf + i for i in range(MAX_RETRANSMITS + 1)]
    if want[-1] + 1 > truth.last_sf:
        return False, f"S1 PICK t={first.t_us} is too late to see its retransmissions"
    got = [f.sf for f in picks if f.seq == first.seq]
    if got != want:
        return False, why(f"S1 PICK was never acknowledged and went out {len(picks)} time(s), "
                          f"{len(got)} with seq={first.seq}, in superframes {got} (want {want})",
                          f"superframes {want}", f"{got}", first.t_us)
    return True, f"S1 not acknowledged, sent {len(got)} times"


def check_retransmit(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    results = [_check_f4(frames)] if truth.f4 else []
    if truth.f6:
        results.append(_check_f6(frames, truth))
    faulted = {F4_STATION} | ({F6_STATION} if truth.f6 else set())
    for k in truth.working:
        picks = station_frames(frames, k, "PICK")
        if k not in faulted and len(picks) > 1 and len({(p.seq, p.pick_t_us) for p in picks}) == 1:
            results.append((False, why(f"S{k} repeated an acknowledged PICK (t={picks[1].t_us})",
                                       "1 transmission", f"{len(picks)}", picks[1].t_us)))
    fails = [detail for ok, detail in results if not ok]
    return verdict(fails, "; ".join(detail for _ok, detail in results))


CHECKS = ("heartbeat-rate", "sync-accuracy", "tdma-discipline", "pick-accuracy", "no-false-pick",
          "sensor-health", "retransmit")


def run(lines: list[str], truth: Truth,
        samples_dir: Path | None = None) -> list[tuple[str, bool, str]]:
    """Judge the lines of n7's log; raises InfrastructureError when they are not evidence."""
    frames = parse_log_lines(lines)
    verify_evidence(lines, frames, truth)
    junk = [(int(m.group(1)), int(m.group(2)), m.group(3))
            for m in map(JUNK_RE.match, map(str.strip, lines)) if m]
    sent_by = None if samples_dir is None else read_transmitters(samples_dir, frames)
    results = (check_heartbeat_rate(frames, truth), check_sync_accuracy(frames, truth),
               check_tdma_discipline(frames, truth, junk, sent_by),
               check_pick_accuracy(frames, truth, samples_dir),
               check_no_false_pick(frames, truth, samples_dir),
               check_sensor_health(frames, truth, samples_dir), check_retransmit(frames, truth))
    return [(name, *result) for name, result in zip(CHECKS, results)]


def judge(log: Path, truth: Path, samples_dir: Path | None) -> dict[str, Any]:
    """The verdict document grade.py reads; any failure of this program is a void run."""
    try:
        rows = run(read_lines(log), load_truth(truth), samples_dir)
    except InfrastructureError as exc:
        return {"void": {"text": str(exc), "t": exc.t, "events": exc.events}, "checks": []}
    except Exception as exc:  # noqa: BLE001 - a crash of the validator is never the student's
        return {"void": {"text": f"the validator crashed: {exc!r}", "t": None, "events": []},
                "checks": []}
    return {"void": None,
            "checks": [{"id": i, "passed": ok, "detail": str(detail),
                        "expected": getattr(detail, "expected", ""),
                        "actual": getattr(detail, "actual", ""), "at": getattr(detail, "at", None)}
                       for i, ok, detail in rows]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    parser.add_argument("truth", type=Path)
    parser.add_argument("--samples-dir", type=Path, default=None,
                        help="directory of the generator's S1..S6.resd files and the "
                             "transmitters' records n1..n6.radio")
    parser.add_argument("--json", type=Path, default=None, help="write the verdict document here")
    args = parser.parse_args()
    doc = judge(args.log, args.truth, args.samples_dir)
    if args.json is not None:
        args.json.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    if doc["void"]:
        print(f"VOID {doc['void']['text']}")
        return 3
    for check in doc["checks"]:
        print(f"{check['id']}: {'PASS' if check['passed'] else 'FAIL'} {check['detail']}")
    return 0 if all(c["passed"] for c in doc["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
