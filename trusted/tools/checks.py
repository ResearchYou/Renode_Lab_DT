"""The TideMark run checks of SPEC section 5 (except build, host-tests, run-completes).

Every check takes the parsed tm24.log, the UART lines with their trusted times, the plan and
the level.  A check returns a Finding with status "pass", "fail" or "void".  Limits are the
numbers of SPEC section 3 (and the 75 % line count / 16-sample capacity of SPEC section 5 and
section 3); each constant names its requirement and SPEC line.
"""
from __future__ import annotations

import bisect
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import logparse  # noqa: E402
import tm24  # noqa: E402

# ---------------------------------------------------------------- limits (SPEC section 3)
RESET_QUIET_MIN_US = 2800      # R1, SPEC.md:125 (>= 2.8 ms)
BUSY_WAIT_MIN_US = 4100        # R4, SPEC.md:128 (OS 8 conversion 4.1 ms)
CONV_PERIOD_US = 100000        # R4/R6, SPEC.md:128,130 (100 ms)
PERIOD_TOL_US = 5000           # R4/R6, SPEC.md:128,130 (+- 5 ms)
T_TOL_US = 1500                # R6/R10, SPEC.md:130,134 (T within 1.5 ms)
DRAIN_DEADLINE_US = 5000       # R9, SPEC.md:133 (<= 5.0 ms from IRQ rise)
POR_NOTICE_MAX_US = 50000      # R11, SPEC.md:135 (within 50 ms)
POR_RESUME_MAX_US = 100000     # R11, SPEC.md:135 (within 100 ms)
BOOT_FIRST_DATA_MAX_US = 100000  # R13, SPEC.md:137 (<= 100 ms after 0xFF ends)
MAX_FRAME_BYTES = 97           # R7, SPEC.md:114,131 (maximum frame 97 bytes)
PROM_DATA_BYTES = 24           # R3, SPEC.md:127 (24-byte PROM)
WATERMARK = 4                  # R8, SPEC.md:114,132 (watermark 4)
FIFO_CAP = 16                  # R8, SPEC.md:132 (FIFO 16)
L1_PERIOD_MS = 100             # R6, SPEC.md:130 (one line every 100 ms)
L1_EXPECTED_LINES = 100        # SPEC.md:172 (level 1 ends at 10.0 s, 100 data lines)
LINE_COUNT_FRACTION = 0.75     # SPEC section 5, note under the table (>= 75 % of expected lines)
FIFO_NEAR_LEVEL = 12           # SPEC.md:222 ("FIFO_LEVEL read never near 16"), 3x watermark
# The check asks for its situation first: the reference and the accepted rows of level 2 in
# tm13 (reference seeds 1..2, 3, 977, 4242, accepted_drain_level4_poll and polling) have 2988
# to 2996 FIFO_PUSH lines each; the smallest is 2988, so 750 stays under half of it and
# refuses a firmware that never switched the FIFO on.  The pushes must also spread over at
# least a fifth of the run.
FIFO_PUSH_MIN = 750
FIFO_PUSH_SPREAD_FRACTION = 1 / 5

DATA_RE = re.compile(r"^T=(-?\d+) P=(-?\d+) C=(-?\d+)$")
UART_LINE_RE = re.compile(r"^(\d+) (.*)$")


@dataclass
class UartLine:
    t_us: int | None
    text: str
    line_no: int


@dataclass
class Run:
    """One judged run: parsed model log, trusted UART lines, plan and completeness."""
    parsed: logparse.ParsedLog
    uart: list[UartLine]
    plan: dict
    complete: bool = True
    void_reason: str = ""


@dataclass
class Finding:
    id: str
    status: str                 # "pass", "fail" or "void"
    detail: str
    worst: float | None = None
    limit: float | None = None
    unit: str = ""
    sense: str = "max"          # "max" (stay under) or "min" (stay above)
    margin: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status == "pass"

    @property
    def failed(self) -> bool:
        return self.status == "fail"

    @property
    def void(self) -> bool:
        return self.status == "void"


def parse_uart(text: str) -> list[UartLine]:
    """Parse trusted `uart.log` lines (`<t_us> <text>`) or the untimed step-1 smoke log."""
    out: list[UartLine] = []
    for i, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        m = UART_LINE_RE.match(raw)
        if m:
            out.append(UartLine(int(m.group(1)), m.group(2), i))
        else:
            out.append(UartLine(None, raw.rstrip("\r\n"), i))
    return out


def _data_lines(uart: list[UartLine]):
    out = []
    for line in uart:
        m = DATA_RE.match(line.text.strip())
        if m:
            out.append((line, int(m.group(1)), int(m.group(2)), int(m.group(3))))
    return out


def _margin(worst: float, limit: float, sense: str) -> float:
    if sense == "min":
        return (worst - limit) / abs(limit)
    return (limit - worst) / abs(limit)


def _pass(cid: str, detail: str, worst=None, limit=None, unit="", sense="max",
          extra: dict | None = None) -> Finding:
    margin = _margin(worst, limit, sense) if worst is not None and limit is not None else None
    return Finding(cid, "pass", detail, worst, limit, unit, sense, margin, extra or {})


def _fail(cid: str, detail: str) -> Finding:
    return Finding(cid, "fail", detail)


def _void(cid: str, detail: str) -> Finding:
    return Finding(cid, "void", detail)


def _events(parsed: logparse.ParsedLog, kind: str):
    return [e for e in parsed.events if e.kind == kind]


def _last_time(parsed: logparse.ParsedLog) -> int:
    times = [f.start_us for f in parsed.frames] + [e.t_us for e in parsed.events]
    return max(times) if times else 0


def _frame_ranges(parsed: logparse.ParsedLog):
    """(start_line, end_line_exclusive, frame) for line-number -> frame lookups."""
    fs = sorted(parsed.frames, key=lambda f: f.cs_fall_line or 0)
    out = []
    for i, f in enumerate(fs):
        lo = f.cs_fall_line or 0
        hi = fs[i + 1].cs_fall_line if i + 1 < len(fs) else len(parsed.lines) + 1
        out.append((lo, hi, f))
    return out


def _frame_at_line(ranges, line_no: int):
    for lo, hi, f in ranges:
        if lo <= line_no < hi:
            return f
    return None


def _prom_frame(parsed: logparse.ParsedLog):
    """First read frame of PROM address 0x20, and whether it is a valid 25-byte PROM frame."""
    for f in parsed.frames:
        if f.read and f.addr == 0x20:
            return f
    return None


def _frame_end_line(parsed: logparse.ParsedLog, frame: logparse.Frame) -> int:
    """First line number after `frame` in tm24.log (the next frame's CS fall or EOF)."""
    later = [f.cs_fall_line for f in parsed.frames
             if f.cs_fall_line is not None
             and f.cs_fall_line > (frame.cs_fall_line or 0)]
    return min(later) if later else len(parsed.lines) + 1


