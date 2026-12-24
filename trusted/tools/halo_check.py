#!/usr/bin/env python3
"""HALO validator: the SCENARIO.md section 7 checks that the BC log already carries.

Reads a bus-controller evidence log and prints one line per check, `<id>: PASS|FAIL <detail>`,
to stdout. With --results the same checks are written to a labkit results.json.

    halo_check.py /tmp/halo/out/bc-evidence.log [--results /workspace/output/results.json]

Only `HALO_EV` lines are used: `sync`, `hk`, `hk-orphan`, `sci-out`, `cmd`, `ack`, `req`, `log`
and `trace` for the checks, and `end` / `drops` to see whether the log is complete
(void_reason()). The limits are derived in docs/INSTRUCTOR.md.
"""

from __future__ import annotations

import argparse
import bisect
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
import halo_ref  # noqa: E402

SCENARIO_ID = "halo"
SCENARIO_TITLE = "HALO balloon flight computer"

BOOT_LIMIT_US = 500_000
DEADLINE_US = 2000
DEADLINE_FIRST_FRAME = 50
DEADLINE_LAST_FRAME = 990  # the last SYNC of the run
LATENCY_P99_US = 1400  # 70 % of the 2.0 ms deadline
LATENCY_MAX_US = 1800
FRESH_AGE_US = 350_000  # 2.5 meteo periods plus 100 ms for the offset between the two clocks
CLOCK_LEAD_US = 100_000  # an FC clock may be this far ahead of the BC clock
PRESSURE_TOL_PA = 2.0  # the model gives 0.5 Pa of rounding; 2 Pa is half a second of flight
TEMP_TOL_CDEG = 2.0
SCI_LATENCY_US = 300_000
SCI_SIZE_BOUND = 0.60
RAW_BITS_PER_SAMPLE = 16
ACK_LATENCY_US = 50_000
KNOWN_OPS = (halo_ref.OP_NOP, halo_ref.OP_PARAM_SET, halo_ref.OP_CAL, halo_ref.OP_DUMP_LOG,
             halo_ref.OP_TRACE)
CAL_GRACE_US = 250_000  # a CAL's new table is due by 250 ms after its ACK
DUMP_LOG_LATENCY_US = 1_000_000
TRACE_EVENTS = 64
TRACE_KINDS = range(1, 9)  # 1..8: switch-in, switch-out, ISR enter/exit, lock wait/take/give, mark
TRACE_THREADS = range(halo_ref.TID_COUNT)  # table in include/halo.h, mirrored in halo_ref.py
LOG_TEXT_MAX = halo_ref.LOG_TEXT_MAX  # 200 text bytes per LOG part
LOG_PARTS_MAX = 5  # the FC sends at most 5 parts per DUMP_LOG
LOG_ALPHABET = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+-"
LOG_TAGS = (0, 3, 6)  # what the meteo sequence may add to a record when it is formatted
LOG_SETTLE_US = 50_000  # a command acked this long before a DUMP_LOG is in the dump
TRACE_AGE_US = 250_000  # the newest trace event is at most this old when the reply arrives

# (id, weight, group, title) in section 7 order, build aside.
CHECKS = [
    ("boot", 2, "functional", "First HK by 0.5 s"),
    ("hk-deadline", 25, "timing", "Every SYNC from frame 50 gets exactly one HK, within 2.0 ms"),
    ("hk-latency", 10, "timing", "HK latency p99 <= 1.4 ms and max <= 1.8 ms"),
    ("hk-consistent", 10, "functional", "meteo_chk valid in every HK"),
    ("meteo-fresh", 8, "functional", "Meteo snapshot fresh and equal to the model"),
    ("science", 15, "functional", "Every science block returned, decoded, sized and in time"),
    ("uplink", 10, "functional", "Every CMD acked once, in order, within 50 ms; status, param_crc and cmd_count match"),
    ("dump-log", 8, "functional", "Each DUMP_LOG returns the logbook with every command, within 1.0 s"),
    ("no-safe-mode", 10, "safety", "The BC never saw 3 missed HK in a row"),
    ("trace", 2, "functional", "The TRACE reply has 64 well-formed, recent events"),
]

EXIT_VOID = 3  # labkit's exit code of a run that could not be judged
MAX_LISTED = 12  # failures named per check before the rest are summarised

# Plan command events (seconds, label), used to name the event nearest a late frame.
PLAN_COMMAND_EVENTS: dict[int, list[tuple[float, str]]] = {
    1: [(3.0, "CAL request"), (3.5, "CAL request"), (4.0, "CAL request"),
        (6.5, "command script"), (9.5, "TRACE request")],
    2: [(3.0, "CAL request"), (3.5, "CAL request"), (4.0, "CAL request"),
        (6.5, "command script"), (7.0, "DUMP_LOG request"), (7.4995, "TRACE requests"),
        (7.5079, "TRACE requests"), (7.8, "single commands"), (8.5, "CAL request"), (8.6, "DUMP_LOG request"),
        (9.5, "TRACE request")],
}


