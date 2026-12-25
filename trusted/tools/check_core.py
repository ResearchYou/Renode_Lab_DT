#!/usr/bin/env python3
"""Check n7's evidence log of a core-level QuakeNet run against the truth.

    python3 tools/check_core.py N7_LOG TRUTH_JSON [--samples-dir DIR] [--json OUT]

One line per check, ``<id>: PASS|FAIL <detail>`` (docs/SCENARIO.md section 7):
  heartbeat-rate   one HEARTBEAT every 10th superframe, from the first beacons to the end, its seq
                   that superframe's number / 10;
  sync-accuracy    HEARTBEAT time within 2 ms of n7's true first-byte time, also after 8 s
                   without a beacon (F5), and status bit 1 set;
  tdma-discipline  every station frame intact, at most 14 bytes, started at most 5.4 ms into its slot, and
                   sent by the station whose number it carries (n<k>.radio, what station k's
                   transmitter gave out);
  pick-accuracy    every working station picks its P arrival within 100 ms and sends the PICK
                   within 2 s of it;
  no-false-pick    no PICK from the dead sensor, before the station's P, sent before the arrival
                   it reports, or a second one;
  sensor-health    the station whose sensor dies reports bit 0 = 1 until it does and 0 from 7 s after
                   (from 10 s after boot at the earliest), every other station 1; the noise RMS in the
                   HEARTBEAT is that of the station's samples;
  retransmit       F4: S4's collided PICK is repeated intact in the next superframe; F6: every
                   PICK is repeated in consecutive superframes until a copy is acknowledged (0 to 3
                   are not, drawn per station), at most 3 times; nobody repeats an acknowledged one.
A truth file of level 2 adds:
  beacon-resync    F7: S3's PICK is repeated in the very superframes whose beacons ask for it, and no
                   longer, although each of these beacons comes right behind junk;
  peak-accuracy    the PICK's second field is the peak of the band-passed Z in the second after the
                   pick, as the generated samples have it;
  pd-accuracy      one AMP per working station, for the arrival of its PICK, within 5 s, its Pd
                   within a factor 1.5 of the true vertical displacement.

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
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gen"))
import draw_run  # noqa: E402
import gen_resc  # noqa: E402
import quake_gen  # noqa: E402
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
PICK_LATENCY_L2_US = 3_000_000
AMP_LATENCY_US = 5_000_000
PEAK_TOL = 0.20
PD_FACTOR = draw_run.PD_FACTOR
HEALTH_DELAY_US = 10_000_000
DEAD_SEEN_US = 7_000_000  # from a sensor's death to the report: its 5 s window, the FIFO and a quarter
# The 5 s window of every station, S2 boots at 1.2 s, is full from here on. The truck and the event
# then move the RMS of each station, so a value measured once does not pass.
RMS_FROM_US = 10_000_000
RMS_WINDOW = 500
RMS_TOL = 0.20
RMS_FLAT_UG = 50
FIFO_US = 280_000  # samples reach the firmware in bursts of 25: its newest one is this old at most
STATION_FRAME_MAX = 14  # the HEARTBEAT, 14.588 ms of air time
START_MAX_US = 5_400    # what the longest frame leaves of the slot; the station decides when it starts
MAX_RETRANSMITS = 3
F4_STATION = 4
F7_STATION = 3
F7_CUTS = 4
STATUS_SENSOR_OK = 0x01
STATUS_SYNCED = 0x02
STATIONS = (1, 2, 3, 4, 5, 6)
STATION_TYPES = {"HEARTBEAT": 0x10, "PICK": 0x11, "AMP": 0x12}
FRAME_SYNC = 0x7E

LINE_RE = re.compile(
    r"^N7 t=(\d+) (tx|rx) type=(\w+) src=(\d+) seq=(\d+) len=(\d+) crc=(ok|bad) "
    r"slot=(guard|\d+) off_us=(\d+) air_us=(\d+)"
    r"(?: ack=0x([0-9a-fA-F]+) sf=(\d+))?"
    r"(?: hb_t=(\d+) status=0x([0-9a-fA-F]+)(?: rms_ug=(\d+))?)?"
    r"(?: pick_t_us=(\d+) peak_ug10=(\d+))?"
    r"(?: amp_t_us=(\d+) pd_um=(\d+))?$")
JUNK_RE = re.compile(r"^N7 t=(\d+) rx junk n=(\d+) slot=(guard|\d+)$")
FAULT_RE = re.compile(r"^N7 t=(\d+) fault (F\d)\b(?:.*\bsf=(\d+))?")
BOOT_RE = re.compile(r"^N7 boot role=0x[0-9a-f]+ origin_ms=(\d+) f5_origin_ms=(\d+) "
                     r"flags=0x([0-9a-f]+)(?: nacks=0x([0-9a-f]+))?$")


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
    amp_t_us: int | None = None
    pd_um: int | None = None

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
    dead_from_s: float = 0.0  # when its sensor dies; 0: dead all run
    f5_first_sf: int | None = None
    f5_skips: int = F5_SKIPS
    seconds: float = 45.0
    level: int = 1
    f7_cut: int = 0
    f7_nacks: int = 0
    pd_um: dict[int, float] = field(default_factory=dict)
    # F6: copies of each station's PICK that are not acknowledged, 3 = none is (gen_resc.py)
    nacks: dict[int, int] = field(default_factory=lambda: {1: 3, 4: 1})

    def lost(self, station: int) -> int:
        """How many copies of this station's PICK get no ACK."""
        n = self.nacks.get(station, 0) if self.f6 else 0
        return max(n, 1) if self.f4 and station == F4_STATION else n

    @property
    def kinds(self) -> tuple[str, ...]:
        """The frames a station of this level sends."""
        return ("HEARTBEAT", "PICK", "AMP") if self.level == 2 else ("HEARTBEAT", "PICK")

    @property
    def pick_latency_us(self) -> int:
        return PICK_LATENCY_L2_US if self.level == 2 else PICK_LATENCY_US

    @property
    def cut_sfs(self) -> list[int]:
        """Superframes whose beacon n7 cuts off (F7)."""
        return [10 * (self.f7_cut + i) - 1 for i in range(F7_CUTS)] if self.f7_cut else []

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