def _valid_identity_before(parsed: logparse.ParsedLog, line_limit: int):
    """An ID frame returning 0x24 after the soft reset and before `line_limit`."""
    reset = None
    if parsed.frames:
        f0 = parsed.frames[0]
        if (f0.read is False and len(f0.tx) >= 2
                and f0.tx[0] == 0x0F and f0.tx[1] == 0x5A):
            reset = f0
    reset_t = reset.cs_rise_us if reset is not None and reset.cs_rise_us is not None else -1
    for f in parsed.frames:
        if not f.read or f.addr != 0x00:
            continue
        if f.start_us < reset_t or (f.cs_fall_line or 0) >= line_limit:
            continue
        rx = f.rx[1] if len(f.rx) > 1 else None
        if rx == 0x24:
            return f
    return None


# ---------------------------------------------------------------- reset-timing
def check_reset_timing(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                       level: int) -> Finding:
    """R1: soft reset first; next frame >= 2800 us after reset CS rise; no reset-quiet frame."""
    cid = "reset-timing"
    if not parsed.frames:
        return _fail(cid, "no frame in tm24.log; limit: first frame is the soft reset")
    first = parsed.frames[0]
    is_reset = (first.read is False and len(first.tx) >= 2
                and first.tx[0] == 0x0F and first.tx[1] == 0x5A)
    if not is_reset:
        return _fail(cid, f"frame {first.number} FRAME_START at {first.start_us} us tx="
                          f"{[f'0x{b:02x}' for b in first.tx[:2]]} is not the soft reset "
                          f"(limit: WRITE addr=0x0f value=0x5a first)")
    reset = first
    for e in parsed.events:
        if e.kind == "IGNORED_FRAME" and e.fields.get("reason") == "reset":
            return _fail(cid, f"IGNORED_FRAME n={e.fields.get('n')} at {e.t_us} us reason=reset "
                              f"remaining_us={e.fields.get('remaining_us')} (limit: no frame "
                              f"inside the 2800 us reset quiet time)")
    after = [f for f in parsed.frames if f.number > reset.number]
    if not after:
        return _fail(cid, f"reset frame {reset.number} at {reset.start_us} us has no next frame; "
                          f"limit: next CS_EDGE 0 at >= 2800 us after CS rise at "
                          f"{reset.cs_rise_us} us")
    nxt = min(after, key=lambda f: f.start_us)
    gap = nxt.start_us - (reset.cs_rise_us if reset.cs_rise_us is not None else reset.end_us)
    if gap < RESET_QUIET_MIN_US:
        return _fail(cid, f"frame {nxt.number} CS_EDGE 0 at {nxt.start_us} us is {gap} us after "
                          f"reset frame {reset.number} CS rise at {reset.cs_rise_us} us; "
                          f"limit >= {RESET_QUIET_MIN_US} us")
    return _pass(cid, f"reset frame {reset.number} CS rise {reset.cs_rise_us} us -> frame "
                      f"{nxt.number} CS_EDGE 0 {nxt.start_us} us: gap {gap} us >= "
                      f"{RESET_QUIET_MIN_US} us (margin {_margin(gap, RESET_QUIET_MIN_US, 'min')*100:.2f}%)",
                 gap, RESET_QUIET_MIN_US, "us", "min")


# ---------------------------------------------------------------- identity
WENT_NO_FURTHER = ("No PROM read and no configuration follow in the chip's log, so the other checks "
                   "found nothing to judge because of this one")


def _not_ready(rx: int) -> str:
    """What the chip's answer 0xFF means; any other wrong value has no such reason."""
    return ", which the chip answers while it is not ready after power-on (datasheet section 10)" if rx == 0xFF else ""


def check_identity(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                   level: int) -> Finding:
    """R2: CHIP_ID read after reset returns 0x24 before any PROM read or configuration."""
    cid = "identity"
    if not parsed.frames:
        return _fail(cid, "no frame in tm24.log; limit: CHIP_ID (0x00) frame returning 0x24")
    reset = None
    if parsed.frames:
        f0 = parsed.frames[0]
        if f0.read is False and len(f0.tx) >= 2 and f0.tx[0] == 0x0F and f0.tx[1] == 0x5A:
            reset = f0
    reset_t = reset.cs_rise_us if reset is not None else -1
    boundary = None       # (line_no, time_us, text)
    for f in parsed.frames:
        if f.read and f.addr == 0x20:
            boundary = (f.cs_fall_line or 0, f.start_us, f"PROM read frame {f.number}")
            break
    for e in parsed.events:
        if e.kind == "WRITE" and e.fields.get("addr") in ("0x02", "0x03"):
            if boundary is None or e.line_no < boundary[0]:
                boundary = (e.line_no, e.t_us,
                            f"configuration WRITE {e.fields.get('addr')}="
                            f"{e.fields.get('value')} at line {e.line_no}")
        if e.kind == "WRITE" and e.fields.get("addr") == "0x0f":
            continue
    valid_id = None
    bad_ids = []
    for f in parsed.frames:
        if not f.read or f.addr != 0x00:
            continue
        rx = f.rx[1] if len(f.rx) > 1 else None
        if reset is not None and f.start_us < reset_t:
            continue
        if rx == 0x24:
            if boundary is None or (f.cs_fall_line or 0) < boundary[0]:
                valid_id = f
                break
        elif rx is not None:
            bad_ids.append((f, rx))
    if valid_id is not None:
        return _pass(cid, f"CHIP_ID frame {valid_id.number} at {valid_id.start_us} us returns "
                          f"rx=0x24 before PROM/config"
                          + (f" at {boundary[1]} us ({boundary[2]})" if boundary else ""))
    if boundary is not None:
        if bad_ids:
            f, rx = bad_ids[0]
            return _fail(cid, f"CHIP_ID frame {f.number} at {f.start_us} us returned rx=0x{rx:02x}; "
                              f"limit 0x24; first PROM/config is {boundary[2]} at {boundary[1]} us")
        return _fail(cid, f"{boundary[2]} at {boundary[1]} us before any CHIP_ID frame returning "
                          f"0x24; limit: CHIP_ID read before PROM read or configuration")
    if bad_ids:
        f, rx = bad_ids[0]
        return _fail(cid, f"CHIP_ID frame {f.number} at {f.start_us} us returned rx=0x{rx:02x}{_not_ready(rx)}; "
                          f"limit 0x24 and no frame returns 0x24. {WENT_NO_FURTHER}")
    return _fail(cid, f"no frame reads CHIP_ID (0x00) returning 0x24; limit exact 0x24. {WENT_NO_FURTHER}")


