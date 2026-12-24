#!/usr/bin/env python3
"""HALO validator: the SCENARIO.md section 7 checks that the BC log already carries.

Reads a bus-controller evidence log and prints one line per check, `<id>: PASS|FAIL <detail>`,
to stdout. With --results the same checks are written to a labkit results.json.

    halo_check.py /tmp/halo/out/bc-evidence.log [--results /workspace/output/results.json]

Only `HALO_EV` lines are used: `sync`, `hk`, `sci-out`, `cmd`, `ack`, `req`, `log` and `trace`
for the checks, and `end` / `drops` for the summary.
"""

from __future__ import annotations

import argparse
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
DEADLINE_LAST_FRAME = 999
LATENCY_P99_US = 1000
LATENCY_MAX_US = 1800
FRESH_AGE_US = 250_000
SCI_LATENCY_US = 300_000
SCI_SIZE_BOUND = 0.60
RAW_BITS_PER_SAMPLE = 16
ACK_LATENCY_US = 50_000
CAL_GRACE_US = 250_000  # a CAL's new table is due by 250 ms after its ACK
DUMP_LOG_LATENCY_US = 1_000_000
TRACE_EVENTS = 64
TRACE_KINDS = range(1, 9)  # 1..8: switch-in, switch-out, ISR enter/exit, lock wait/take/give, mark
TRACE_THREADS = range(halo_ref.TID_COUNT)  # table in include/halo.h, mirrored in halo_ref.py
LOG_TEXT_MAX = halo_ref.LOG_TEXT_MAX  # 200 text bytes per LOG part
LOG_PARTS_MAX = 5  # the FC sends at most 5 parts per DUMP_LOG

# (id, weight, group, title) in section 7 order, build aside.
CHECKS = [
    ("boot", 2, "functional", "First HK by 0.5 s"),
    ("hk-deadline", 25, "timing", "Every SYNC from frame 50 gets its HK within 2.0 ms"),
    ("hk-latency", 10, "timing", "HK latency p99 <= 1.0 ms and max <= 1.8 ms"),
    ("hk-consistent", 10, "functional", "meteo_chk valid in every HK"),
    ("meteo-fresh", 8, "functional", "Meteo snapshot fresh and within 0.5 % of the model"),
    ("science", 15, "functional", "Every science block returned, decoded, sized and in time"),
    ("uplink", 10, "functional", "Every CMD acked once, in order, within 50 ms; param_crc matches"),
    ("dump-log", 8, "functional", "Each DUMP_LOG returns all parts, last flag, within 1.0 s"),
    ("no-safe-mode", 10, "safety", "The BC never saw 3 missed HK in a row"),
    ("trace", 2, "functional", "The TRACE reply has 64 well-formed events"),
]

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
    """Frames from 50 to 999 whose SYNC went out before the BC stopped and got no HK."""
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
    if not late and not missed:
        if not any(DEADLINE_FIRST_FRAME <= f <= DEADLINE_LAST_FRAME for f in log.hk):
            return False, "no HK for frames 50-999 in the log"
        return True, f"frames {DEADLINE_FIRST_FRAME}-{DEADLINE_LAST_FRAME}: no HK over 2.0 ms"
    parts: list[str] = []
    if late:
        names = []
        for f, lat, t_sync in late:
            ev_t, ev_label = nearest_plan_event(t_sync / 1_000_000.0, level)
            names.append(
                f"{f} at {t_sync / 1_000_000.0:.2f} s, {ev_label} at {ev_t:.2f} s, "
                f"by {_fmt_us(lat)} ms")
        parts.append(f"late frames {_join(names)}")
    if missed:
        parts.append("missing HK for frames " + _join([str(f) for f in missed]))
    return False, "late HK, limit 2.0 ms: " + "; ".join(parts)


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
        detail += " (limits p99 <= 1.0 ms, max <= 1.8 ms)"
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
            # computed at firmware uptime mt (both clocks start at boot).
            age = (rec["t_us"] - rec["lat"]) - rec["mt"] * 1000
            if age > FRESH_AGE_US:
                stale.append(f"frame {frame} age {age} us (over 250000)")
                continue
            p = ref.pressure_pa(rec["mt"] / 1000.0)
            t_cdeg = (ref.temp_k(rec["mt"] / 1000.0) - ref.K0) * ref.CDEG
            p_off = abs(rec["p"] - p) > ref.PRESSURE_TOL * p
            t_off = abs(rec["tc"] - t_cdeg) > ref.TEMP_TOL_CDEG
            if p_off or t_off:
                bad_value.append(f"frame {frame} p={rec['p']} tc={rec['tc']}")
    if total == 0:
        return False, "no HK line in the log"
    if missing_field:
        return False, "HK line lacks a field this check needs: " + "; ".join(stale)
    if stale or bad_value:
        parts: list[str] = []
        if stale:
            parts.append("stale snapshot: " + _join(stale))
        if bad_value:
            parts.append("outside the 0.5 % model: " + _join(bad_value))
        return False, "; ".join(parts)
    return True, f"{total}/{total} HK with a fresh snapshot within 0.5 % of the model"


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
    frames = sorted(set(log.sync) | set(log.hk) | set(log.orphans))
    if not frames:
        return False, "no SYNC or HK line in the log"
    missed: list[int] = []
    run: list[int] = []
    for frame in range(min(frames), max(frames) + 1):
        if frame in log.hk:
            run = []
        else:
            run.append(frame)
            if len(run) >= 3:
                missed.append(run[0])
    if missed:
        return False, "3 missed HK in a row at frames " + _join([str(f) for f in missed])
    return True, f"frames {min(frames)}-{max(frames)}, never 3 missed HK in a row"