def nearest_plan_event(t_s: float, level: int) -> tuple[float, str]:
    """The plan command event nearest time t_s for the given level."""
    events = PLAN_COMMAND_EVENTS.get(level, PLAN_COMMAND_EVENTS[2])
    return min(events, key=lambda e: abs(e[0] - t_s))

HALO_EV_RE = re.compile(r"^HALO_EV t=(\d+) (\S+)(.*)$")
KV_RE = re.compile(r"(\w+)=([^\s]+)")


@dataclass
class LogData:
    sync: dict[int, int] = field(default_factory=dict)  # frame -> t_us
    hk: dict[int, list[dict[str, Any]]] = field(default_factory=dict)  # frame -> lines
    hk_times: list[int] = field(default_factory=list)
    orphans: dict[int, int] = field(default_factory=dict)
    sci_out: list[dict[str, Any]] = field(default_factory=list)
    plan_sci: int | None = None
    plan_cmds: int | None = None
    end: dict[str, Any] | None = None
    cmd: list[dict[str, Any]] = field(default_factory=list)  # BC CMD requests, in log order
    ack: list[dict[str, Any]] = field(default_factory=list)  # ACK lines, in log order
    req: list[dict[str, Any]] = field(default_factory=list)  # DUMP_LOG / TRACE requests
    log: list[dict[str, Any]] = field(default_factory=list)  # LOG parts, in log order
    log_req: list[dict[str, Any]] = field(default_factory=list)  # DUMP_LOG requests only
    trace: list[dict[str, Any]] = field(default_factory=list)  # TRACE replies
    drops: int | None = None  # HALO_EV drops n=


def _parse_int(text: str) -> int | None:
    try:
        return int(text, 10)
    except ValueError:
        return None





def parse_log(text: str) -> LogData:
    log = LogData()
    for line in text.splitlines():
        m = HALO_EV_RE.match(line)
        if m is None:
            continue
        t_us = int(m.group(1))
        kind = m.group(2)
        kv = {k: v for k, v in KV_RE.findall(m.group(3))}
        if kind == "sync" and _parse_int(kv.get("frame", "")) is not None:
            log.sync[int(kv["frame"])] = t_us
        elif kind == "hk" and _parse_int(kv.get("frame", "")) is not None:
            rec: dict[str, Any] = {"t_us": t_us, "kv": kv}
            for name in ("frame", "lat", "seq", "mt", "p", "tc", "backlog", "cmds"):
                v = _parse_int(kv.get(name, ""))
                if v is not None:
                    rec[name] = v
            if "chk" in kv:
                rec["chk"] = kv["chk"]
            if "pcrc" in kv:
                rec["pcrc"] = kv["pcrc"]
            log.hk.setdefault(rec["frame"], []).append(rec)
            log.hk_times.append(t_us)
        elif kind == "hk-orphan" and _parse_int(kv.get("frame", "")) is not None:
            log.orphans[int(kv["frame"])] = t_us
        elif kind == "plan" and _parse_int(kv.get("sci", "")) is not None:
            log.plan_sci = int(kv["sci"])
            if _parse_int(kv.get("cmds", "")) is not None:
                log.plan_cmds = int(kv["cmds"])
        elif kind == "cmd" and _parse_int(kv.get("id", "")) is not None:
            rec = {"t_us": t_us, "kv": kv, "id": int(kv["id"])}
            v = _parse_int(kv.get("op", ""))
            if v is not None:
                rec["op"] = v
            try:
                rec["arg"] = int(kv["arg"], 16)
            except (KeyError, ValueError):
                pass
            log.cmd.append(rec)
        elif kind == "ack" and _parse_int(kv.get("id", "")) is not None:
            # The line prefix t= is the ACK arrival at the BC; the trailing t_us= is the CMD's
            # send stamp (the BC's ack line carries both). Keep both: HK param_crc ordering
            # uses when the ACK arrived, the 50 ms latency uses the send stamp.
            rec = {"t_us": t_us, "kv": kv, "id": int(kv["id"])}
            for name in ("status", "t_us"):
                v = _parse_int(kv.get(name, ""))
                if v is not None:
                    if name == "t_us":
                        rec["cmd_t_us"] = v
                    else:
                        rec[name] = v
            for name in ("crc", "want"):
                if name in kv:
                    try:
                        rec[name] = int(kv[name], 16)
                    except ValueError:
                        pass
            log.ack.append(rec)
        elif kind == "req" and _parse_int(kv.get("op", "")) is not None:
            rec = {"t_us": t_us, "kv": kv, "op": int(kv["op"])}
            v = _parse_int(kv.get("t_us", ""))
            if v is not None:
                rec["req_t_us"] = v
            log.req.append(rec)
            if rec["op"] == halo_ref.OP_DUMP_LOG:
                log.log_req.append(rec)
        elif kind == "log" and _parse_int(kv.get("len", "")) is not None:
            rec = {"t_us": t_us, "kv": kv}
            for name in ("part", "last", "len"):
                v = _parse_int(kv.get(name, ""))
                if v is not None:
                    rec[name] = v
            try:
                rec["text"] = bytes.fromhex(kv["text"])
            except (KeyError, ValueError):
                pass
            log.log.append(rec)
        elif kind == "trace":
            rec = {"t_us": t_us, "kv": kv}
            v = _parse_int(kv.get("count", ""))
            if v is not None:
                rec["count"] = v
            # KV_RE stops at the first space: the event list is everything after " ev=".
            ev_m = re.search(r" ev=(.*)$", m.group(3))
            ev = ev_m.group(1) if ev_m is not None else ""
            events: list[dict[str, int]] = []
            bad = False
            for token in ev.split():
                if len(token) != 2 * halo_ref.TRACE_EVENT_LEN:
                    bad = True
                    break
                try:
                    e = halo_ref.trace_event_unpack(bytes.fromhex(token))
                except ValueError:
                    bad = True
                    break
                events.append({"t_us": e.t_us, "kind": e.kind, "thread": e.thread, "arg": e.arg})
            rec["events"] = events
            rec["ev_bad"] = bad
            log.trace.append(rec)
        elif kind == "drops":
            v = _parse_int(kv.get("n", ""))
            if v is not None:
                log.drops = v
        elif kind == "sci-out" and _parse_int(kv.get("block", "")) is not None:
            rec = {"t_us": t_us, "kv": kv}
            for name in ("block", "lat", "nbits", "bytes", "ok", "err"):
                v = _parse_int(kv.get(name, ""))
                if v is not None:
                    rec[name] = v
            log.sci_out.append(rec)
        elif kind == "end":
            log.end = {"t_us": t_us, "kv": kv}
            for name, value in kv.items():
                v = _parse_int(value)
                if v is not None:
                    log.end[name] = v
    return log