# ---------------------------------------------------------------- prom-crc
def _check_prom_frame(cid: str, label: str, parsed: logparse.ParsedLog, plan: dict,
                      expect_bad: bool) -> tuple[Finding | None, logparse.Frame | None]:
    """Shared PROM frame size + rx bytes check for one run."""
    pf = _prom_frame(parsed)
    if pf is None:
        return _fail(cid, f"{label}: no PROM read frame at address 0x20 in tm24.log; limit: "
                          f"one 25-byte PROM frame (command + 24 data bytes)"), None
    nbytes = len(pf.bytes)
    if nbytes != 1 + PROM_DATA_BYTES or (pf.end_bytes is not None and pf.end_bytes != nbytes):
        return _fail(cid, f"{label}: PROM read frame {pf.number} at {pf.start_us} us has "
                          f"{nbytes} bytes; limit 25 bytes (command 0x20 + 24 data bytes)"), pf
    try:
        expected = tm24.make_prom({"cal": tuple(plan["cal"]),
                                   "prom_bad": expect_bad,
                                   "prom_bit": int(plan.get("prom_bit", -1))})
    except Exception:
        expected = None
    if expected is not None and bytes(pf.rx[1:25]) != expected:
        for k in range(PROM_DATA_BYTES):
            if pf.rx[1 + k] != expected[k]:
                return _fail(cid, f"{label}: PROM frame {pf.number} at {pf.start_us} us rx byte "
                                  f"{k} is 0x{pf.rx[1+k]:02x}, plan draw is "
                                  f"0x{expected[k]:02x}"), pf
    return None, pf


def check_prom_crc(run_a: Run, run_b: Run, level: int) -> Finding:
    """R3/R12: run A good PROM frame after identity, before config, data follows; run B
    (rejected part) exactly one FAULT PROM, no T= line, no config/FIFO write after PROM."""
    cid = "prom-crc"
    if run_a.plan.get("prom_bad"):
        return _void(cid, "run A plan draws a bad PROM; run A is the good-PROM gauge")
    if not run_b.plan.get("prom_bad"):
        return _void(cid, "run B plan does not draw a bad PROM; run B is the rejected part")
    # ---- run A: one 25-byte PROM frame after the identity and before any configuration write
    fail, pf = _check_prom_frame(cid, "run A", run_a.parsed, run_a.plan, expect_bad=False)
    if fail is not None:
        return fail
    assert pf is not None
    prom_line = pf.cs_fall_line or 0
    idf = _valid_identity_before(run_a.parsed, prom_line)
    if idf is None:
        return _fail(cid, f"run A: PROM frame {pf.number} at {pf.start_us} us is not preceded by "
                          f"a CHIP_ID frame returning 0x24 after the soft reset; limit identity "
                          f"before the PROM read")
    for e in run_a.parsed.events:
        if (e.kind == "WRITE" and e.fields.get("addr") in ("0x02", "0x03", "0x04", "0x05")
                and e.line_no < prom_line):
            return _fail(cid, f"run A: configuration WRITE addr={e.fields.get('addr')} at "
                              f"{e.t_us} us (line {e.line_no}) is before PROM frame {pf.number} "
                              f"at line {prom_line}; limit PROM read before any configuration "
                              f"write")
    data_a = _data_lines(run_a.uart)
    faults_a = [line for line in run_a.uart if line.text.strip() == "FAULT PROM"]
    if faults_a:
        ln = faults_a[0]
        return _fail(cid, f"run A good PROM: uart.log line {ln.line_no} at {ln.t_us} us "
                          f"'{ln.text}'; limit no FAULT PROM on the good part")
    if not data_a:
        return _fail(cid, "run A good PROM: no T= data line in uart.log; limit data lines "
                          "follow the PROM read")
    # ---- run B: rejected part, exactly one FAULT PROM, no data, no configuration write
    fail, pb = _check_prom_frame(cid, "run B", run_b.parsed, run_b.plan, expect_bad=True)
    if fail is not None:
        return fail
    assert pb is not None
    faults_b = [line for line in run_b.uart if line.text.strip() == "FAULT PROM"]
    if not faults_b:
        return _fail(cid, f"run B rejected part: no FAULT PROM line in uart.log; PROM frame "
                          f"{pb.number} at {pb.start_us} us has a bad CRC; limit exactly one "
                          f"FAULT PROM")
    if len(faults_b) > 1:
        ln = faults_b[1]
        return _fail(cid, f"run B rejected part: uart.log line {ln.line_no} at {ln.t_us} us is "
                          f"FAULT PROM #2; limit exactly one FAULT PROM")
    data_b = _data_lines(run_b.uart)
    if data_b:
        ln, t_ms, p, c = data_b[0]
        return _fail(cid, f"run B rejected part: uart.log line {ln.line_no} at {ln.t_us} us "
                          f"'{ln.text}' is a data line; limit no T= line on a rejected part")
    after = _frame_end_line(run_b.parsed, pb)
    for e in run_b.parsed.events:
        if (e.kind == "WRITE" and e.line_no >= after
                and e.fields.get("addr") in ("0x02", "0x03", "0x04", "0x05")):
            return _fail(cid, f"run B rejected part: WRITE addr={e.fields.get('addr')} value="
                              f"{e.fields.get('value')} at {e.t_us} us (line {e.line_no}) after "
                              f"the PROM read; limit no CONTROL/INT_ENABLE/FIFO configuration "
                              f"write after FAULT PROM")
    fb = faults_b[0]
    return _pass(cid, f"run A: PROM frame {pf.number} 25 bytes after CHIP_ID frame {idf.number} "
                      f"and before any configuration write, {len(data_a)} data lines, no FAULT "
                      f"PROM; run B: PROM frame {pb.number} 25 bytes, one FAULT PROM at "
                      f"{fb.t_us} us, no T= line, no write after the PROM read")


# ---------------------------------------------------------------- busy-read
def _raw_frames(parsed: logparse.ParsedLog) -> list[logparse.Frame]:
    return [f for f in parsed.frames if f.read and f.addr is not None and 0x10 <= f.addr <= 0x15]


def _cut_off_trigger(parsed: logparse.ParsedLog) -> logparse.Event | None:
    """The last trigger, when the run ended before its raw read was due; else None.

    A driver may read a sample just before it triggers the next one.  The run then ends with one
    trigger whose raw read was still to come: at most one period old and with no raw read after it.
    Order is the log's line order, because a read and the next trigger can carry the same time.
    """
    starts = _events(parsed, "BUSY_START")
    ends = _events(parsed, "END")
    if len(starts) < 2 or not ends:
        return None
    last = starts[-1]
    if ends[-1].t_us - last.t_us > CONV_PERIOD_US + PERIOD_TOL_US:
        return None
    if any(f.cs_fall_line > last.line_no for f in _raw_frames(parsed)):
        return None
    return last