def _true_pd_um(station: dict[str, Any]) -> float:
    """The peak vertical displacement: pd_true_cm of the P, split as the station's ground does it."""
    weights = tuple(station.get("p_weights", quake_gen.P_WEIGHTS))
    return float(station["pd_true_cm"]) * 1e4 * quake_gen.z_pd_share(weights)


def load_truth(path: Path) -> Truth:
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        first = data.get("f5_first_sf")
        level = int(data.get("level", 1))
        return Truth(
            level=level, f7_cut=int(data["f7_cut"]) if level == 2 else 0,
            f7_nacks=int(data["f7_nacks"]) if level == 2 else 0,
            pd_um={k: _true_pd_um(data["stations"][f"S{k}"]) for k in STATIONS} if level == 2 else {},
            origin_ms=round(float(data["event"]["origin_s"]) * 1000.0),
            p_s={k: float(data["stations"][f"S{k}"]["p_s"]) for k in STATIONS},
            f4=bool(data.get("f4", True)), f5=bool(data.get("f5", True)),
            f6=bool(data.get("f6", False)), dead=int(str(data.get("dead_station", "S5"))[1:]),
            dead_from_s=float(data.get("dead_from_s", 0.0)),
            f5_first_sf=None if first is None else int(first),
            f5_skips=int(data.get("f5_skips", F5_SKIPS)), seconds=float(data["seconds"]),
            nacks={int(n[1:]): int(v) for n, v in data["pick_nacks"].items()
                   if not (level == 2 and int(n[1:]) == F7_STATION)}
            if "pick_nacks" in data else {1: 3, 4: 1})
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
            rms_ug=num(15), pick_t_us=num(16), peak_ug10=num(17), amp_t_us=num(18),
            pd_um=num(19)))
    return frames