def _fmt_us(v: int) -> str:
    return f"{v / 1000.0:.1f}"


def _join(names: list[str], limit: int = MAX_LISTED) -> str:
    if len(names) <= limit:
        return ", ".join(names)
    return ", ".join(names[:limit]) + f" (and {len(names) - limit} more)"


def check_boot(log: LogData) -> tuple[bool, str]:
    if not log.hk_times:
        return False, "no HK line in the log"
    first_t = min(log.hk_times)
    first = min(log.hk.values(), key=lambda lines: lines[0]["t_us"])
    frame = min(first, key=lambda r: r["t_us"])["frame"]
    if first_t <= BOOT_LIMIT_US:
        return True, f"first HK (frame {frame}) at {_fmt_us(first_t)} ms"
    return False, f"first HK (frame {frame}) at {_fmt_us(first_t)} ms, after the 500.0 ms boot limit"


def _missed_frames(log: LogData, last_t_us: float) -> list[int]:
    """Frames from 50 to 990 whose SYNC went out before the BC stopped and got no HK."""
    missed: list[int] = []
    for frame in range(DEADLINE_FIRST_FRAME, DEADLINE_LAST_FRAME + 1):
        sent_us = log.sync.get(frame)
        if sent_us is None or sent_us > last_t_us:
            continue
        if frame not in log.hk:
            missed.append(frame)
    return missed


def check_deadline(log: LogData, level: int = 2) -> tuple[bool, str]:
    last_t = log.end["t_us"] if log.end else max(list(log.hk_times) + list(log.sync.values()) + [0])
    late: list[tuple[int, int, int]] = []
    for frame, lines in log.hk.items():
        if frame < DEADLINE_FIRST_FRAME or frame > DEADLINE_LAST_FRAME:
            continue
        for rec in lines:
            if rec.get("lat", 0) > DEADLINE_US:
                t_sync = rec["t_us"] - rec["lat"]
                late.append((frame, rec["lat"], t_sync))
    late.sort()
    missed = _missed_frames(log, last_t)
    twice = sorted(f for f, lines in log.hk.items() if len(lines) > 1)
    unasked = sorted(log.orphans)
    if not late and not missed and not twice and not unasked:
        if not any(DEADLINE_FIRST_FRAME <= f <= DEADLINE_LAST_FRAME for f in log.hk):
            return False, "no HK for frames 50-990 in the log"
        return True, f"frames {DEADLINE_FIRST_FRAME}-{DEADLINE_LAST_FRAME}: one HK each, none over 2.0 ms"
    parts: list[str] = []
    if late:
        names = []
        for f, lat, t_sync in late:
            ev_t, ev_label = nearest_plan_event(t_sync / 1_000_000.0, level)
            names.append(
                f"{f} at {t_sync / 1_000_000.0:.2f} s, {ev_label} at {ev_t:.2f} s, "
                f"by {_fmt_us(lat)} ms")
        parts.append(f"late HK, limit 2.0 ms: late frames {_join(names)}")
    if missed:
        parts.append("missing HK for frames " + _join([str(f) for f in missed]))
    if twice:
        parts.append("more than one HK for frames " + _join([str(f) for f in twice]))
    if unasked:
        parts.append("HK with a frame number the BC had not sent: " + _join([str(f) for f in unasked]))
    return False, "; ".join(parts)