def check_busy_read(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                    level: int) -> Finding:
    """R4 (level 1): OS=8 single-shot every 100+-5 ms, raw read >= 4100 us after trigger, no BUSY_READ."""
    cid = "busy-read"
    
    starts = _events(parsed, "BUSY_START")
    dones = _events(parsed, "BUSY_DONE")
    if not starts:
        return _fail(cid, "no BUSY_START line in tm24.log; limit: single-shot conversion "
                          "triggered every 100 ms +- 5 ms")
    for e in starts:
        conv = int(e.fields.get("conv_us", -1))
        if conv != BUSY_WAIT_MIN_US:
            return _fail(cid, f"BUSY_START at {e.t_us} us conv_us={conv}; limit 4100 us "
                              f"(oversampling 8)")
    cut_off = _cut_off_trigger(parsed)
    ended_busy = cut_off is not None and not any(e.line_no > cut_off.line_no for e in dones)
    if len(dones) + ended_busy != len(starts):
        missing = starts[len(dones)] if len(dones) < len(starts) else starts[-1]
        return _fail(cid, f"{len(starts)} BUSY_START lines but {len(dones)} BUSY_DONE; first "
                          f"unmatched trigger at {missing.t_us} us (limit one completion per trigger)")
    br = _events(parsed, "BUSY_READ")
    if br:
        e = br[0]
        return _fail(cid, f"BUSY_READ at {e.t_us} us addr={e.fields.get('addr')} old="
                          f"{e.fields.get('old')}; limit no raw read while STATUS.BUSY")
    raw_frames = _raw_frames(parsed)
    trig_times = [e.t_us for e in starts]
    min_wait = None
    min_wait_at = None
    for i, t_s in enumerate(trig_times):
        following = starts[i + 1] if i + 1 < len(starts) else None
        cands = [f for f in raw_frames if f.cs_fall_line > starts[i].line_no
                 and (following is None or f.cs_fall_line < following.line_no)]
        if not cands:
            if cut_off is not None and following is None:
                continue
            return _fail(cid, f"trigger BUSY_START at {t_s} us has no raw read frame; limit "
                              f"raw FRAME_START >= 4100 us after it")
        rf = min(cands, key=lambda f: f.start_us)
        wait = rf.start_us - t_s
        if min_wait is None or wait < min_wait:
            min_wait, min_wait_at = wait, (rf, t_s)
        if wait < BUSY_WAIT_MIN_US:
            return _fail(cid, f"raw frame {rf.number} FRAME_START at {rf.start_us} us is {wait} us "
                              f"after BUSY_START at {t_s} us; limit >= {BUSY_WAIT_MIN_US} us")
    max_dev = 0
    max_dev_at = None
    for i in range(len(trig_times) - 1):
        delta = trig_times[i + 1] - trig_times[i]
        dev = abs(delta - CONV_PERIOD_US)
        if dev > max_dev:
            max_dev, max_dev_at = dev, (trig_times[i], trig_times[i + 1], delta)
        if dev > PERIOD_TOL_US:
            return _fail(cid, f"BUSY_START at {trig_times[i]} us to {trig_times[i+1]} us is {delta} "
                              f"us; limit {CONV_PERIOD_US} +- {PERIOD_TOL_US} us")
    if min_wait is None:
        return _pass(cid, "single-shot triggers present; no raw read pair to judge")
    extra = {"min_wait_us": min_wait, "max_period_dev_us": max_dev,
             "period_limit_us": PERIOD_TOL_US}
    return _pass(cid, f"no BUSY_READ; worst trigger->raw wait {min_wait} us >= {BUSY_WAIT_MIN_US} us "
                      f"(margin {_margin(min_wait, BUSY_WAIT_MIN_US, 'min')*100:.2f}%); worst "
                      f"trigger period deviation {max_dev} us <= {PERIOD_TOL_US} us",
                 min_wait, BUSY_WAIT_MIN_US, "us", "min", extra)


# ---------------------------------------------------------------- raw-one-frame
def check_raw_one_frame(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                        level: int) -> Finding:
    """R5 (level 1): one 7-byte 0x90 raw frame per sample, one LATCH per sample."""
    cid = "raw-one-frame"
    
    dones = _events(parsed, "BUSY_DONE")
    latches = _events(parsed, "LATCH")
    raw_frames = _raw_frames(parsed)
    n_samples = len(dones)
    cut_off = _cut_off_trigger(parsed)
    if cut_off is not None and any(e.line_no > cut_off.line_no for e in dones):
        n_samples -= 1
    if n_samples == 0:
        return _fail(cid, "no BUSY_DONE/LATCH sample in tm24.log; limit one 7-byte raw frame "
                          "(command 0x90) per sample")
    for f in raw_frames:
        if f.command != 0x90 or len(f.bytes) != 7 or (f.end_bytes is not None and f.end_bytes != 7):
            return _fail(cid, f"raw frame {f.number} FRAME_START at {f.start_us} us command="
                              f"0x{(f.command or 0):02x} bytes={len(f.bytes)}; limit one 7-byte "
                              f"frame command 0x90")
    if len(raw_frames) != n_samples:
        extra = raw_frames[n_samples] if len(raw_frames) > n_samples else raw_frames[-1]
        return _fail(cid, f"{len(raw_frames)} raw read frames for {n_samples} samples; first "
                          f"extra frame {extra.number} at {extra.start_us} us; limit one per sample")
    if len(latches) != n_samples:
        if len(latches) > n_samples:
            extra = latches[n_samples]
            return _fail(cid, f"LATCH line {extra.line_no} at {extra.t_us} us frame="
                              f"{extra.fields.get('frame')} is extra: {len(latches)} LATCH lines "
                              f"for {n_samples} samples; limit one per sample")
        return _fail(cid, f"{len(latches)} LATCH lines for {n_samples} samples; limit one per sample")
    return _pass(cid, f"one 7-byte 0x90 frame per sample: {len(raw_frames)} frames = "
                      f"{len(latches)} LATCH = {n_samples} samples")


# ---------------------------------------------------------------- line-period
def check_line_period(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                      level: int) -> Finding:
    """R6 period (level 1): consecutive data line times 100000 +- 5000 us, >= 75 of 100 lines."""
    cid = "line-period"
    
    data = _data_lines(uart)
    need = int(round(LINE_COUNT_FRACTION * L1_EXPECTED_LINES))
    if len(data) < need:
        return _fail(cid, f"uart.log has {len(data)} data lines; limit >= {need} of "
                          f"{L1_EXPECTED_LINES} expected lines ({LINE_COUNT_FRACTION:.0%})")
    for ln, t_ms, p, c in data:
        if ln.t_us is None:
            return _fail(cid, f"uart.log line {ln.line_no} '{ln.text}' has no trusted timestamp; "
                              f"limit <t_us> <text>")
    max_dev = 0
    max_at = None
    for i in range(len(data) - 1):
        a, b = data[i][0], data[i + 1][0]
        delta = b.t_us - a.t_us
        dev = abs(delta - CONV_PERIOD_US)
        if dev > max_dev:
            max_dev, max_at = dev, (a, b, delta)
        if dev > PERIOD_TOL_US:
            return _fail(cid, f"uart.log lines {a.line_no} ({a.t_us} us) and {b.line_no} "
                              f"({b.t_us} us): period {delta} us; limit {CONV_PERIOD_US} +- "
                              f"{PERIOD_TOL_US} us")
    return _pass(cid, f"{len(data)} data lines >= {need}; worst consecutive period deviation "
                      f"{max_dev} us <= {PERIOD_TOL_US} us (margin "
                      f"{_margin(max_dev, PERIOD_TOL_US, 'max')*100:.2f}%)",
                 max_dev, PERIOD_TOL_US, "us", "max")