def _cmd_lines(log: LogData) -> list[dict[str, Any]]:
    """Every CMD the BC sent: the command script, the single commands, the CAL commands and the DUMP_LOG/TRACE requests."""
    return list(log.cmd)


def _signed32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


class _TableModel:
    """The BC's parameter and calibration tables after any prefix of the CMD lines.

    param_crc covers the parameter table followed by the calibration table. A CAL builds its
    table from the signed correction in arg; the calibration becomes due at the next 100 ms
    meteo tick after the CAL's ACK, so an ACK may carry the old or the new table and an HK up
    to 250 ms after the CAL's ACK may carry either. After 250 ms the latest acked CAL (or a
    newer recent one) is required. The calibration table is all zero before the first CAL.
    """

    def __init__(self, cmds: list[dict[str, Any]], ack_by_id: dict[int, list[dict[str, Any]]]):
        self.cmds = cmds
        self.params_prefix: list[list[int]] = []
        self.cal_info: dict[int, tuple[int, int | None]] = {}
        table = halo_ref.params_init()
        self.params_prefix.append(table.copy())
        for rec in cmds:
            op = rec.get("op")
            if op == halo_ref.OP_PARAM_SET and "arg" in rec:
                halo_ref.params_set(table, rec["arg"])
            self.params_prefix.append(table.copy())
            if op == halo_ref.OP_CAL:
                correction = _signed32(rec.get("arg", 0))
                ack_times = [
                    a["t_us"] for a in ack_by_id.get(rec["id"], []) if "t_us" in a
                ]
                self.cal_info[rec["id"]] = (correction, min(ack_times) if ack_times else None)
        self._cal_tables: dict[int, list[int]] = {}
        self._crc_cache: dict[tuple[int, int | None], int] = {}

    def _crc(self, prefix: int, correction: int | None) -> int:
        key = (prefix, correction)
        if key not in self._crc_cache:
            if correction is None:
                cal = halo_ref.cal_init()
            else:
                if correction not in self._cal_tables:
                    self._cal_tables[correction] = halo_ref.cal_table(correction)
                cal = self._cal_tables[correction]
            self._crc_cache[key] = halo_ref.params_crc(self.params_prefix[prefix], cal)
        return self._crc_cache[key]

    def valid_for(
        self, prefix: int, t_us: int
    ) -> tuple[set[int], int, tuple[int, int, int, int] | None]:
        """Valid CRCs, preferred expected CRC and its CAL info ((index, id, correction, ack_t))."""
        prefix = min(prefix, len(self.cmds))
        events: list[tuple[int, int, int, int]] = []
        for j in range(prefix):
            rec = self.cmds[j]
            if rec.get("op") != halo_ref.OP_CAL:
                continue
            info = self.cal_info.get(rec["id"])
            if info is None or info[1] is None or info[1] > t_us:
                continue
            events.append((j, rec["id"], info[0], info[1]))
        if not events:
            crc = self._crc(prefix, None)
            return {crc}, crc, None
        recent = [e for e in events if t_us - e[3] <= CAL_GRACE_US]
        old = [e for e in events if t_us - e[3] > CAL_GRACE_US]
        prior = old[-1] if old else None
        infos: list[tuple[int, int, int, int] | None] = [prior]
        for e in recent:
            if e not in infos:
                infos.append(e)
        crcs = {self._crc(prefix, None if info is None else info[2]) for info in infos}
        if prior is not None:
            pref_info = prior
        elif recent:
            pref_info = recent[-1]
        else:
            pref_info = None
        pref_crc = self._crc(prefix, None if pref_info is None else pref_info[2])
        return crcs, pref_crc, pref_info

    def valid_for_ack(self, prefix: int) -> tuple[set[int], int]:
        """An ACK may carry the calibration table of any CAL acked so far, or the zero table.

        The 250 ms deadline is a property of HK frames; an ACK only has to carry the parameter
        table after the command it answers and a calibration table the FC could have built from a
        CAL acknowledged up to that point (for a CAL's own ACK, before or after its calibration).
        """
        corrections: list[int | None] = [None]
        for j in range(min(prefix, len(self.cmds))):
            rec = self.cmds[j]
            if rec.get("op") == halo_ref.OP_CAL:
                info = self.cal_info.get(rec["id"])
                if info is not None and info[0] not in corrections:
                    if info[0] != 0:
                        corrections.append(info[0])
                    else:
                        corrections.append(0)
        crcs = {self._crc(prefix, corr) for corr in corrections}
        pref_corr = corrections[-1]
        return crcs, self._crc(prefix, pref_corr)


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
    extra = sorted(aid for aid in acked_by_id if aid not in set(ids))
    if missing:
        problems.append("missing ACK for " + _join([f"id {cid}" for cid in missing]))
    if extra:
        problems.append("ACK for unknown " + _join([f"id {aid}" for aid in extra]))
    cmd_by_id = {rec["id"]: rec for rec in cmds}
    ack_order = [rec["id"] for rec in sorted(log.ack, key=lambda r: r["t_us"]) if rec["id"] in cmd_by_id]
    expected_order = [cid for cid in sent_order if cid in acked_by_id]
    if ack_order != expected_order:
        problems.append("ACKs out of order")
    late: list[str] = []
    wrong_crc: list[str] = []
    bad_status: list[str] = []
    # Walk the ACKs in send order: the ACK for a CMD must carry the table CRC after all the CMDs
    # acked before it (spec section 3: the ACK carries the CRC after execution).
    ordered_cmds = [cmd_by_id[cid] for cid in sent_order if cid in cmd_by_id]
    pos_of = {c["id"]: i for i, c in enumerate(ordered_cmds)}
    model = _TableModel(ordered_cmds, acked_by_id)
    for rec in sorted(log.ack, key=lambda r: r["t_us"]):
        cid = rec["id"]
        cmd = cmd_by_id.get(cid)
        got = rec.get("crc")
        sent_at = rec.get("t_us")
        if cmd is not None:
            # The BC's tables after the commands acked up to and including this ACK, rebuilt
            # from the CMD lines' PARAM_SET and CAL arguments. A CAL's ACK may carry the
            # calibration table before or after its own update.
            wants, want = model.valid_for_ack(pos_of[cid] + 1)
            if got is not None and got not in wants:
                wrong_crc.append(f"id {cid} crc={got:04x} want={want:04x}")
        if cmd is not None and sent_at is not None and "t_us" in cmd:
            lat = sent_at - cmd["t_us"]
            if lat > ACK_LATENCY_US or lat < 0:
                late.append(f"id {cid} {_fmt_us(lat)} ms")
        if cmd is not None and "status" in rec and cmd.get("op", 0) in (0, 1, 2, 3, 4):
            if rec["status"] != 0:
                bad_status.append(f"id {cid} status={rec['status']}")
    if late:
        problems.append("ACK over 50 ms: " + _join(late))
    if bad_status:
        problems.append("bad status: " + _join(bad_status))
    if wrong_crc:
        problems.append("param_crc mismatch: " + _join(wrong_crc))
    # Every HK's param_crc must equal the BC's table after the commands acked up to that HK:
     # the ACKs that reached the BC no later than the HK itself.
    hk_wrong: list[str] = []
    ack_pairs = sorted((rec["t_us"], rec["id"]) for rec in log.ack if "t_us" in rec)
    for frame in sorted(log.hk):
        for rec in log.hk[frame]:
            pcrc = rec.get("pcrc")
            if pcrc is None:
                continue
            try:
                got_hk = int(pcrc, 16)
            except ValueError:
                continue
            # The HK was built between the SYNC and the HK's arrival at the BC: a command whose
            # ACK lands in that window may or may not be in the HK's table yet. Accept any
            # table between the two: the commands acked before the SYNC up to those acked
            # before the HK arrived.
            t_sync = rec["t_us"] - rec.get("lat", 0)
            k_lo = sum(1 for at, _ in ack_pairs if at <= t_sync)
            k_hi = sum(1 for at, _ in ack_pairs if at <= rec["t_us"])
            wants: set[int] = set()
            pref = 0
            pref_info: tuple[int, int, int, int] | None = None
            for k in range(k_lo, k_hi + 1):
                for t_us in (t_sync, rec["t_us"]):
                    crcs, pref_crc, cal_info = model.valid_for(k, t_us)
                    wants |= crcs
                    if (k, t_us) == (k_hi, rec["t_us"]):
                        pref = pref_crc
                        pref_info = cal_info
            # ACKs for unknown ids do not move the table; clamp on the ordered command list.
            if got_hk not in wants:
                after = ""
                if pref_info is not None:
                    _, cal_id, correction, _ = pref_info
                    after = f" after CAL id {cal_id} (correction {correction} Pa)"
                hk_wrong.append(
                    f"HK {frame}: param_crc 0x{got_hk:04X}, expected 0x{pref:04X}{after}"
                )
    if hk_wrong:
        problems.append("HK param_crc mismatch: " + _join(hk_wrong))
    planned = log.plan_cmds
    if planned is not None and len([c for c in cmds if c["id"] <= planned]) != planned:
        problems.append(f"{planned} numbered CMD planned, not all in the log")
    if problems:
        return False, f"{len(cmds)} CMD, {len(log.ack)} ACK; " + _join(problems)
    return True, f"{len(cmds)} CMD acked once, in order, within 50 ms, param_crc matches"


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
    return True, f"{len(requests)} DUMP_LOG request(s), all parts 0..last within 1.0 s, HK continues"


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
    return True, f"{len(log.trace)} reply(s) of {TRACE_EVENTS} events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired"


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


def write_results(path: Path, checks: list[tuple[str, bool, str]]) -> int:
    sys.path.insert(0, "/opt/labkit")
    from labkit import Results

    results = Results(SCENARIO_ID, SCENARIO_TITLE)
    results.build(True)
    titles = {cid: (weight, group, title) for cid, weight, group, title in CHECKS}
    for cid, ok, detail in checks:
        weight, group, title = titles[cid]
        results.check(cid, title, ok, weight=weight, group=group, detail=detail)
    path.parent.mkdir(parents=True, exist_ok=True)
    return results.write(path.parent)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path, help="bus-controller evidence log")
    ap.add_argument("--results", type=Path, help="write a labkit results.json (in this directory)")
    ap.add_argument("--level", type=int, choices=(1, 2), default=2, help="scenario level (default 2)")
    args = ap.parse_args()
    text = args.log.read_text(encoding="utf-8", errors="replace")
    checks = run_checks(text, args.level)
    for cid, ok, detail in checks:
        print(f"{cid}: {'PASS' if ok else 'FAIL'} {detail}")
    if args.results is not None:
        return write_results(args.results, checks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())