def check_latency(log: LogData) -> tuple[bool, str]:
    lats = sorted(rec["lat"] for lines in log.hk.values() for rec in lines if "lat" in rec)
    if not lats:
        return False, "no HK latency in the log"
    n = len(lats)
    # Nearest-rank: the smallest latency with at least 99 % of the samples at or below it.
    p99 = lats[-(-99 * n // 100) - 1]
    max_lat = lats[-1]
    ok = p99 <= LATENCY_P99_US and max_lat <= LATENCY_MAX_US
    detail = f"n={n} p99={_fmt_us(p99)} ms max={_fmt_us(max_lat)} ms"
    if not ok:
        detail += " (limits p99 <= 1.4 ms, max <= 1.8 ms)"
    return ok, detail


def check_consistent(log: LogData) -> tuple[bool, str]:
    total = 0
    bad: list[str] = []
    for frame in sorted(log.hk):
        for rec in log.hk[frame]:
            total += 1
            if rec.get("chk") != "ok":
                bad.append(f"frame {frame} chk={rec.get('chk', 'missing')}")
    if total == 0:
        return False, "no HK line in the log"
    if bad:
        return False, f"{len(bad)}/{total} HK with a bad meteo_chk: {_join(bad)}"
    return True, f"{total}/{total} HK with a valid meteo_chk"


def check_meteo_fresh(log: LogData, ref: Any) -> tuple[bool, str]:
    total = 0
    stale: list[str] = []
    bad_value: list[str] = []
    missing_field = False
    for frame in sorted(log.hk):
        for rec in log.hk[frame]:
            total += 1
            need = ("lat", "mt", "p", "tc")
            absent = [name for name in need if name not in rec]
            if absent:
                missing_field = True
                stale.append(f"frame {frame} missing {'/'.join(absent)}")
                continue
            # Snapshot age at the SYNC: it was sent at t_us - lat, the snapshot was
            # computed at firmware uptime mt. Both clocks start at boot but run up to about
            # 110 ms apart under load, which FRESH_AGE_US and CLOCK_LEAD_US allow for.
            age = (rec["t_us"] - rec["lat"]) - rec["mt"] * 1000
            if age > FRESH_AGE_US:
                stale.append(f"frame {frame} age {_fmt_us(age)} ms (over 350 ms)")
                continue
            if age < -CLOCK_LEAD_US:
                stale.append(f"frame {frame} stamped {_fmt_us(-age)} ms after its SYNC")
                continue
            p = ref.pressure_pa(rec["mt"] / 1000.0)
            t_cdeg = (ref.temp_k(rec["mt"] / 1000.0) - ref.K0) * ref.CDEG
            p_off = abs(rec["p"] - p) > PRESSURE_TOL_PA
            t_off = abs(rec["tc"] - t_cdeg) > TEMP_TOL_CDEG
            if p_off or t_off:
                bad_value.append(f"frame {frame} p={rec['p']} (model {p:.0f}) tc={rec['tc']} (model {t_cdeg:.0f})")
    if total == 0:
        return False, "no HK line in the log"
    if missing_field:
        return False, "HK line lacks a field this check needs: " + "; ".join(stale)
    if stale or bad_value:
        parts: list[str] = []
        if stale:
            parts.append("stale snapshot: " + _join(stale))
        if bad_value:
            parts.append("more than 2 Pa or 2 cdeg from the model at its own time stamp: " + _join(bad_value))
        return False, "; ".join(parts)
    return True, f"{total}/{total} HK with a fresh snapshot that matches the model"


def check_science(log: LogData) -> tuple[bool, str]:
    if log.plan_sci is None:
        return False, "no plan line: the log does not say how many SCI blocks the plan has"
    planned = log.plan_sci
    raw_bits = halo_ref.BLOCK_SAMPLES * RAW_BITS_PER_SAMPLE
    by_block: dict[int, list[dict[str, Any]]] = {}
    for rec in log.sci_out:
        by_block.setdefault(rec["block"], []).append(rec)
    failures: list[str] = []
    good_blocks = 0
    for block in sorted(by_block):
        records = by_block[block]
        if len(records) != 1:
            failures.append(f"block {block} returned {len(records)} times")
            continue
        rec = records[0]
        problems: list[str] = []
        if rec.get("ok") != 1 or rec.get("err") != 0:
            problems.append(f"ok={rec.get('ok', 'missing')} err={rec.get('err', 'missing')}")
        if "lat" not in rec:
            problems.append("lat missing")
        elif rec["lat"] > SCI_LATENCY_US:
            problems.append(f"lat over 300 ms ({rec['lat']} us)")
        if rec.get("bytes") is None:
            problems.append("bytes missing")
        elif rec["bytes"] * 8 > SCI_SIZE_BOUND * raw_bits:
            pct = 100.0 * rec["bytes"] * 8 / raw_bits
            problems.append(f"bytes={rec['bytes']} ({pct:.1f} % of raw, over 60 %)")
        if problems:
            failures.append(f"block {block} " + ", ".join(problems))
        else:
            good_blocks += 1
    extra = [b for b in sorted(by_block) if b >= planned]
    failures.extend(f"block {b} not in the plan of {planned}" for b in extra)
    missing = [b for b in range(planned) if b not in by_block]
    if missing:
        failures.append("missing blocks " + _join([str(b) for b in missing]))
    if failures:
        return False, f"{good_blocks}/{planned} blocks ok; " + _join(failures)
    return True, f"{planned}/{planned} blocks ok, within the size and latency bounds"


def check_no_safe_mode(log: LogData) -> tuple[bool, str]:
    if not log.sync:
        return False, "no SYNC line in the log"
    # The BC counts missed HK from the first HK on, and from 0.5 s, the boot limit, at the
    # latest: an FC that is still booting has not missed anything.
    armed = min([BOOT_LIMIT_US] + [rec["t_us"] - rec.get("lat", 0)
                                   for lines in log.hk.values() for rec in lines])
    frames = sorted(f for f, t in log.sync.items() if t >= armed)
    if not frames:
        return False, "no SYNC after 0.5 s in the log"
    missed: list[int] = []
    run: list[int] = []
    for frame in frames:
        if frame in log.hk:
            run = []
        else:
            run.append(frame)
            if len(run) == 3:
                missed.append(run[0])
    if missed:
        return False, "3 missed HK in a row, from frame " + _join([str(f) for f in missed])
    return True, f"frames {frames[0]}-{frames[-1]}, never 3 missed HK in a row"


def _cmd_lines(log: LogData) -> list[dict[str, Any]]:
    """Every CMD the BC sent: the command script, the single commands, the CAL commands and the DUMP_LOG/TRACE requests."""
    return list(log.cmd)


def _signed32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


class _TableModel:
    """The CRCs the parameter and calibration tables may have, from the commands the BC sent.

    `cmds` is in send order. The parameter table after `done` commands is exact. The meteo task
    builds a CAL's table after its ACK, so for 250 ms after the ACK the table may be the one
    before that CAL or the new one; later than that the new one is required. A CAL that was
    sent but whose ACK has not arrived may also be in the table already. The calibration table
    is all zero before the first CAL.
    """

    def __init__(self, cmds: list[dict[str, Any]], ack_by_id: dict[int, list[dict[str, Any]]]):
        table = halo_ref.params_init()
        self.params_prefix: list[list[int]] = [table.copy()]
        self.cals: list[tuple[int, int, int, int | None]] = []  # index, id, correction, ACK time
        for i, rec in enumerate(cmds):
            if rec.get("op") == halo_ref.OP_PARAM_SET and "arg" in rec:
                halo_ref.params_set(table, rec["arg"])
            self.params_prefix.append(table.copy())
            if rec.get("op") == halo_ref.OP_CAL:
                acks = [a["t_us"] for a in ack_by_id.get(rec["id"], [])]
                self.cals.append((i, rec["id"], _signed32(rec.get("arg", 0)),
                                  min(acks) if acks else None))
        self._cal_tables: dict[int | None, list[int]] = {None: halo_ref.cal_init()}
        self._crc_cache: dict[tuple[int, int | None], int] = {}

    def _crc(self, done: int, correction: int | None) -> int:
        key = (done, correction)
        if key not in self._crc_cache:
            if correction not in self._cal_tables:
                self._cal_tables[correction] = halo_ref.cal_table(correction)
            self._crc_cache[key] = halo_ref.params_crc(self.params_prefix[done],
                                                       self._cal_tables[correction])
        return self._crc_cache[key]

    def valid(self, lo: int, hi: int, t_us: int) -> tuple[set[int], int, str]:
        """CRCs of a frame built at t_us or later with lo..hi commands executed, the one to name
        in a failure (every command done, only the required CAL) and what that CAL is."""
        corrections: list[int | None] = [None]
        name = ""
        for index, cid, correction, ack_t in self.cals:
            if index >= hi:
                break
            if ack_t is not None and t_us - ack_t > CAL_GRACE_US:
                corrections = [correction]  # required: nothing older is valid any more
                name = f" after CAL id {cid} (correction {correction} Pa)"
            else:
                corrections.append(correction)
        crcs = {self._crc(k, c) for k in range(lo, hi + 1) for c in corrections}
        return crcs, self._crc(hi, corrections[0]), name


def _expected_status(cmd: dict[str, Any]) -> int:
    """0 ok, 1 for an op halo.h does not define, 2 for a PARAM_SET index over 63."""
    op = cmd.get("op", 0)
    if op == halo_ref.OP_PARAM_SET:
        return 2 if cmd.get("arg", 0) >> 24 >= halo_ref.PARAMS_COUNT else 0
    return 0 if op in KNOWN_OPS else 1


def check_uplink(log: LogData) -> tuple[bool, str]:
    cmds = _cmd_lines(log)
    if not cmds and not log.ack:
        return False, "no CMD/ACK line in the log"
    problems: list[str] = []
    ids = [rec["id"] for rec in cmds]
    if len(set(ids)) != len(ids):
        problems.append("duplicate CMD ids in the log")
    # "in order" is the order the BC sent the CMDs (the CAL windows interleave the numbered ids).
    sent_order = [rec["id"] for rec in sorted(cmds, key=lambda r: r.get("t_us", 0))]
    if ids != sent_order:
        problems.append("CMD ids out of order in the log")
    acked_by_id: dict[int, list[dict[str, Any]]] = {}
    for rec in log.ack:
        acked_by_id.setdefault(rec["id"], []).append(rec)
    missing = [cid for cid in ids if cid not in acked_by_id]
    twice = [cid for cid in ids if len(acked_by_id.get(cid, [])) > 1]
    extra = sorted(aid for aid in acked_by_id if aid not in set(ids))
    if missing:
        problems.append("missing ACK for " + _join([f"id {cid}" for cid in missing]))
    if twice:
        problems.append("more than one ACK for " + _join([f"id {cid}" for cid in twice]))
    if extra:
        problems.append("ACK for unknown " + _join([f"id {aid}" for aid in extra]))
    ordered_cmds = sorted(cmds, key=lambda r: r.get("t_us", 0))
    pos_of = {c["id"]: i for i, c in enumerate(ordered_cmds)}
    first_acks = sorted((lines[0] for cid, lines in acked_by_id.items() if cid in pos_of),
                        key=lambda r: r["t_us"])
    positions = [pos_of[rec["id"]] for rec in first_acks]
    if positions != sorted(positions):
        problems.append("ACKs out of order")
    late: list[str] = []
    wrong_crc: list[str] = []
    bad_status: list[str] = []
    model = _TableModel(ordered_cmds, acked_by_id)
    for rec in first_acks:
        cid = rec["id"]
        cmd = ordered_cmds[pos_of[cid]]
        # The ACK leaves after its command has run and before the next one runs, so it carries
        # the parameter table after exactly the commands up to its own.
        done = pos_of[cid] + 1
        wants, want, _ = model.valid(done, done, cmd["t_us"])
        if rec.get("crc") not in wants:
            wrong_crc.append(f"id {cid} crc={rec.get('crc', 0):04x} want={want:04x}")
        lat = rec["t_us"] - cmd["t_us"]
        if lat > ACK_LATENCY_US or lat < 0:
            late.append(f"id {cid} {_fmt_us(lat)} ms")
        expected = _expected_status(cmd)
        if rec.get("status") != expected:
            bad_status.append(f"id {cid} (op {cmd.get('op')}, arg 0x{cmd.get('arg', 0):08X}) "
                              f"status {rec.get('status')}, expected {expected}")
    if late:
        problems.append("ACK over 50 ms: " + _join(late))
    if bad_status:
        problems.append("wrong status: " + _join(bad_status))
    if wrong_crc:
        problems.append("ACK param_crc mismatch: " + _join(wrong_crc))
    # An HK is built between its SYNC and its arrival at the BC. A command is certainly done
    # when its ACK arrived before the SYNC, and certainly not when it was sent after the HK
    # arrived; anything between may or may not be in the HK's param_crc and cmd_count.
    hk_wrong: list[str] = []
    count_wrong: list[str] = []
    ack_times = [rec["t_us"] for rec in first_acks]
    sent_times = [c.get("t_us", 0) for c in ordered_cmds]
    for frame in sorted(log.hk):
        for rec in log.hk[frame]:
            t_sync = rec["t_us"] - rec.get("lat", 0)
            lo = bisect.bisect_right(ack_times, t_sync)
            hi = max(lo, bisect.bisect_right(sent_times, rec["t_us"]))
            try:
                got_hk = int(rec["pcrc"], 16)
            except (KeyError, ValueError):
                got_hk = -1
            wants, want, after = model.valid(lo, hi, t_sync)
            if got_hk not in wants:
                hk_wrong.append(f"HK {frame}: param_crc 0x{max(got_hk, 0):04X}, "
                                f"expected 0x{want:04X}{after}")
            if not lo <= rec.get("cmds", -1) <= hi:
                count = f"{lo}" if lo == hi else f"{lo} to {hi}"
                count_wrong.append(f"HK {frame}: cmd_count {rec.get('cmds')}, expected {count}")
    if hk_wrong:
        problems.append("HK param_crc mismatch: " + _join(hk_wrong))
    if count_wrong:
        problems.append("HK cmd_count mismatch: " + _join(count_wrong))
    planned = log.plan_cmds
    if planned is not None and len([c for c in cmds if c["id"] <= planned]) != planned:
        problems.append(f"{planned} numbered CMD planned, not all in the log")
    if problems:
        return False, f"{len(cmds)} CMD, {len(log.ack)} ACK; " + _join(problems)
    return True, f"{len(cmds)} CMD acked once, in order, within 50 ms; status, param_crc and cmd_count match"


def _commands_not_in_dump(log: LogData, req_t: int, text: bytes) -> list[int]:
    """Ids of the commands a dump should hold and does not.

    The logbook has one character per record, oldest first. The record of a command is
    16 + 8 (op mod 8) + (id mod 8); formatting adds 0, 3 or 6 and takes the sum mod 64 as an
    index into LOG_ALPHABET (firmware/src/logbook.c, halo.h). Other records sit between them.
    """
    values = [LOG_ALPHABET.find(bytes([c])) for c in text]
    acked = {a["id"]: a["t_us"] for a in reversed(log.ack)}
    pos = 0
    lost: list[int] = []
    for cmd in sorted(log.cmd, key=lambda r: r["t_us"]):
        if acked.get(cmd["id"], req_t) > req_t - LOG_SETTLE_US:
            continue
        code = 16 + 8 * (cmd.get("op", 0) % 8) + cmd["id"] % 8
        wanted = {(code + tag) % 64 for tag in LOG_TAGS}
        found = next((i for i in range(pos, len(values)) if values[i] in wanted), None)
        if found is None:
            lost.append(cmd["id"])
        else:
            pos = found + 1
    return lost


def check_dump_log(log: LogData) -> tuple[bool, str]:
    requests = log.log_req
    if not requests and not log.log:
        return False, "no DUMP_LOG line in the log"
    problems: list[str] = []
    logs = sorted(log.log, key=lambda r: r["t_us"])
    req_times = sorted(r.get("req_t_us", r["t_us"]) for r in requests)
    # Each LOG part belongs to the last DUMP_LOG request sent before it.
    by_req: dict[int, list[dict[str, Any]]] = {t: [] for t in req_times}
    for part in logs:
        owner = [t for t in req_times if t <= part["t_us"]]
        if owner:
            by_req[owner[-1]].append(part)
        else:
            problems.append(f"LOG part={part.get('part')} at {_fmt_us(part['t_us'])} ms before any DUMP_LOG")
    for req_t in req_times:
        parts = by_req[req_t]
        name = f"DUMP_LOG at {_fmt_us(req_t)} ms"
        if not parts:
            problems.append(f"{name}: no LOG part")
            continue
        part_nums = [p.get("part") for p in parts]
        if part_nums != list(range(len(parts))):
            problems.append(f"{name}: parts {part_nums} not contiguous from 0")
        if len(parts) > LOG_PARTS_MAX:
            problems.append(f"{name}: {len(parts)} parts (at most {LOG_PARTS_MAX})")
        oversized = [p.get("part") for p in parts
                     if p.get("len") is not None and p["len"] > LOG_TEXT_MAX]
        if oversized:
            problems.append(f"{name}: part over 200 bytes: {oversized}")
        if parts[-1].get("last") != 1:
            problems.append(f"{name}: last flag not set on the final part")
        if any(p.get("last") == 1 for p in parts[:-1]):
            problems.append(f"{name}: last flag set before the final part")
        lost = _commands_not_in_dump(log, req_t, b"".join(p.get("text", b"") for p in parts))
        if lost:
            problems.append(f"{name}: commands acked before the request are not in the log text, "
                            f"in order: {_join([f'id {cid}' for cid in lost], 3)}")
        lat = parts[-1]["t_us"] - req_t
        if lat > DUMP_LOG_LATENCY_US:
            problems.append(f"{name}: last part after {_fmt_us(lat)} ms (limit 1.0 s)")
        # HK continues: the SYNC frames of the next 50 ms after the request all get their HK.
        later_frames = [f for f, t in log.sync.items() if req_t < t <= req_t + 50_000]
        no_hk = sorted(f for f in later_frames if f not in log.hk)
        if not later_frames:
            problems.append(f"{name}: no SYNC after the request")
        elif no_hk:
            problems.append(f"{name}: HK missing for frames {_join([str(f) for f in no_hk])}")
    if not log.hk:
        problems.append("no HK line in the log")
    if problems:
        return False, f"{len(requests)} DUMP_LOG request(s); " + _join(problems)
    return True, f"{len(requests)} DUMP_LOG request(s), all parts 0..last within 1.0 s with every command, HK continues"


def check_trace(log: LogData) -> tuple[bool, str]:
    if not log.trace:
        return False, "no TRACE line in the log"
    problems: list[str] = []
    requests = sum(1 for rec in log.cmd if rec.get("op") == halo_ref.OP_TRACE)
    if len(log.trace) != requests:
        problems.append(f"{len(log.trace)} TRACE replies for {requests} TRACE requests")
    for rec in log.trace:
        count = rec.get("count")
        events = rec.get("events", [])
        if rec.get("ev_bad"):
            problems.append(f"unreadable event in reply at {_fmt_us(rec['t_us'])} ms")
            continue
        if count != TRACE_EVENTS or len(events) != TRACE_EVENTS:
            problems.append(f"count={count} events={len(events)}, want {TRACE_EVENTS}")
            continue
        last_t: int | None = None
        bad_kind: list[int] = []
        bad_thread: list[int] = []
        for i, e in enumerate(events):
            if e["kind"] not in TRACE_KINDS:
                bad_kind.append(e["kind"])
            if e["thread"] not in TRACE_THREADS:
                bad_thread.append(e["thread"])
            if last_t is not None and e["t_us"] < last_t:
                problems.append(f"event {i} t_us {e['t_us']} before {last_t}")
                break
            last_t = e["t_us"]
        age = rec["t_us"] - events[-1]["t_us"]
        if not -CLOCK_LEAD_US <= age <= TRACE_AGE_US:
            problems.append(f"newest event is {_fmt_us(age)} ms older than the reply "
                            "(accepted: -100 to 250 ms)")
        if bad_kind:
            problems.append("unknown kind(s): " + ", ".join(str(k) for k in sorted(set(bad_kind))))
        if bad_thread:
            problems.append("unknown thread id(s): " + ", ".join(str(t) for t in sorted(set(bad_thread))))
        depth = 0
        unpaired: list[int] = []
        for i, e in enumerate(events):
            if e["kind"] == halo_ref.KIND_ISR_ENTER:
                depth += 1
            elif e["kind"] == halo_ref.KIND_ISR_EXIT:
                depth -= 1
                if depth < 0:
                    unpaired.append(i)
                    depth = 0
        if unpaired:
            problems.append("ISR exit without enter at event(s) " + _join([str(i) for i in unpaired]))
        if depth != 0:
            problems.append(f"{depth} ISR enter(s) without exit")
    if problems:
        return False, "; ".join(problems)
    return True, f"{len(log.trace)} reply(s) of {TRACE_EVENTS} recent events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired"


def void_reason(text: str, *, renode_exit: int = 0) -> str | None:
    """Why this evidence cannot judge the firmware, or None when it can.

    The BC sends every SYNC and prints an end line with its own loss counters, whatever the FC
    does. A log without them, or with lost lines, is a fault of the bench. The exceptions are
    the two the FC can cause: a simulation stopped at the wall-clock limit (exit 124), and lines
    lost because the FC sent far more frames than the plan asks for. Both are judged as they are.
    """
    if renode_exit == 124:
        return None
    if renode_exit != 0:
        return f"Renode stopped with exit code {renode_exit}"
    if not text.strip():
        return "no evidence log from the bus controller"
    log = parse_log(text)
    if log.plan_sci is None:
        return "the bus controller's log has no plan line"
    if log.end is None:
        return "the bus controller's log has no end line"
    received = (sum(len(lines) for lines in log.hk.values()) + len(log.orphans) + len(log.ack)
                + len(log.log) + len(log.trace) + len(log.sci_out))
    asked = len(log.sync) + len(log.cmd) + LOG_PARTS_MAX * len(log.log_req) + log.plan_sci
    if received > 2 * asked:
        return None
    if log.drops is None:
        return "the bus controller's log has no drops line"
    if log.drops > 0:
        return f"the bus controller lost {log.drops} evidence line(s)"
    if log.end.get("frames", 0) != len(log.sync):
        return f"{log.end.get('frames', 0)} SYNC sent but {len(log.sync)} in the log"
    if any("text" not in rec for rec in log.log):
        return "a LOG line without its text"
    return None


def run_checks(text: str, level: int = 2) -> list[tuple[str, bool, str]]:
    """Return (id, passed, detail) for every section 7 check the log can answer.

    `level` is the scenario level of the run (1 or 2). A check the level does not plan is
    reported as PASS with "not in plan (level 1)", never FAIL.
    """
    log = parse_log(text)
    out: list[tuple[str, bool, str]] = []
    unplanned = {"dump-log"} if level == 1 else set()
    for cid, _, _, _ in CHECKS:
        if cid in unplanned:
            ok, detail = True, f"not in plan (level {level})"
        elif cid == "boot":
            ok, detail = check_boot(log)
        elif cid == "hk-deadline":
            ok, detail = check_deadline(log, level)
        elif cid == "hk-latency":
            ok, detail = check_latency(log)
        elif cid == "hk-consistent":
            ok, detail = check_consistent(log)
        elif cid == "meteo-fresh":
            ok, detail = check_meteo_fresh(log, halo_ref)
        elif cid == "science":
            ok, detail = check_science(log)
        elif cid == "uplink":
            ok, detail = check_uplink(log)
        elif cid == "dump-log":
            ok, detail = check_dump_log(log)
        elif cid == "trace":
            ok, detail = check_trace(log)
        else:
            ok, detail = check_no_safe_mode(log)
        out.append((cid, ok, detail))
    order = {cid: i for i, (cid, _, _, _) in enumerate(CHECKS)}
    order.update({"uplink": 7, "dump-log": 8, "trace": 11})
    out.sort(key=lambda item: order[item[0]])
    return out


def write_results(path: Path, checks: list[tuple[str, bool, str]], void: str | None = None) -> int:
    sys.path.insert(0, "/opt/labkit")
    from labkit import Results

    results = Results(SCENARIO_ID, SCENARIO_TITLE)
    results.build(True)
    titles = {cid: (weight, group, title) for cid, weight, group, title in CHECKS}
    for cid, ok, detail in checks:
        weight, group, title = titles[cid]
        results.check(cid, title, None if void else ok, weight=weight, group=group, detail=detail)
    if void:
        results.infrastructure_error(void)
    path.parent.mkdir(parents=True, exist_ok=True)
    return results.write(path.parent)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path, help="bus-controller evidence log")
    ap.add_argument("--results", type=Path, help="write a labkit results.json (in this directory)")
    ap.add_argument("--level", type=int, choices=(1, 2), default=2, help="scenario level (default 2)")
    ap.add_argument("--renode-exit", type=int, default=0, help="exit code of the simulation")
    args = ap.parse_args()
    text = args.log.read_text(encoding="utf-8", errors="replace")
    checks = run_checks(text, args.level)
    for cid, ok, detail in checks:
        print(f"{cid}: {'PASS' if ok else 'FAIL'} {detail}")
    void = void_reason(text, renode_exit=args.renode_exit)
    if void:
        print(f"VOID: {void}")
    if args.results is not None:
        return write_results(args.results, checks, void)
    return EXIT_VOID if void else 0


if __name__ == "__main__":
    raise SystemExit(main())