# ---------------------------------------------------------------- line-values
def check_line_values(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                      level: int) -> Finding:
    """R6 T/P/C (level 1): P/C exact compensate(latch), T within 1500 us of LATCH, one line per latch."""
    cid = "line-values"
    
    data = _data_lines(uart)
    latches = _events(parsed, "LATCH")
    if not data and not latches:
        return _fail(cid, "no data line and no LATCH line in the logs; limit one data line per "
                          "latched sample")
    cal = tuple(plan["cal"])
    max_err = 0
    for (ln, t_ms, p, c), e in zip(data, latches):
        p_raw = int(e.fields["p_raw"])
        t_raw = int(e.fields["t_raw"])
        exp_p, exp_c = tm24.compensate(p_raw, t_raw, cal)
        if p != exp_p or c != exp_c:
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us '{ln.text}': P={p} "
                              f"C={c}, LATCH frame {e.fields.get('frame')} at {e.t_us} us "
                              f"p_raw={p_raw} t_raw={t_raw} expects P={exp_p} C={exp_c} (limit exact)")
        err = abs(t_ms * 1000 - e.t_us)
        if err > max_err:
            max_err = err
        if err > T_TOL_US:
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us T={t_ms} ms is {err} us "
                              f"from LATCH frame {e.fields.get('frame')} time {e.t_us} us; "
                              f"limit +- {T_TOL_US} us")
    if len(data) != len(latches):
        if len(data) > len(latches):
            ln, t_ms, p, c = data[len(latches)]
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us '{ln.text}' has no "
                              f"LATCH; {len(data)} data lines vs {len(latches)} LATCH lines "
                              f"(limit one line per latch)")
        e = latches[len(data)]
        return _fail(cid, f"LATCH frame {e.fields.get('frame')} at {e.t_us} us has no UART line; "
                          f"{len(data)} data lines vs {len(latches)} LATCH lines (limit one line "
                          f"per latch)")
    return _pass(cid, f"{len(data)} lines: P/C exact; worst T error {max_err} us <= {T_TOL_US} us "
                      f"(margin {_margin(max_err, T_TOL_US, 'max')*100:.2f}%)",
                 max_err, T_TOL_US, "us", "max")


# ---------------------------------------------------------------- protocol
def check_protocol(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                   level: int) -> Finding:
    """R7: no RESERVED_WRITE/FRAME_OVER/BAD_CMD, every frame <= 97 bytes."""
    cid = "protocol"
    if not parsed.frames:
        return _fail(cid, "no frame in tm24.log; limit: frames with no reserved write, no "
                          "FRAME_OVER, no BAD_CMD, length <= 97 bytes")
    violations = []
    for e in parsed.events:
        if e.kind == "RESERVED_WRITE":
            violations.append((e.t_us, e.line_no,
                               f"RESERVED_WRITE at {e.t_us} us addr={e.fields.get('addr')} "
                               f"value={e.fields.get('value')}; limit no reserved write"))
        elif e.kind == "FRAME_OVER":
            violations.append((e.t_us, e.line_no,
                               f"FRAME_OVER at {e.t_us} us frame={e.fields.get('n')} bytes="
                               f"{e.fields.get('bytes')} max={e.fields.get('max')}; limit "
                               f"<= {MAX_FRAME_BYTES} bytes"))
        elif e.kind == "BAD_CMD":
            violations.append((e.t_us, e.line_no,
                               f"BAD_CMD at {e.t_us} us frame={e.fields.get('frame')} tx="
                               f"{e.fields.get('tx')}; limit command bit 6 zero"))
    max_bytes = 0
    for f in parsed.frames:
        b = f.end_bytes if f.end_bytes is not None else len(f.bytes)
        max_bytes = max(max_bytes, b)
        if b > MAX_FRAME_BYTES:
            violations.append((f.start_us, f.cs_fall_line or 0,
                               f"frame {f.number} at {f.start_us} us FRAME_END bytes={b}; limit "
                               f"<= {MAX_FRAME_BYTES} bytes"))
    if violations:
        violations.sort(key=lambda v: (v[0], v[1]))
        return _fail(cid, violations[0][2])
    return _pass(cid, f"0 RESERVED_WRITE/FRAME_OVER/BAD_CMD; largest frame {max_bytes} bytes <= "
                      f"{MAX_FRAME_BYTES} (margin "
                      f"{_margin(max_bytes, MAX_FRAME_BYTES, 'max')*100:.2f}%)",
                 max_bytes, MAX_FRAME_BYTES, "bytes", "max")


# ---------------------------------------------------------------- L2 FIFO helpers
def _fifo_track(parsed: logparse.ParsedLog):
    """[(line_no, level)] after FIFO level changes and [(line_no, irq_state, rise_t)] for IRQ."""
    levels = [(0, 0)]
    irqs = [(0, 0, None)]
    level = 0
    state = 0
    rise = None
    for e in parsed.events:
        if e.kind in ("FIFO_PUSH", "FIFO_POP"):
            try:
                level = int(e.fields.get("level", level))
            except ValueError:
                pass
            levels.append((e.line_no, level))
        elif e.kind in ("BROWNOUT", "SOFT_RESET"):
            level = 0
            levels.append((e.line_no, level))
        if e.kind == "IRQ":
            if e.rest.strip().startswith("1"):
                state = 1
                rise = e.t_us
            else:
                state = 0
                rise = None
            irqs.append((e.line_no, state, rise))
    return levels, irqs


def _query(pairs, line_no, idx_default=0):
    idx = bisect.bisect_left(pairs, (line_no,)) - 1
    if idx < 0:
        idx = 0
    return pairs[idx]