def read_lines(path: Path) -> list[str]:
    try:
        return path.read_text(errors="replace").splitlines()
    except OSError as exc:
        raise InfrastructureError(f"no evidence log: {exc}") from exc


def parse_log(path: Path) -> list[Frame]:
    return parse_log_lines(read_lines(path))


def verify_evidence(lines: list[str], frames: list[Frame], truth: Truth) -> None:
    """Raise unless n7 ran to the end, sent its beacons and played the faults of the truth file.

    None of this depends on what the stations do."""
    boot = next((m for m in map(BOOT_RE.match, map(str.strip, lines)) if m), None)
    if boot is None:
        raise InfrastructureError("n7 logged no boot line", events=lines[:5])
    flags = int(boot.group(3), 16)
    want = 0x80000000 | truth.f4 << 0 | truth.f5 << 1 | truth.f6 << 2
    want |= bool(truth.f7_cut) << 3 | truth.f7_cut << 16 | truth.f7_nacks << 20
    if flags & 0x803F000F != want or int(boot.group(1)) != truth.origin_ms:
        raise InfrastructureError("n7's event table is not that of the truth file",
                                  events=[boot.group(0)])
    if truth.f6 and int(boot.group(4) or "0", 16) != gen_resc.nacks_word(truth.nacks):
        raise InfrastructureError("n7's lost ACKs are not those of the truth file",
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
    f7 = {kind: [int(m.group(1)) for m in map(re.compile(
        rf"^N7 t=\d+ fault F7 {kind} sf=(\d+)").match, map(str.strip, lines)) if m]
        for kind in ("cut", "junk")}
    if f7["cut"] != truth.cut_sfs:
        raise InfrastructureError(f"n7 cut the beacons of superframes {f7['cut']}, the truth file "
                                  f"says {truth.cut_sfs}")
    if truth.f7_cut:
        # the first whole beacon after each PICK in S3's slot, whenever the station sent it
        whole = [sf for sf in range(truth.last_sf + 1)
                 if sf not in truth.f5_sfs and sf not in truth.cut_sfs]
        due = {next((sf for sf in whole if sf > f.sf), None)
               for f in station_frames(frames, F7_STATION, "PICK")
               if f.crc_ok and f.slot == F7_STATION} - {None}
        if not due <= set(f7["junk"]):
            raise InfrastructureError(f"n7 sent junk in front of the beacons {f7['junk']}, S3's "
                                      f"PICKs ask for {sorted(due)}")
    sent = [f.sf for f in frames if f.tx and f.type == "BEACON"]
    expected = [sf for sf in range(truth.last_sf + 1)
                if sf not in truth.f5_sfs and sf not in truth.cut_sfs]
    if sent != expected:
        missing = sorted(set(expected) - set(sent))
        first = missing[0] if missing else 0
        raise InfrastructureError(
            f"n7's log is incomplete: {len(missing)} of {len(expected)} beacons missing, the first "
            f"in superframe {first}", t=first * SUPERFRAME_US / 1e6, events=lines[-5:])
    lost = [k for k, n in truth.nacks.items() if n]
    for on, name, stations in ((truth.f4, "F4", [F4_STATION]), (truth.f6, "F6", lost)):
        hit = [f for k in stations for f in station_frames(frames, k, "PICK") if f.slot == k]
        if on and hit and name not in faults:
            raise InfrastructureError(f"n7 did not play fault {name} on the PICK of S{hit[0].src}",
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
    if f.amp_t_us is not None:
        return (u(0, 4) * 100 & 0xFFFFFFFF, u(4, 2)) == (f.amp_t_us, f.pd_um)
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
        if f.src not in STATIONS or f.type not in truth.kinds:
            fails.append(why(f"frame type={f.type} src={f.src} t={f.t_us} is not a station's",
                             f"{' or '.join(truth.kinds)} of S1..S6", f"{f.type} src={f.src}", f.t_us))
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
            # frame's start is judged. Air time is the protocol's: at this limit it ends in the slot
            starts.append(f.off_us)
            ends.append(f.off_us + f.air_us)
            if f.off_us > START_MAX_US:
                fails.append(why(f"{who} started {f.off_us} us into the slot (> {START_MAX_US})",
                                 f"a start at most {START_MAX_US} us into the slot",
                                 f"{f.off_us} us", f.t_us))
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
        elif late > truth.pick_latency_us:
            limit = truth.pick_latency_us // 1_000_000
            fails.append(why(f"S{k} PICK sent {late / 1e6:.2f} s after the P arrival (limit "
                             f"{limit} s)", f"sent within {limit} s", f"{late / 1e6:.2f} s", sent[0].t_us))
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


def _check_rms(hbs: list[Frame], k: int, samples_dir: Path) -> str | None:
    judged = [f for f in hbs if f.t_us >= RMS_FROM_US]
    if not judged:
        return None
    z = replay.station_z_ug(samples_dir, k)
    if z is None:
        raise InfrastructureError(f"no generated samples of S{k} to compare the noise RMS with")
    for f in judged:
        newest = f.t_us // 10_000
        want = [replay.deviation_rms_ug(z, n, RMS_WINDOW)
                for n in range(newest - FIFO_US // 10_000, newest + 2)]  # QnAccel is one ahead
        low, high = min(want) * (1 - RMS_TOL), max(want) * (1 + RMS_TOL)
        if f.rms_ug is None or not low <= f.rms_ug <= high:
            return why(f"S{k} noise RMS {f.rms_ug} ug at t={f.t_us} (the last 500 samples have "
                       f"{want[-2]:.0f} ug, limit +-20 %)", f"{low:.0f} to {high:.0f} ug",
                       f"{f.rms_ug} ug", f.t_us)
    return None


def check_sensor_health(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    fails: list[str] = []
    died = round(truth.dead_from_s * 1e6)
    deadline = max(gen_resc.BOOT_OFFSET_MS[truth.dead] * 1000 + HEALTH_DELAY_US, died + DEAD_SEEN_US)
    alive = [f for f in heartbeats(frames, truth.dead) if f.t_us < died]
    bad = [f for f in alive if f.status is None or not f.status & STATUS_SENSOR_OK]
    if bad:
        fails.append(why(f"S{truth.dead} status bit 0 = 0 at t={bad[0].t_us}, its sensor still works "
                         f"(it dies at t={died})", "bit 0 = 1", "bit 0 = 0", bad[0].t_us))
    elif alive and samples_dir is not None:
        wrong = _check_rms(alive, truth.dead, samples_dir)
        if wrong:
            fails.append(wrong)
    dead = [f for f in heartbeats(frames, truth.dead) if f.t_us >= deadline]
    if not dead:
        fails.append(f"S{truth.dead} (dead sensor) no HEARTBEAT from t={deadline} on")
    for f in dead:
        if f.status is None or f.status & STATUS_SENSOR_OK:
            fails.append(why(f"S{truth.dead} (dead sensor) status bit 0 = 1 at t={f.t_us}, its "
                             f"sensor is dead since t={died}", "bit 0 = 0", "bit 0 = 1", f.t_us))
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
            wrong = _check_rms(hbs, k, samples_dir)
            if wrong:
                fails.append(wrong)
    return verdict(fails, f"S{truth.dead} flat, others ok")


def _check_f4(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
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
    n = truth.lost(F4_STATION)
    total = min(n + 1, MAX_RETRANSMITS + 1)
    if len(copies) > total:
        after = "after the ACK" if n < MAX_RETRANSMITS else "a fourth time"
        return False, why(f"S4 repeated its PICK {after} (t={copies[total].t_us})",
                          f"{total} transmissions", f"{len(copies)}", copies[total].t_us)
    want = [first.sf + i for i in range(total)]
    got = [f.sf for f in copies]
    if got != want:
        return False, why(f"S4 PICK with {n} lost copies went out in superframes {got} (want {want})",
                          f"superframes {want}", f"{got}", first.t_us)
    return True, f"S4 collided t={first.t_us}, again t={again[0].t_us}, sent {total} times"


def _check_unacknowledged(frames: list[Frame], truth: Truth, station: int,
                          nacks: int | None = None) -> tuple[bool, str]:
    """A PICK whose first ``nacks`` copies are not acknowledged (None: no copy ever is)."""
    who = f"S{station}"
    picks = station_frames(frames, station, "PICK")
    if not picks:
        return False, f"{who} sent no PICK"
    first = picks[0]
    want = [first.sf + i for i in range((MAX_RETRANSMITS if nacks is None else nacks) + 1)]
    never = "was never acknowledged" if nacks is None else f"was acknowledged at copy {nacks + 1}"
    if want[-1] + 1 > truth.last_sf:
        return False, f"{who} PICK t={first.t_us} is too late to see its retransmissions"
    got = [f.sf for f in picks if f.seq == first.seq]
    if got != want:
        return False, why(f"{who} PICK {never} and went out {len(picks)} time(s), "
                          f"{len(got)} with seq={first.seq}, in superframes {got} (want {want})",
                          f"superframes {want}", f"{got}", first.t_us)
    if nacks is None:
        return True, f"{who} not acknowledged, sent {len(got)} times"
    return True, f"{who} sent {len(got)} times, acknowledged at the last"


def check_retransmit(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    results = [_check_f4(frames, truth)] if truth.f4 else []
    faulted = {F4_STATION} if truth.f4 else set()
    faulted |= {F7_STATION} if truth.f7_cut else set()  # beacon-resync's business
    for k in truth.working:
        if k in faulted:
            continue
        lost = truth.lost(k)
        if lost:
            results.append(_check_unacknowledged(frames, truth, k,
                                                 None if lost == MAX_RETRANSMITS else lost))
            continue
        picks = station_frames(frames, k, "PICK")
        if len(picks) > 1 and len({(p.seq, p.pick_t_us) for p in picks}) == 1:
            results.append((False, why(f"S{k} repeated an acknowledged PICK (t={picks[1].t_us})",
                                       "1 transmission", f"{len(picks)}", picks[1].t_us)))
    fails = [detail for ok, detail in results if not ok]
    return verdict(fails, "; ".join(detail for _ok, detail in results))


# --- level 2 --------------------------------------------------------------------------------------

def check_beacon_resync(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    """A repetition in superframe n + 1, and the end of them, show that the beacon of n + 1 was
    understood: only its ACK bit asks for a copy, and how many copies it takes is drawn."""
    ok, detail = _check_unacknowledged(frames, truth, F7_STATION, truth.f7_nacks)
    return ok, detail if not ok else f"{detail}; every answer came behind junk"


def _band_passed(samples_dir: Path, k: int) -> list[float]:
    z = replay.station_z_ug(samples_dir, k)
    if z is None:
        raise InfrastructureError(f"no generated samples of S{k} to compare the peak with")
    return replay.band_passed_mg(z)


def check_peak_accuracy(frames: list[Frame], truth: Truth,
                        samples_dir: Path | None = None) -> tuple[bool, str]:
    fails: list[str] = []
    details: list[str] = []
    for k in truth.working:
        f = next((p for p in station_frames(frames, k, "PICK") if p.crc_ok), None)
        if f is None or f.pick_t_us is None or f.peak_ug10 is None:
            fails.append(why(f"S{k} no intact PICK", "a PICK with its peak", "none"))
            continue
        if samples_dir is None:
            continue
        # The window starts at the station's own pick; pick-accuracy judges that. Its sample may
        # be two off: 10 ms of rounding, and up to 23 ms of the sensor's clock (550 ppm after 41 s).
        first = round(f.pick_t_us / 10_000)
        y = _band_passed(samples_dir, k)
        want = [10.0 * replay.peak(y, i, replay.PEAK_SAMPLES) for i in range(first - 2, first + 3)]
        low, high = min(want) * (1 - PEAK_TOL), max(want) * (1 + PEAK_TOL)
        details.append(f"S{k}={f.peak_ug10}({want[2]:.0f})")
        if not low <= f.peak_ug10 <= high:
            fails.append(why(f"S{k} PICK peak {f.peak_ug10} x 0.1 mg (the band-passed Z reaches "
                             f"{want[2]:.0f} in the second after the pick, limit +-20 %)",
                             f"{low:.0f} to {high:.0f} x 0.1 mg", f"{f.peak_ug10} x 0.1 mg", f.t_us))
    return verdict(fails, " ".join(details))


def check_pd_accuracy(frames: list[Frame], truth: Truth) -> tuple[bool, str]:
    fails: list[str] = []
    details: list[str] = []
    for k in STATIONS:
        amps = [f for f in station_frames(frames, k, "AMP") if f.crc_ok and f.pd_um is not None]
        if k == truth.dead:
            if amps:
                fails.append(why(f"S{k} AMP t={amps[0].t_us}, its sensor is dead",
                                 "no AMP from a dead sensor", "an AMP", amps[0].t_us))
            continue
        if len(amps) != 1:
            fails.append(why(f"S{k} sent {len(amps)} intact AMPs (want 1)", "one AMP",
                             f"{len(amps)}", truth.p_s[k] * 1e6))
            continue
        f, want = amps[0], truth.pd_um[k]
        pick = next((p.pick_t_us for p in station_frames(frames, k, "PICK") if p.crc_ok), None)
        late = f.t_us - truth.p_s[k] * 1e6
        details.append(f"S{k}={f.pd_um}/{want:.0f}um(sent {late / 1e6:+.2f}s)")
        if not want / PD_FACTOR <= f.pd_um <= want * PD_FACTOR:
            fails.append(why(f"S{k} Pd {f.pd_um} um, the ground moved {want:.0f} um (limit: factor "
                             f"{PD_FACTOR})", f"{want / PD_FACTOR:.0f} to {want * PD_FACTOR:.0f} um",
                             f"{f.pd_um} um", f.t_us))
        elif f.amp_t_us != pick:
            fails.append(why(f"S{k} AMP carries the pick time {f.amp_t_us} us, its PICK {pick} us",
                             f"{pick} us", f"{f.amp_t_us} us", f.t_us))
        elif late > AMP_LATENCY_US:
            fails.append(why(f"S{k} AMP sent {late / 1e6:.2f} s after the P arrival (limit 5 s)",
                             "sent within 5 s", f"{late / 1e6:.2f} s", f.t_us))
        elif late < quake_gen.PD_WINDOW_S * 1e6 - PICK_TOL_US:
            fails.append(why(f"S{k} AMP sent {late / 1e6:.2f} s after the P arrival, before its 3 s "
                             "are over", "sent after the 3 s", f"{late / 1e6:.2f} s", f.t_us))
    return verdict(fails, " ".join(details))


CHECKS_L2 = ("beacon-resync", "peak-accuracy", "pd-accuracy")
CHECKS = ("heartbeat-rate", "sync-accuracy", "tdma-discipline", "pick-accuracy", "no-false-pick",
          "sensor-health", "retransmit")


def checks_of(level: int) -> tuple[str, ...]:
    return CHECKS + CHECKS_L2 if level == 2 else CHECKS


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
    names = checks_of(truth.level)
    if truth.level == 2:
        results += (check_beacon_resync(frames, truth),
                    check_peak_accuracy(frames, truth, samples_dir), check_pd_accuracy(frames, truth))
    return [(name, *result) for name, result in zip(names, results, strict=True)]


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