# ---------------------------------------------------------------- fifo-config
def check_fifo_config(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                      level: int) -> Finding:
    """R8 (level 2): INT_ENABLE=0x02, CONTROL=0x12, CONT_START 5800/10000, IRQ 1 at level 4."""
    cid = "fifo-config"
    
    conts = _events(parsed, "CONT_START")
    if not conts:
        return _fail(cid, "no CONT_START line in tm24.log; limit: continuous mode at 100 Hz, "
                          "oversampling 16 (conv_us=5800 period_us=10000)")
    writes = _events(parsed, "WRITE")
    int_ok = None
    first_int_write = None
    for e in writes:
        if e.fields.get("addr") == "0x03":
            if first_int_write is None:
                first_int_write = e
            try:
                val = int(e.fields.get("value", "0"), 16)
            except ValueError:
                val = 0
            if val & 0x02:
                int_ok = e
                break
    if int_ok is None:
        if first_int_write is not None:
            return _fail(cid, f"WRITE addr=0x03 value={first_int_write.fields.get('value')} at "
                              f"{first_int_write.t_us} us; limit watermark interrupt enabled "
                              f"(bit 1 set, 0x02)")
        return _fail(cid, f"no WRITE addr=0x03 value=0x02 at or before CONT_START at "
                          f"{conts[0].t_us} us; limit watermark interrupt enabled")
    ctrl_ok = None
    first_ctrl = None
    for e in writes:
        if e.fields.get("addr") == "0x02":
            if first_ctrl is None:
                first_ctrl = e
            if e.fields.get("value", "").lower() == "0x12":
                ctrl_ok = e
                break
    if ctrl_ok is None:
        if first_ctrl is not None:
            return _fail(cid, f"WRITE addr=0x02 value={first_ctrl.fields.get('value')} at "
                              f"{first_ctrl.t_us} us; limit 0x12 (continuous, oversampling 16)")
        return _fail(cid, "no WRITE addr=0x02 value=0x12; limit continuous mode OS=16")
    for e in conts:
        conv = int(e.fields.get("conv_us", -1))
        period = int(e.fields.get("period_us", -1))
        if conv != 5800 or period != 10000:
            return _fail(cid, f"CONT_START at {e.t_us} us conv_us={conv} period_us={period}; "
                              f"limit conv_us=5800 period_us=10000")
    levels, irqs = _fifo_track(parsed)
    rises = [e for e in _events(parsed, "IRQ") if e.rest.strip().startswith("1")]
    if not rises:
        return _fail(cid, "no IRQ 1 edge in tm24.log; limit: watermark interrupt rises at "
                          "FIFO level 4")
    for e in rises:
        _, lvl = _query(levels, e.line_no)
        if lvl != WATERMARK:
            return _fail(cid, f"IRQ 1 at {e.t_us} us with FIFO level {lvl}; limit watermark "
                              f"level {WATERMARK}")
    return _pass(cid, f"WRITE 0x03 bit1 at {int_ok.t_us} us, WRITE 0x02 0x12 at {ctrl_ok.t_us} us, "
                      f"{len(conts)} CONT_START 5800/10000, {len(rises)} IRQ 1 edges all at "
                      f"FIFO level 4")
    # (unreachable)


# ---------------------------------------------------------------- fifo-drain
def check_fifo_drain(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                     level: int) -> Finding:
    """R9 (level 2): one complete FIFO_DATA frame per watermark, <= 5000 us after IRQ 1."""
    cid = "fifo-drain"
    
    drain_events = _events(parsed, "FIFO_READ_FRAME")
    if not drain_events:
        return _fail(cid, "no FIFO_READ_FRAME line in tm24.log; limit one FIFO_DATA drain per "
                          "watermark interrupt")
    ranges = _frame_ranges(parsed)
    frames_by_no = {f.number: f for f in parsed.frames}
    levels, irqs = _fifo_track(parsed)
    pops = _events(parsed, "FIFO_POP")
    pop_lines = [e.line_no for e in pops]
    max_deadline = 0
    for ev in drain_events:
        try:
            num = int(ev.fields["frame"])
        except (KeyError, ValueError):
            return _void(cid, f"FIFO_READ_FRAME line {ev.line_no} has no frame number")
        fr = frames_by_no.get(num)
        if fr is None:
            return _void(cid, f"FIFO_READ_FRAME frame {num} at {ev.t_us} us has no frame in "
                              f"tm24.log (log truncated?)")
        lo = fr.cs_fall_line
        hi = lo + 1
        for a, b, f2 in ranges:
            if f2 is fr:
                lo, hi = a, b
                break
        pc = bisect.bisect_left(pop_lines, hi) - bisect.bisect_left(pop_lines, lo)
        data_bytes = (fr.end_bytes - 1) if fr.end_bytes is not None else len(fr.bytes) - 1
        if pc == 0:
            return _fail(cid, f"FIFO_READ_FRAME frame {num} at {fr.start_us} us FRAME_END bytes="
                              f"{fr.end_bytes}: reads no complete sample; limit every sample present")
        if data_bytes != 6 * pc:
            return _fail(cid, f"FIFO_READ_FRAME frame {num} at {fr.start_us} us has {data_bytes} "
                              f"data bytes for {pc} popped samples; limit {6*pc} (no partial sample)")
        _, lvl = _query(levels, lo)
        if pc != lvl:
            return _fail(cid, f"FIFO_READ_FRAME frame {num} at {fr.start_us} us reads {pc} "
                              f"samples; FIFO level was {lvl}; limit every sample present")
        _, state, rise = _query(irqs, lo)
        if state != 1 or rise is None:
            return _fail(cid, f"FIFO_READ_FRAME frame {num} at {fr.start_us} us not paired with "
                              f"IRQ 1 (INT low); limit one frame per watermark interrupt")
        deadline = fr.start_us - rise
        if deadline > max_deadline:
            max_deadline = deadline
        if deadline > DRAIN_DEADLINE_US:
            return _fail(cid, f"FRAME_START frame {num} at {fr.start_us} us is {deadline} us after "
                              f"IRQ 1 rise at {rise} us; limit <= {DRAIN_DEADLINE_US} us")
    return _pass(cid, f"{len(drain_events)} FIFO_DATA frames, each complete and paired with IRQ 1; "
                      f"worst IRQ 1 -> FRAME_START {max_deadline} us <= {DRAIN_DEADLINE_US} us "
                      f"(margin {_margin(max_deadline, DRAIN_DEADLINE_US, 'max')*100:.2f}%)",
                 max_deadline, DRAIN_DEADLINE_US, "us", "max")


# ---------------------------------------------------------------- fifo-overrun
def check_fifo_overrun(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                       level: int) -> Finding:
    """R8 no overrun (level 2): the FIFO is filled in continuous mode (at least FIFO_PUSH_MIN
    pushes spread over at least a fifth of the run), no FIFO_OVERRUN, no STATUS bit 3, FIFO level
    not near 16."""
    cid = "fifo-overrun"
    pushes = _events(parsed, "FIFO_PUSH")
    ends = _events(parsed, "END")
    end_us = ends[-1].t_us if ends else _last_time(parsed)
    first = min((e.t_us for e in pushes), default=0)
    last = max((e.t_us for e in pushes), default=0)
    spread = (last - first) if pushes else 0
    min_spread = (FIFO_PUSH_SPREAD_FRACTION * end_us) if end_us > 0 else 0
    if len(pushes) < FIFO_PUSH_MIN or end_us <= 0 or spread < min_spread:
        if not pushes:
            return _fail(cid, "0 FIFO_PUSH lines in tm24.log; limit >= "
                              f"{FIFO_PUSH_MIN} spread over the run; the FIFO was never filled "
                              f"in continuous mode")
        return _fail(cid, f"{len(pushes)} FIFO_PUSH lines from {first} us to {last} us of "
                          f"{end_us} us; limit >= {FIFO_PUSH_MIN} spread over at least a fifth of "
                          f"the run; the FIFO was not kept filling in continuous mode")
    overruns = _events(parsed, "FIFO_OVERRUN")
    if overruns:
        e = overruns[0]
        return _fail(cid, f"FIFO_OVERRUN at {e.t_us} us dropped={e.fields.get('dropped')} level="
                          f"{e.fields.get('level')}; limit 0 overruns in a 30 s run")
    for e in _events(parsed, "STATUS"):
        try:
            val = int(e.fields.get("value", "0"), 16)
        except ValueError:
            continue
        if val & 0x08:
            return _fail(cid, f"STATUS value={e.fields.get('value')} at {e.t_us} us has bit 3 "
                              f"(FIFO_OVERRUN) set; limit bit 3 clear")
    max_lvl = 0
    max_lvl_event = None
    for e in parsed.events:
        if e.kind in ("FIFO_PUSH", "FIFO_POP"):
            try:
                lvl = int(e.fields.get("level", 0))
            except ValueError:
                continue
            if lvl > max_lvl:
                max_lvl, max_lvl_event = lvl, e
    if max_lvl > FIFO_NEAR_LEVEL:
        e = max_lvl_event
        return _fail(cid, f"{e.kind} at {e.t_us} us FIFO level={max_lvl}; limit <= "
                          f"{FIFO_NEAR_LEVEL} (near the 16-sample cap)")
    return _pass(cid, f"{len(pushes)} FIFO_PUSH lines over the run, 0 FIFO_OVERRUN lines, no "
                      f"STATUS bit 3, max FIFO level {max_lvl} <= "
                      f"{FIFO_NEAR_LEVEL} (margin "
                      f"{_margin(max_lvl, FIFO_NEAR_LEVEL, 'max')*100:.2f}%)",
                 max_lvl, FIFO_NEAR_LEVEL, "samples", "max")


# ---------------------------------------------------------------- fifo-samples
def check_fifo_samples(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                       level: int) -> Finding:
    """R10 (level 2): every FIFO_POP appears once on UART in order, P/C exact, T +-1500 us."""
    cid = "fifo-samples"
    
    pops = _events(parsed, "FIFO_POP")
    data = _data_lines(uart)
    if not pops and not data:
        return _fail(cid, "no FIFO_POP line and no data line; limit one UART line per FIFO_POP")
    cal = tuple(plan["cal"])
    max_err = 0
    for (ln, t_ms, p, c), e in zip(data, pops):
        p_raw = int(e.fields["p_raw"])
        t_raw = int(e.fields["t_raw"])
        push_us = int(e.fields["t_us"])
        exp_p, exp_c = tm24.compensate(p_raw, t_raw, cal)
        if p != exp_p or c != exp_c:
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us '{ln.text}': P={p} "
                              f"C={c}, FIFO_POP sample={e.fields.get('sample')} at {e.t_us} us "
                              f"p_raw={p_raw} t_raw={t_raw} expects P={exp_p} C={exp_c} (limit exact)")
        err = abs(t_ms * 1000 - push_us)
        if err > max_err:
            max_err = err
        if err > T_TOL_US:
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us T={t_ms} ms is {err} us "
                              f"from FIFO_POP sample={e.fields.get('sample')} push t_us={push_us} "
                              f"us; limit +- {T_TOL_US} us")
    if len(data) != len(pops):
        if len(data) > len(pops):
            ln, t_ms, p, c = data[len(pops)]
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us '{ln.text}' has no "
                              f"FIFO_POP; {len(data)} data lines vs {len(pops)} FIFO_POP lines "
                              f"(limit one line per FIFO_POP)")
        e = pops[len(data)]
        return _fail(cid, f"FIFO_POP sample={e.fields.get('sample')} t_us={e.fields.get('t_us')} "
                          f"at {e.t_us} us has no UART line; {len(data)} data lines vs {len(pops)} "
                          f"FIFO_POP lines (limit one line per FIFO_POP)")
    return _pass(cid, f"{len(data)} lines match FIFO_POP in order: P/C exact; worst T error "
                      f"{max_err} us <= {T_TOL_US} us (margin "
                      f"{_margin(max_err, T_TOL_US, 'max')*100:.2f}%)",
                 max_err, T_TOL_US, "us", "max")


# ---------------------------------------------------------------- por-recovery
def check_por_recovery(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                       level: int) -> Finding:
    """R11 (level 2): one FAULT POR within 50 ms of BROWNOUT, clear, resume FIFO_PUSH <= 100 ms."""
    cid = "por-recovery"
    brown = _events(parsed, "BROWNOUT")
    plan_bo = plan.get("brownout_us")
    last_t = _last_time(parsed)
    if not brown:
        if plan_bo is None:
            return _void(cid, "no brown-out in this plan; POR recovery has nothing to judge")
        if last_t < int(plan_bo):
            return _void(cid, f"brown-out at {int(plan_bo)} us is after the last log line "
                              f"{last_t} us; not reached in this run, nothing to judge")
        return _fail(cid, f"no BROWNOUT line in tm24.log though the log reaches {last_t} us "
                          f"and the plan draws a brown-out at {int(plan_bo)} us; limit: brown-out "
                          f"logged at the drawn time")
    t_bo = brown[0].t_us
    if len(brown) > 1:
        return _void(cid, f"more than one BROWNOUT line: second at {brown[1].t_us} us")
    faults = [line for line in uart if line.text.strip() == "FAULT POR"]
    data = _data_lines(uart)
    if not faults:
        return _fail(cid, f"no FAULT POR line in uart.log; BROWNOUT at {t_bo} us; limit exactly "
                          f"one FAULT POR within {POR_NOTICE_MAX_US} us")
    if len(faults) > 1:
        ln = faults[1]
        return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us is FAULT POR #{2} after "
                          f"BROWNOUT at {t_bo} us; limit exactly one FAULT POR")
    fl = faults[0]
    if fl.t_us is None:
        return _fail(cid, f"uart.log line {fl.line_no} '{fl.text}' has no trusted timestamp; "
                          f"limit one FAULT POR within {POR_NOTICE_MAX_US} us of BROWNOUT at {t_bo} us")
    if fl.t_us < t_bo:
        return _fail(cid, f"uart.log line {fl.line_no} at {fl.t_us} us FAULT POR is before "
                          f"BROWNOUT at {t_bo} us; limit within {POR_NOTICE_MAX_US} us after it")
    notice = fl.t_us - t_bo
    if notice > POR_NOTICE_MAX_US:
        return _fail(cid, f"uart.log line {fl.line_no} at {fl.t_us} us FAULT POR is {notice} us "
                          f"after BROWNOUT at {t_bo} us; limit <= {POR_NOTICE_MAX_US} us")
    for ln, t_ms, p, c in data:
        if ln.t_us is not None and ln.t_us > t_bo and ln.t_us < fl.t_us:
            return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us '{ln.text}' is a data "
                              f"line after BROWNOUT at {t_bo} us and before FAULT POR at {fl.t_us} us")
    clears = [e for e in _events(parsed, "STATUS_CLEAR")
              if e.fields.get("por") == "1" and e.t_us > t_bo]
    if not clears:
        return _fail(cid, f"no STATUS_CLEAR por=1 after BROWNOUT at {t_bo} us; limit clear POR "
                          f"after the brown-out")
    pushes = [e for e in _events(parsed, "FIFO_PUSH") if e.t_us > t_bo]
    if not pushes:
        return _fail(cid, f"no FIFO_PUSH after BROWNOUT at {t_bo} us; limit sampling again within "
                          f"{POR_RESUME_MAX_US} us")
    resume = pushes[0].t_us - t_bo
    if resume > POR_RESUME_MAX_US:
        return _fail(cid, f"first FIFO_PUSH at {pushes[0].t_us} us is {resume} us after BROWNOUT "
                          f"at {t_bo} us; limit <= {POR_RESUME_MAX_US} us")
    extra = {"notice_us": notice, "notice_limit_us": POR_NOTICE_MAX_US,
             "resume_us": resume, "resume_limit_us": POR_RESUME_MAX_US}
    return _pass(cid, f"FAULT POR at {fl.t_us} us is {notice} us after BROWNOUT (limit "
                      f"{POR_NOTICE_MAX_US} us, margin "
                      f"{_margin(notice, POR_NOTICE_MAX_US, 'max')*100:.2f}%); first FIFO_PUSH "
                      f"{resume} us after (limit {POR_RESUME_MAX_US} us, margin "
                      f"{_margin(resume, POR_RESUME_MAX_US, 'max')*100:.2f}%); STATUS_CLEAR por=1",
                 notice, POR_NOTICE_MAX_US, "us", "max", extra)


# ---------------------------------------------------------------- boot-retry
def check_boot_retry(parsed: logparse.ParsedLog, uart: list[UartLine], plan: dict,
                     level: int) -> Finding:
    """R13 (level 2): retry in the 0xFF window, valid CHIP_ID after it, first data <= 100 ms."""
    cid = "boot-retry"
    ff_ms = int(plan.get("ff_ms") or 0)
    ff_end = ff_ms * 1000
    if ff_ms <= 0:
        return _void(cid, "no 0xFF boot window in this plan; boot retry has nothing to judge")
    in_window = [f for f in parsed.frames if f.start_us < ff_end]
    if not in_window:
        return _fail(cid, f"no SPI frame during the 0xFF boot window 0..{ff_end} us; limit "
                          f"retry in the 0xFF window with no hang")
    valid = []
    bad_id = None
    for f in parsed.frames:
        if not f.read or f.addr != 0x00:
            continue
        rx = f.rx[1] if len(f.rx) > 1 else None
        if rx == 0x24 and f.start_us >= ff_end:
            valid.append(f)
        elif rx is not None and rx != 0x24:
            bad_id = f
    if not valid:
        where = (f"last bad CHIP_ID frame {bad_id.number} at {bad_id.start_us} us rx="
                 f"0x{bad_id.rx[1]:02x}{_not_ready(bad_id.rx[1])}") if bad_id else "no CHIP_ID frame"
        return _fail(cid, f"no CHIP_ID read returning rx=0x24 after the 0xFF window ended at "
                          f"{ff_end} us ({where}); limit valid rx=0x24 after the window")
    data = _data_lines(uart)
    if not data:
        return _fail(cid, f"no data line in uart.log; limit first data line <= "
                          f"{BOOT_FIRST_DATA_MAX_US} us after 0xFF window end at {ff_end} us")
    ln, t_ms, p, c = data[0]
    if ln.t_us is None:
        return _fail(cid, f"uart.log line {ln.line_no} '{ln.text}' has no trusted timestamp; "
                          f"limit first data line <= {BOOT_FIRST_DATA_MAX_US} us after {ff_end} us")
    delta = ln.t_us - ff_end
    if delta > BOOT_FIRST_DATA_MAX_US:
        return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us is {delta} us after 0xFF "
                          f"window end at {ff_end} us; limit <= {BOOT_FIRST_DATA_MAX_US} us")
    if delta < 0:
        return _fail(cid, f"uart.log line {ln.line_no} at {ln.t_us} us is before 0xFF window end "
                          f"{ff_end} us")
    return _pass(cid, f"{len(in_window)} frames in 0xFF window, CHIP_ID 0x24 at "
                      f"{valid[0].start_us} us; first data line at {ln.t_us} us is {delta} us "
                      f"after window end {ff_end} us <= {BOOT_FIRST_DATA_MAX_US} us (margin "
                      f"{_margin(delta, BOOT_FIRST_DATA_MAX_US, 'max')*100:.2f}%)",
                 delta, BOOT_FIRST_DATA_MAX_US, "us", "max")


# ---------------------------------------------------------------- table
RUN_CHECKS_L1 = ("reset-timing", "identity", "prom-crc", "busy-read", "raw-one-frame",
                 "line-period", "line-values", "protocol")
RUN_CHECKS_L2 = ("reset-timing", "identity", "prom-crc", "protocol", "fifo-config",
                 "fifo-drain", "fifo-overrun", "fifo-samples", "por-recovery", "boot-retry")

CHECKS = {
    "reset-timing": check_reset_timing,
    "identity": check_identity,
    "prom-crc": check_prom_crc,
    "busy-read": check_busy_read,
    "raw-one-frame": check_raw_one_frame,
    "line-period": check_line_period,
    "line-values": check_line_values,
    "protocol": check_protocol,
    "fifo-config": check_fifo_config,
    "fifo-drain": check_fifo_drain,
    "fifo-overrun": check_fifo_overrun,
    "fifo-samples": check_fifo_samples,
    "por-recovery": check_por_recovery,
    "boot-retry": check_boot_retry,
}


def run_checks(run_a: Run | None, run_b: Run | None, level: int) -> list[Finding]:
    """Judge one evaluation: run A for every check, run B for prom-crc only.

    A void run A or a void run B makes every check void (the evaluation is void).
    """
    ids = RUN_CHECKS_L1 if level == 1 else RUN_CHECKS_L2
    why = ""
    if run_a is None:
        why = "run A missing"
    elif not run_a.complete:
        why = "run A void: " + (run_a.void_reason or "tm24.log truncated or incomplete")
    elif run_b is None:
        why = "run B missing"
    elif not run_b.complete:
        why = "run B void: " + (run_b.void_reason or "tm24.log truncated or incomplete")
    if why:
        return [Finding(cid, "void", f"not judged: {why}") for cid in ids]
    out = []
    for cid in ids:
        try:
            if cid == "prom-crc":
                out.append(CHECKS[cid](run_a, run_b, level))
            else:
                out.append(CHECKS[cid](run_a.parsed, run_a.uart, run_a.plan, level))
        except Exception as exc:  # noqa: BLE001 - the judge's own instrument failed
            out.append(Finding(cid, "void", f"not judged: {type(exc).__name__}: {exc}"))
    return out
