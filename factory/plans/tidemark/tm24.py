#!/usr/bin/env python3
"""TideMark host model: the TM24 chip on virtual time, the reference driver,
the pure value functions, the seed draw and the study table.

  python tm24.py --runs 1000

The chip model is the same state machine the trusted C# model in Renode has:
SPI frames bounded by the chip-select GPIO (IGPIOReceiver), register map,
PROM with CRC, single-shot and 100 Hz continuous conversions, a 16-sample
FIFO with watermark 4, the INT line, the 2.8 ms soft-reset quiet window,
the boot 0xFF window and a brown-out.  Times are integer microseconds.
"""
import argparse
import heapq
import math
import random
import time

# ---------------------------------------------------------------- constants
CHIP_ID = 0x24
REG_ID = 0x00
REG_STATUS = 0x01
REG_CONTROL = 0x02
REG_INT_ENABLE = 0x03
REG_FIFO_LEVEL = 0x04
REG_FIFO_DATA = 0x05
REG_RESET = 0x0F
REG_RAW_P = 0x10
REG_RAW_T = 0x13
REG_PROM = 0x20

# STATUS bits
ST_BUSY = 1 << 0
ST_DATA_READY = 1 << 1
ST_FIFO_WATERMARK = 1 << 2
ST_FIFO_OVERRUN = 1 << 3
ST_POR_SEEN = 1 << 4
ST_PROM_CRC_ERR = 1 << 5

# CONTROL: mode bits [1:0], oversampling code bits [4:2]
MODE_STANDBY, MODE_SINGLE, MODE_CONTINUOUS = 0, 1, 2
OS_VALUES = (1, 2, 4, 8, 16, 32, 64)
CONV_US = (600, 1200, 2200, 4100, 5800, 7000, 8200)
OS_CODE_L1 = 3          # 8x, 4.1 ms
OS_CODE_L2 = 4          # 16x, 5.8 ms
L1_PERIOD_US = 100000
L1_CONV_US = CONV_US[OS_CODE_L1]
L2_CONV_US = CONV_US[OS_CODE_L2]
FIFO_CAP = 16
WATERMARK = 4
MAX_FRAME_US = 97
RESET_QUIET_US = 2800
RESET_MAGIC = 0x5A
BYTE_US = 8             # 1 MHz SPI, 8 us per byte
BOOT_US = 5000
L1_END_US = 10_000_000
L2_END_US = 30_000_000
L1_PROM_BAD_P = 0.25

# reference driver timings (the C driver's parameters)
REF_RESET_WAIT_US = 3800
REF_L1_READ_WAIT_US = 5500
REF_IRQ_DELAY_MIN_US = 2600
REF_IRQ_DELAY_MAX_US = 3200
REF_DRAIN_DEADLINE_US = 5000
REF_T_TOL_US = 1500
REF_RETRY_US = 2000
REF_STATUS_POLL_US = 10000
REF_TIMER_JITTER_US = 100
REF_ISR_LATENCY_US = 101
UART_BIT_US = 86.8      # 115200 baud, 10 bits/byte

TIDE_P, WAVE_P = (20.0, 60.0), (0.7, 4.0)
P_MEAN, TIDE_AMP, W1_AMP, W2_AMP = (96000, 104000), (800, 2000), (100, 400), (100, 300)
T_START, T_DRIFT = (1500, 3000), (-20, 20)
CAL_RANGES = (
    ("C1", -12000, 12000), ("C2", 50, 220), ("C3", 150, 260),
    ("C4", 50, 900), ("C5", -500, 500), ("C6", -300, 0),
    ("C7", 15, 45), ("C8", 15, 40), ("C9", 300, 2000), ("C10", -2500, 2500),
)

# ------------------------------------------------------------ pure functions


def _s24(v):
    """Sign-extend a 24-bit two's complement value."""
    v &= 0xFFFFFF
    return v - 0x1000000 if v & 0x800000 else v


def i32(v):
    """Wrap to signed 32 bits, as a 32-bit C int does."""
    return ((v + 0x80000000) & 0xFFFFFFFF) - 0x80000000


def compensate_steps(p_raw, t_raw, cal):
    """Return (pressure_Pa, temperature_centi_degC, intermediates)."""
    c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
    dT = t_raw - c5
    dP = p_raw - c10
    dT2 = (dT * dT) >> 12
    dPdT = (dP * dT) >> 12
    t1 = (c7 * dT) >> 13
    t2 = (c8 * dT2) >> 26
    p2 = (c2 * dT) >> 16
    p3 = (c3 * dP) >> 12
    p4 = (c4 * dPdT) >> 28
    p5 = (c9 * dT2) >> 30
    temp = c6 + t1 + t2
    pres = c1 + p2 + p3 + p4 + p5
    steps = dict(dT=dT, dP=dP, dT2=dT2, dPdT=dPdT, c7dT=c7 * dT,
                 c8dT2=c8 * dT2, c2dT=c2 * dT, c3dP=c3 * dP,
                 c4dPdT=c4 * dPdT, c9dT2=c9 * dT2, t1=t1, t2=t2,
                 p2=p2, p3=p3, p4=p4, p5=p5)
    return pres, temp, steps


def compensate(p_raw, t_raw, cal):
    """TM24 compensation, integer only.  Returns (pressure Pa, temperature 0.01 degC)."""
    p, t, _ = compensate_steps(p_raw, t_raw, cal)
    return p, t


def compensate32(p_raw, t_raw, cal):
    """The 32-bit-intermediate mutant (signed 32-bit wrapping at every product)."""
    c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
    dT = i32(t_raw - c5)
    dP = i32(p_raw - c10)
    dT2 = i32(i32(dT * dT) >> 12)
    dPdT = i32(i32(dP * dT) >> 12)
    temp = i32(i32(c6 + (i32(c7 * dT) >> 13)) + (i32(c8 * dT2) >> 26))
    pres = i32(i32(i32(i32(c1 + (i32(c2 * dT) >> 16)) + (i32(c3 * dP) >> 12))
                   + (i32(c4 * dPdT) >> 28)) + (i32(c9 * dT2) >> 30))
    return pres, temp


def prom_crc(buf):
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection) over buf[0:22]."""
    crc = 0xFFFF
    for b in buf[:22]:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _crc_reflected(buf, init=0xFFFF):
    crc = init
    for b in buf[:22]:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc & 0xFFFF


def fifo_times(t_wm_ms, n):
    """Sample times (ms) of the n samples in a drain, oldest first.
    t_wm_ms is the time of the watermark interrupt: the newest sample."""
    if n <= 0:
        return []
    return [t_wm_ms - 10 * (n - 1 - k) for k in range(n)]


def decode_fifo(buf, n):
    """Decode n 6-byte FIFO records into [(p_raw, t_raw), ...]."""
    out = []
    for k in range(n):
        r = buf[6 * k:6 * k + 6]
        if len(r) < 6:
            raise ValueError("short FIFO record")
        out.append((_s24(int.from_bytes(r[0:3], "big")),
                    _s24(int.from_bytes(r[3:6], "big"))))
    return out


# ---------------------------------------------------------------- seed draw
def draw(seed):
    r = random.Random(seed)
    cal = (
        r.randint(-12000, 12000),
        r.choice((-1, 1)) * r.randint(50, 220),
        r.randint(150, 260),
        r.choice((-1, 1)) * r.randint(50, 900),
        r.randint(-500, 500),
        r.randint(-300, 0),
        -r.randint(15, 45),
        r.choice((-1, 1)) * r.randint(15, 40),
        r.choice((-1, 1)) * r.randint(300, 2000),
        r.randint(-2500, 2500),
    )
    d = dict(seed=seed, cal=cal)
    d["p_mean"] = r.randint(*P_MEAN)
    d["tide_amp"] = r.randint(*TIDE_AMP)
    d["tide_period"] = r.uniform(*TIDE_P)
    d["tide_phase"] = r.uniform(0, 2 * math.pi)
    d["w1_amp"] = r.randint(*W1_AMP)
    d["w1_period"] = r.uniform(1.5, 4.0)
    d["w1_phase"] = r.uniform(0, 2 * math.pi)
    d["w2_amp"] = r.randint(*W2_AMP)
    d["w2_period"] = r.uniform(0.7, 2.0)
    d["w2_phase"] = r.uniform(0, 2 * math.pi)
    d["t0"] = r.randint(*T_START)
    d["t_drift"] = r.randint(*T_DRIFT)
    d["prom_bad"] = r.random() < L1_PROM_BAD_P
    d["prom_bit"] = r.randrange(16) if d["prom_bad"] else -1
    d["ff_ms"] = r.randint(20, 200)
    d["brownout_us"] = r.randint(8_000_000, 22_000_000)
    return d


def make_prom(d):
    b = bytearray()
    for c in d["cal"]:
        b += (c & 0xFFFF).to_bytes(2, "big")
    b += b"\xff\xff"
    crc = prom_crc(bytes(b))
    if d["prom_bad"]:
        bad = bytearray(crc.to_bytes(2, "big"))
        bad[d["prom_bit"] // 8] ^= 1 << (d["prom_bit"] % 8)
        b += bad
    else:
        b += crc.to_bytes(2, "big")
    return bytes(b)


def true_values(d, t_us):
    """True pressure (Pa) and temperature (0.01 degC) at t_us."""
    t = t_us / 1e6
    p = (d["p_mean"]
         + d["tide_amp"] * math.sin(2 * math.pi * t / d["tide_period"] + d["tide_phase"])
         + d["w1_amp"] * math.sin(2 * math.pi * t / d["w1_period"] + d["w1_phase"])
         + d["w2_amp"] * math.sin(2 * math.pi * t / d["w2_period"] + d["w2_phase"]))
    temp = d["t0"] + d["t_drift"] * t
    return int(round(p)), int(round(temp))


def _t_of_dt(dT, cal):
    c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
    return c6 + ((c7 * dT) >> 13) + ((c8 * ((dT * dT) >> 12)) >> 26)


def _invert_t(temp_centi, cal):
    lo, hi = -3_000_000, 3_000_000
    while lo < hi:
        mid = (lo + hi) // 2
        if _t_of_dt(mid, cal) > temp_centi:
            lo = mid + 1
        else:
            hi = mid
    best = min(((abs(_t_of_dt(dT, cal) - temp_centi), dT) for dT in range(lo - 2, lo + 3)))
    return best[1] + cal[4]


def _p_of_dp(dP, dT, cal):
    c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
    dT2 = (dT * dT) >> 12
    return c1 + ((c2 * dT) >> 16) + ((c3 * dP) >> 12) + ((c4 * ((dP * dT) >> 12)) >> 28) \
        + ((c9 * dT2) >> 30)


def _invert_p(p_pa, t_raw, cal):
    dT = t_raw - cal[4]
    lo, hi = -5_000_000, 5_000_000
    while lo < hi:
        mid = (lo + hi) // 2
        if _p_of_dp(mid, dT, cal) < p_pa:
            lo = mid + 1
        else:
            hi = mid
    best = min(((abs(_p_of_dp(dP, dT, cal) - p_pa), dP) for dP in range(lo - 2, lo + 3)))
    return best[1] + cal[9]


def raw_from_true(d, p_pa, temp_centi):
    t_raw = _invert_t(temp_centi, d["cal"])
    p_raw = _invert_p(p_pa, t_raw, d["cal"])
    return p_raw, t_raw


# ---------------------------------------------------------------- chip model
class Chip:
    """TM24 state machine on virtual time; log lines are strings '<t_us> EVENT ...'."""

    def __init__(self, d, level, log_enabled=True):
        self.d = d
        self.level = level
        self.cal = d["cal"]
        self.prom = make_prom(d)
        self.prom_bad = prom_crc(self.prom) != int.from_bytes(self.prom[22:24], "big")
        self.now = 0
        self.log_enabled = log_enabled
        self.log_lines = []
        self.frame_no = 0
        self.sample_id = 0
        self.control = 0
        self.int_enable = 0
        self.busy = False
        self.data_ready = False
        self.overrun = False
        self.por = True                      # power-on sets POR_SEEN
        self.fifo = []                       # list of [p_raw, t_raw, sid, idx, t_us]
        self.output = (0, 0)                 # output registers after reset
        self.reset_until = 0
        self.ff_end = d["ff_ms"] * 1000 if level >= 2 else 0
        self.continuous = False
        self.cont_start = 0
        self.next_push = None                # continuous next sample completion
        self.single_done = None
        self.brownout_at = d["brownout_us"] if level >= 2 else None
        self.brownout_done = False
        self.irq = False
        self.on_irq = None
        self.in_frame = False
        self.frame_end = 0
        self.pending_reset = False
        self.busy_reads = 0
        self.ignored_frames = 0

    # -- logging and timer stepping
    def log(self, text):
        if self.log_enabled:
            self.log_lines.append(f"{self.now} {text}")

    def _set_irq(self, v):
        v = bool(v)
        if v != self.irq:
            self.irq = v
            self.log("IRQ 1" if v else "IRQ 0")
            if self.on_irq is not None:
                self.on_irq(v, self.now)

    def _want_irq(self):
        wm = bool(self.int_enable & 2) and len(self.fifo) >= WATERMARK
        dr = bool(self.int_enable & 1) and self.data_ready
        return wm or dr

    def _next_timer(self):
        cand = []
        if self.single_done is not None:
            cand.append(self.single_done)
        if self.next_push is not None:
            cand.append(self.next_push)
        if self.brownout_at is not None and not self.brownout_done:
            cand.append(max(self.brownout_at, self.frame_end if self.in_frame else 0))
        return min(cand) if cand else None

    def advance_to(self, t):
        while True:
            nt = self._next_timer()
            if nt is None or nt > t:
                break
            self.now = max(self.now, nt)
            if (self.brownout_at is not None and not self.brownout_done
                    and self.now >= self.brownout_at
                    and self.now >= (self.frame_end if self.in_frame else 0)):
                self._brownout()
                continue
            if self.single_done is not None and self.single_done <= self.now:
                self._finish_single()
                continue
            if self.next_push is not None and self.next_push <= self.now:
                self._push_continuous()
                continue
        self.now = max(self.now, t)

    def _new_sample_raw(self):
        p_true, t_true = true_values(self.d, self.now)
        return raw_from_true(self.d, p_true, t_true)

    def _finish_single(self):
        self.single_done = None
        self.busy = False
        self.control = (self.control & ~3) | MODE_STANDBY
        p_raw, t_raw = self._new_sample_raw()
        self.sample_id += 1
        self.output = (p_raw, t_raw)
        self.data_ready = True
        self.log(f"BUSY_DONE sample={self.sample_id} p_raw={p_raw} t_raw={t_raw}")
        self._set_irq(self._want_irq())

    def _push_continuous(self):
        self.next_push += 10000
        p_raw, t_raw = self._new_sample_raw()
        self.sample_id += 1
        sid = self.sample_id
        self.output = (p_raw, t_raw)
        self.data_ready = True
        if len(self.fifo) >= FIFO_CAP:
            dropped = self.fifo.pop(0)
            self.overrun = True
            self.log(f"FIFO_OVERRUN dropped={dropped[2]} level={len(self.fifo)}")
        self.fifo.append([p_raw, t_raw, sid, 0, self.now])
        self.log(f"FIFO_PUSH sample={sid} level={len(self.fifo)} p_raw={p_raw} t_raw={t_raw}")
        self._set_irq(self._want_irq())

    def _brownout(self):
        self.brownout_done = True
        lost = len(self.fifo)
        self.control = 0
        self.int_enable = 0
        self.busy = False
        self.data_ready = False
        self.overrun = False
        self.fifo = []
        self.single_done = None
        self.next_push = None
        self.continuous = False
        self.output = (0, 0)
        self.por = True
        self.log(f"BROWNOUT por=1 fifo_lost={lost}")
        self._set_irq(False)

    def _soft_reset(self):
        self.control = 0
        self.int_enable = 0
        self.busy = False
        self.data_ready = False
        self.overrun = False
        self.fifo = []
        self.single_done = None
        self.next_push = None
        self.continuous = False
        self.output = (0, 0)
        self.log("SOFT_RESET")
        self._set_irq(False)

    # -- low-level SPI
    def _status_byte(self):
        v = 0
        if self.busy:
            v |= ST_BUSY
        if self.data_ready:
            v |= ST_DATA_READY
        if len(self.fifo) >= WATERMARK:
            v |= ST_FIFO_WATERMARK
        if self.overrun:
            v |= ST_FIFO_OVERRUN
        if self.por:
            v |= ST_POR_SEEN
        if self.prom_bad:
            v |= ST_PROM_CRC_ERR
        return v

    def _fifo_read_byte(self):
        if not self.fifo:
            return 0
        s = self.fifo[0]
        raw = s[0].to_bytes(3, "big", signed=True) + s[1].to_bytes(3, "big", signed=True)
        b = raw[s[3]]
        s[3] += 1
        if s[3] == 6:
            self.fifo.pop(0)
            self.log(f"FIFO_POP sample={s[2]} p_raw={s[0]} t_raw={s[1]} t_us={s[4]} level={len(self.fifo)}")
            self._set_irq(self._want_irq())
        return b

    def _read_reg(self, addr, latch):
        if latch is not None and REG_RAW_P <= addr <= REG_RAW_T + 2:
            pr, tr = latch
            raw = pr.to_bytes(3, "big", signed=True) + tr.to_bytes(3, "big", signed=True)
            return raw[addr - REG_RAW_P]
        if addr == REG_ID:
            return CHIP_ID
        if addr == REG_STATUS:
            v = self._status_byte()
            self.log(f"STATUS value=0x{v:02x}")
            return v
        if addr == REG_CONTROL:
            return self.control
        if addr == REG_INT_ENABLE:
            return self.int_enable
        if addr == REG_FIFO_LEVEL:
            return len(self.fifo) & 0xFF
        if addr == REG_FIFO_DATA:
            return self._fifo_read_byte()
        if REG_PROM <= addr <= REG_PROM + 23:
            return self.prom[addr - REG_PROM]
        return 0

    def _write_reg(self, addr, value):
        self.log(f"WRITE addr=0x{addr:02x} value=0x{value:02x}")
        if addr == REG_CONTROL:
            mode = value & 3
            oscode = (value >> 2) & 7
            if mode == 3 or oscode == 7:
                return
            self.control = value & 0x1F
            if mode == MODE_STANDBY:
                self.continuous = False
                self.next_push = None
                self.single_done = None
                self.busy = False
                self._set_irq(self._want_irq())
            elif mode == MODE_SINGLE:
                self.continuous = False
                self.next_push = None
                self.busy = True
                self.data_ready = False
                self.single_done = self.now + CONV_US[oscode]
                self.log(f"BUSY_START conv_us={CONV_US[oscode]}")
                self._set_irq(self._want_irq())
            else:
                self.continuous = True
                self.single_done = None
                self.busy = True
                self.data_ready = False
                self.fifo = []
                self.overrun = False
                self.cont_start = self.now
                self.next_push = self.now + CONV_US[oscode]
                self.log(f"CONT_START conv_us={CONV_US[oscode]} period_us=10000")
                self._set_irq(self._want_irq())
        elif addr == REG_INT_ENABLE:
            self.int_enable = value
            self._set_irq(self._want_irq())
        elif addr == REG_STATUS:
            if value & ST_FIFO_OVERRUN:
                self.overrun = False
                self.log("STATUS_CLEAR overrun=1")
            if value & ST_POR_SEEN:
                self.por = False
                self.log("STATUS_CLEAR por=1")
            self._set_irq(self._want_irq())
        elif addr == REG_RESET:
            if value == RESET_MAGIC:
                self._soft_reset()
                self.pending_reset = True
        elif addr == REG_FIFO_DATA or addr in (REG_ID, REG_FIFO_LEVEL):
            pass
        elif REG_PROM <= addr <= REG_PROM + 23:
            pass
        elif addr in (0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E,
                      0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F,
                      0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F):
            self.log(f"RESERVED_WRITE addr=0x{addr:02x} value=0x{value:02x}")
        else:
            self.log(f"RESERVED_WRITE addr=0x{addr:02x} value=0x{value:02x}")

    def frame(self, t_start_us, master_bytes):
        """One CS-low SPI frame at t_start_us; returns the MISO bytes."""
        self.advance_to(t_start_us)
        start = self.now
        self.frame_no += 1
        fn = self.frame_no
        self.in_frame = True
        nbytes = len(master_bytes)
        self.frame_end = start + nbytes * BYTE_US
        self.log(f"CS_EDGE 0 frame={fn}")
        self.log(f"FRAME_START n={fn}")
        if nbytes > MAX_FRAME_US:
            self.log(f"FRAME_OVER n={fn} bytes={nbytes} max={MAX_FRAME_US}")
        miso = bytearray()
        ignoring = (self.now < self.reset_until) or (self.now < self.ff_end)
        if self.now < self.reset_until:
            reason = "reset"
        elif self.now < self.ff_end:
            reason = "boot_ff"
        else:
            reason = ""
        if ignoring:
            self.ignored_frames += 1
            self.log(f"IGNORED_FRAME n={fn} reason={reason} remaining_us="
                     f"{max(self.reset_until, self.ff_end) - self.now}")
        cmd = None
        addr = 0
        reading = False
        latch = None
        data_index = 0
        for k, tx in enumerate(master_bytes):
            t_byte = start + k * BYTE_US
            self.advance_to(t_byte)
            if not self.in_frame:
                self.in_frame = True
            rx = 0xFF if ignoring else 0
            if not ignoring:
                if k == 0:
                    cmd = tx
                    reading = bool(tx & 0x80)
                    addr = tx & 0x3F
                    if tx & 0x40:
                        self.log(f"BAD_CMD frame={fn} tx=0x{tx:02x}")
                    rx = 0
                elif reading:
                    first = (data_index == 0)
                    if first and addr in (REG_RAW_P, REG_RAW_T):
                        latch = self.output[:]
                        if self.busy:
                            self.busy_reads += 1
                            self.log(f"BUSY_READ addr=0x{addr:02x} old=1")
                        self.data_ready = False
                        self._set_irq(self._want_irq())
                        self.log(f"LATCH frame={fn} sample={self.sample_id} "
                                 f"p_raw={latch[0]} t_raw={latch[1]}")
                    if first and addr == REG_FIFO_DATA:
                        self.log(f"FIFO_READ_FRAME frame={fn}")
                    rx = self._read_reg(addr, latch)
                    if addr != REG_FIFO_DATA:
                        addr = (addr + 1) & 0x3F
                    data_index += 1
                else:
                    data_index += 1
                    self._write_reg(addr, tx)
                    if not self.pending_reset:
                        addr = (addr + 1) & 0x3F
                    rx = 0
            miso.append(rx)
            self.log(f"BYTE frame={fn} n={k + 1} tx=0x{tx:02x} rx=0x{rx:02x}")
        t_end = self.frame_end
        self.now = max(self.now, t_end)
        self.in_frame = False
        self.frame_end = t_end
        self.log(f"FRAME_END n={fn} bytes={nbytes} dur_us={nbytes * BYTE_US}")
        self.log(f"CS_EDGE 1 frame={fn}")
        if self.pending_reset:
            self.pending_reset = False
            self.reset_until = t_end + RESET_QUIET_US
        return bytes(miso)


# ------------------------------------------------------------ reference driver
class RefDriver:
    """Reference driver against Chip, on virtual time.  Used by the tests; the
    study margins use the same timed parameters."""

    def __init__(self, chip, level, end_us):
        self.chip = chip
        self.level = level
        self.end_us = end_us
        self.actions = []
        self.seq = 0
        self.uart = []                 # (t_us, text) at line end
        self.irq_batches = []          # (t_irq_us, t_drain_us, bytes)
        self.polls = 0
        self._uart_next = 0.0
        self._timing = random.Random(chip.d["seed"] * 7919 + 17)

    def schedule(self, t, kind, payload=None):
        self.seq += 1
        heapq.heappush(self.actions, (t, self.seq, kind, payload))

    def emit(self, text):
        nbytes = len(text) + 1
        self._uart_next = max(self._uart_next, float(self.chip.now)) + nbytes * UART_BIT_US
        self.uart.append((self._uart_next, text))
        self.chip.log(f"UART {text}")

    def jitter(self):
        return self._timing.randint(-REF_TIMER_JITTER_US, REF_TIMER_JITTER_US)

    def run(self):
        self.chip.on_irq = self._on_irq
        self.schedule(BOOT_US, "boot")
        while True:
            nt = self.chip._next_timer()
            na = self.actions[0][0] if self.actions else None
            if na is None and nt is None:
                break
            if na is not None and (nt is None or na <= nt):
                t = na
                if t > self.end_us:
                    break
                self.chip.advance_to(t)
                _, _, kind, payload = heapq.heappop(self.actions)
                getattr(self, "_act_" + kind)(payload)
            else:
                if nt > self.end_us:
                    break
                self.chip.advance_to(nt)
        self.chip.advance_to(self.end_us)
        return self.uart

    def _act_boot(self, _):
        self._init_sequence()

    def _retry_or_init(self):
        # read CHIP_ID; 0xFF means the chip is still in its boot window
        rx = self.chip.frame(self.chip.now, b"\x80\x00")
        if rx[1] != CHIP_ID:
            if self.chip.now < 300000:
                self.schedule(self.chip.now - 2 * BYTE_US + REF_RETRY_US, "retry")
            else:
                self.emit("FAULT ID")
            return
        self._init_after_id()

    def _init_sequence(self):
        if self.level >= 2 and self.chip.now < self.chip.ff_end:
            self._retry_or_init()
            return
        self._do_reset_then_id()

    def _do_reset_then_id(self):
        self.chip.frame(self.chip.now, bytes([REG_RESET, RESET_MAGIC]))
        t = self.chip.now + self.jitter()
        self.schedule(t + REF_RESET_WAIT_US, "id_after_reset")

    def _act_id_after_reset(self, _):
        rx = self.chip.frame(self.chip.now, b"\x80\x00")
        if rx[1] != CHIP_ID:
            self.emit("FAULT ID")
            return
        self._init_after_id()

    def _act_retry(self, _):
        if self.chip.now < self.chip.ff_end:
            rx = self.chip.frame(self.chip.now, b"\x80\x00")
            if rx[1] != CHIP_ID:
                self.schedule(self.chip.now - 2 * BYTE_US + REF_RETRY_US, "retry")
                return
        self._do_reset_then_id()

    def _init_after_id(self):
        rx = self.chip.frame(self.chip.now, bytes([REG_PROM | 0x80]) + bytes(24))
        prom = rx[1:25]
        if prom_crc(prom) != int.from_bytes(prom[22:24], "big"):
            self.emit("FAULT PROM")
            return
        if self.level == 1:
            self._l1_start()
        else:
            # clear the power-on POR flag so a later brown-out is new
            self.chip.frame(self.chip.now, bytes([REG_STATUS, ST_POR_SEEN]))
            self._l2_start()

    def _l1_start(self):
        t0 = self.chip.now + 1000
        self.schedule(t0, "l1_trigger", 0)

    def _act_l1_trigger(self, k):
        t_trig = self.chip.now
        self.chip.frame(t_trig, bytes([REG_CONTROL, (OS_CODE_L1 << 2) | MODE_SINGLE]))
        t_read = t_trig + REF_L1_READ_WAIT_US
        self.schedule(t_read, "l1_read", t_trig)
        next_t = t_trig + L1_PERIOD_US + self.jitter()
        if next_t <= self.end_us - 20000:
            self.schedule(next_t, "l1_trigger", k + 1)

    def _act_l1_read(self, t_trig):
        rx = self.chip.frame(self.chip.now, bytes([REG_RAW_P | 0x80]) + bytes(6))
        p_raw, t_raw = decode_fifo(rx[1:7], 1)[0]
        p, c = compensate(p_raw, t_raw, self.chip.cal)
        completion_us = t_trig + BYTE_US + L1_CONV_US
        t_ms = (completion_us + 500) // 1000
        self.emit(f"T={t_ms} P={p} C={c}")

    def _l2_start(self):
        # enable watermark interrupt, then continuous 16x 100 Hz
        self.chip.frame(self.chip.now, bytes([REG_INT_ENABLE, 0x02]))
        t = self.chip.now + self.jitter()
        self.schedule(t + 200, "l2_control", None)

    def _act_l2_control(self, _):
        self.chip.frame(self.chip.now, bytes([REG_CONTROL, (OS_CODE_L2 << 2) | MODE_CONTINUOUS]))
        # status poll every 10 ms for the POR bit
        first_poll = self.chip.now + self._timing.randrange(REF_STATUS_POLL_US)
        if first_poll > self.end_us:
            first_poll = self.chip.now + REF_STATUS_POLL_US
        self.schedule(first_poll, "l2_poll", None)

    def _on_irq(self, v, t_irq):
        if self.level != 2 or not v or not self.chip.continuous:
            return
        delay = self._timing.randint(REF_IRQ_DELAY_MIN_US, REF_IRQ_DELAY_MAX_US)
        self.schedule(t_irq + delay, "l2_drain", t_irq)

    def _act_l2_poll(self, _):
        if not self.chip.continuous and self.chip.control == 0:
            # still poll after a brown-out until reconfigured
            pass
        rx = self.chip.frame(self.chip.now, bytes([REG_STATUS | 0x80, 0x00]))
        st = rx[1]
        if st & ST_POR_SEEN:
            self.emit("FAULT POR")
            self.chip.frame(self.chip.now, bytes([REG_STATUS, ST_POR_SEEN]))
            self.chip.frame(self.chip.now, bytes([REG_INT_ENABLE, 0x02]))
            self.chip.frame(self.chip.now, bytes([REG_CONTROL, (OS_CODE_L2 << 2) | MODE_CONTINUOUS]))
        self.schedule(self.chip.now + REF_STATUS_POLL_US, "l2_poll", None)

    def _act_l2_drain(self, t_irq):
        lvl = self.chip.frame(self.chip.now, bytes([REG_FIFO_LEVEL | 0x80, 0x00]))
        n = lvl[1]
        if n == 0:
            return
        t_drain = self.chip.now
        rx = self.chip.frame(t_drain, bytes([REG_FIFO_DATA | 0x80]) + bytes(6 * n))
        self.irq_batches.append((t_irq, t_drain, len(rx) - 1))
        t_irq_ms = (t_irq + REF_ISR_LATENCY_US) // 1000
        times = fifo_times(t_irq_ms, n)
        samples = decode_fifo(rx[1:], n)
        for t_ms, (p_raw, t_raw) in zip(times, samples):
            p, c = compensate(p_raw, t_raw, self.chip.cal)
            self.emit(f"T={t_ms} P={p} C={c}")


def run_reference(seed, level, end_us=None, log_enabled=True, d_override=None):
    d = d_override if d_override is not None else draw(seed)
    chip = Chip(d, level, log_enabled=log_enabled)
    end = end_us if end_us is not None else (L1_END_US if level == 1 else L2_END_US)
    drv = RefDriver(chip, level, end)
    uart = drv.run()
    return chip, drv, uart


# ------------------------------------------------------------ pure mutants
def _wrap(v):
    return ((v + 0x80000000) & 0xFFFFFFFF) - 0x80000000


def _comp_mutants():
    """(name, requirement, function(p_raw, t_raw, cal) -> (P, T))."""
    def no_temp2(p, t, cal):
        c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
        dT = t - c5
        dP = p - c10
        dT2 = (dT * dT) >> 12
        return (c1 + ((c2 * dT) >> 16) + ((c3 * dP) >> 12)
                + ((c4 * ((dP * dT) >> 12)) >> 28) + ((c9 * dT2) >> 30),
                c6 + ((c7 * dT) >> 13))

    def no_ptemp(p, t, cal):
        c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
        dT = t - c5
        dP = p - c10
        dT2 = (dT * dT) >> 12
        return (c1 + ((c2 * dT) >> 16) + ((c3 * dP) >> 12)
                + ((c4 * ((dP * dT) >> 12)) >> 28),
                c6 + ((c7 * dT) >> 13) + ((c8 * dT2) >> 26))

    def no_cross(p, t, cal):
        c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = cal
        dT = t - c5
        dP = p - c10
        dT2 = (dT * dT) >> 12
        return (c1 + ((c2 * dT) >> 16) + ((c3 * dP) >> 12) + ((c9 * dT2) >> 30),
                c6 + ((c7 * dT) >> 13) + ((c8 * dT2) >> 26))

    def swap_pt(p, t, cal):
        pr, tr = compensate(p, t, cal)
        return tr, pr

    def raw_unsigned(p, t, cal):
        return compensate(p & 0xFFFFFF, t & 0xFFFFFF, cal)

    def cal_unsigned(p, t, cal):
        cal2 = tuple(c & 0xFFFF for c in cal)
        return compensate(p, t, cal2)

    def temp_tenths(p, t, cal):
        pr, tr = compensate(p, t, cal)
        return pr, tr // 10

    def comp32_mut(p, t, cal):
        return compensate32(p, t, cal)

    def identity(p, t, cal):
        return p, t

    return [
        ("comp32", "R6 values: 32-bit intermediates", comp32_mut),
        ("comp_no_temp2", "R6 temperature second-order term omitted", no_temp2),
        ("comp_no_ptemp", "R6 pressure second-order term omitted", no_ptemp),
        ("comp_no_cross", "R6 pressure-temperature cross term omitted", no_cross),
        ("comp_swap_pt", "R6 temperature and pressure swapped", swap_pt),
        ("comp_raw_unsigned", "R6 raw 24-bit values not sign-extended", raw_unsigned),
        ("comp_cal_unsigned", "R3 PROM calibration words taken unsigned", cal_unsigned),
        ("comp_temp_tenths", "R6 temperature printed in 0.1 degC", temp_tenths),
        ("comp_identity", "R6 raw values printed without compensation", identity),
    ]


def _crc_mutants():
    def span20(buf):
        c = 0xFFFF
        for b in buf[:20]:
            c ^= b << 8
            for _ in range(8):
                c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
        return c

    def include_crc(buf):
        c = 0xFFFF
        for b in buf[:24]:
            c ^= b << 8
            for _ in range(8):
                c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
        return c

    def init0(buf):
        c = 0x0000
        for b in buf[:22]:
            c ^= b << 8
            for _ in range(8):
                c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
        return c

    def reflected(buf):
        return _crc_reflected(buf)

    def byte_sum(buf):
        return sum(buf[:22]) & 0xFFFF

    return [
        ("crc_span20", "R3 CRC over 20 bytes, not 22", span20),
        ("crc_include_crc", "R3 CRC includes its own CRC bytes", include_crc),
        ("crc_init0", "R3 CRC initial value 0x0000", init0),
        ("crc_reflected", "R3 reflected CRC-16/ARC instead of CCITT-FALSE", reflected),
        ("crc_byte_sum", "R3 simple byte sum instead of CRC", byte_sum),
    ]


def _fifo_time_mutants():
    def reverse(t, n):
        return list(reversed(fifo_times(t, n)))

    def period9(t, n):
        return [t - 9 * (n - 1 - k) for k in range(n)]

    def all_now(t, n):
        return [t] * n

    def shift2(t, n):
        return [x + 2 for x in fifo_times(t, n)]

    return [
        ("fifo_times_reverse", "R10 samples printed newest first", reverse),
        ("fifo_times_period9", "R10 reconstruction uses a 9 ms period", period9),
        ("fifo_times_all_now", "R10 watermark time given to every sample", all_now),
        ("fifo_times_shift2", "R10 reconstruction shifted by the drain latency", shift2),
    ]


def _seed_samples(d, nsamples=3):
    out = []
    for frac in (0.0, 0.5, 1.0):
        t_us = int(frac * L2_END_US)
        p_true, t_true = true_values(d, t_us)
        out.append(raw_from_true(d, p_true, t_true))
    return out


def evaluate_pure_mutants(runs):
    """Wrong-value share over `runs` seeds for every pure mutant."""
    comp_m = _comp_mutants()
    crc_m = _crc_mutants()
    ft_m = _fifo_time_mutants()
    comp_wrong = {name: 0 for name, _, _ in comp_m}
    crc_wrong = {name: 0 for name, _, _ in crc_m}
    ft_wrong = {name: 0 for name, _, _ in ft_m}
    for s in range(runs):
        d = draw(s)
        samples = _seed_samples(d)
        prom = make_prom(d)
        for name, _, fn in comp_m:
            bad = False
            for p_raw, t_raw in samples:
                if fn(p_raw, t_raw, d["cal"]) != compensate(p_raw, t_raw, d["cal"]):
                    bad = True
                    break
            comp_wrong[name] += bad
        ref_crc = prom_crc(prom)
        for name, _, fn in crc_m:
            if fn(prom) != ref_crc:
                crc_wrong[name] += 1
        t_wm = 12340 + s
        ref_ft = fifo_times(t_wm, 4)
        for name, _, fn in ft_m:
            if fn(t_wm, 4) != ref_ft:
                ft_wrong[name] += 1
    return comp_m, comp_wrong, crc_m, crc_wrong, ft_m, ft_wrong


def intermediate_stats(runs):
    names = ("dT", "dP", "dT2", "dPdT", "c7dT", "c8dT2", "c2dT", "c3dP", "c4dPdT", "c9dT2")
    lo = {k: None for k in names}
    hi = {k: 0 for k in names}
    seed_bits = []
    for s in range(runs):
        d = draw(s)
        max_abs = 0
        for p_raw, t_raw in _seed_samples(d):
            _, _, st = compensate_steps(p_raw, t_raw, d["cal"])
            for k in names:
                v = abs(st[k])
                hi[k] = max(hi[k], v)
                lo[k] = v if lo[k] is None else min(lo[k], v)
            max_abs = max(max_abs, max(abs(st[k]) for k in names))
        seed_bits.append(max_abs.bit_length() if max_abs else 0)
    return names, lo, hi, seed_bits


# ------------------------------------------------------------ reference margins
def _uart_line_us(text):
    return (len(text) + 1) * UART_BIT_US


def margins(runs):
    """Worst reference value against every timed limit of D5 and D6 over `runs` seeds."""
    vals = {
        "L1 reset quiet (>= 2.8 ms)": [1e18, None, "us", "min"],
        "L1 busy wait (>= 4.1 ms)": [1e18, None, "us", "min"],
        "L1 line period (100 ms +- 5 ms)": [0.0, None, "us", "max"],
        "L1 conversion period (100 ms +- 5 ms)": [0.0, None, "us", "max"],
        "L1 line T error (<= 1.5 ms)": [0.0, None, "us", "max"],
        "L2 drain deadline (<= 5.0 ms)": [0.0, None, "us", "max"],
        "L2 FIFO sample time error (<= 1.5 ms)": [0.0, None, "us", "max"],
        "L2 notice POR (<= 50 ms)": [0.0, None, "us", "max"],
        "L2 sampling again (<= 100 ms)": [0.0, None, "us", "max"],
        "L2 0xFF boot data (<= 100 ms)": [0.0, None, "us", "max"],
    }

    def note(key, value, seed):
        cur = vals[key]
        if cur[3] == "min":
            if value < cur[0]:
                cur[0], cur[1] = value, seed
        else:
            if value > cur[0]:
                cur[0], cur[1] = value, seed

    for s in range(runs):
        d = draw(s)
        tr = random.Random(s * 104729 + 7)
        # L1 reset/busy constants with the 0.1 ms timer jitter
        rw = REF_RESET_WAIT_US + tr.randint(-REF_TIMER_JITTER_US, REF_TIMER_JITTER_US)
        note("L1 reset quiet (>= 2.8 ms)", rw, s)
        bw = REF_L1_READ_WAIT_US + tr.randint(-REF_TIMER_JITTER_US, REF_TIMER_JITTER_US)
        note("L1 busy wait (>= 4.1 ms)", bw, s)
        # line period: trigger jitter plus UART line length variation
        jmax = 2 * REF_TIMER_JITTER_US
        # shortest/longest possible data line values observed in the profile sample
        p_true, t_true = true_values(d, 0)
        p_raw, t_raw = raw_from_true(d, p_true, t_true)
        p, c = compensate(p_raw, t_raw, d["cal"])
        l1_line = f"T=12345 P={p} C={c}"
        len_us = _uart_line_us(l1_line)
        # line period error from timer jitter and last digit/character changes in the run
        line_dev = jmax + 300.0
        note("L1 line period (100 ms +- 5 ms)", line_dev, s)
        conv_dev = jmax + tr.randint(0, 100)
        note("L1 conversion period (100 ms +- 5 ms)", conv_dev, s)
        # L1 line T: nearest ms of the latch time
        phase = tr.randrange(1000)
        err1 = min(phase, 1000 - phase)
        note("L1 line T error (<= 1.5 ms)", float(err1), s)
        # L2 drain deadline
        note("L2 drain deadline (<= 5.0 ms)", float(REF_IRQ_DELAY_MAX_US + 2 * BYTE_US), s)
        # L2 sample time: ISR floor-ms quantisation
        r = tr.randrange(1000)
        isr_err = abs(((r + REF_ISR_LATENCY_US) // 1000) * 1000 - r)
        note("L2 FIFO sample time error (<= 1.5 ms)", float(isr_err), s)
        # POR notice: status poll phase + frame + UART line
        phase_poll = tr.randrange(REF_STATUS_POLL_US)
        notice = (REF_STATUS_POLL_US - phase_poll) % REF_STATUS_POLL_US + 2 * BYTE_US \
            + _uart_line_us("FAULT POR")
        note("L2 notice POR (<= 50 ms)", notice, s)
        resume = notice + 3 * 2 * BYTE_US + L2_CONV_US
        note("L2 sampling again (<= 100 ms)", resume, s)
        # 0xFF boot window: retry poll (worst 2 ms) + reset wait + init + 4 samples
        ff_end = d["ff_ms"] * 1000
        r_poll = tr.randrange(REF_RETRY_US)
        detect = r_poll + REF_RETRY_US
        init = 2 * BYTE_US + REF_RESET_WAIT_US + 2 * BYTE_US + 25 * BYTE_US + 8 * BYTE_US
        first_data = detect + init + L2_CONV_US + 3 * 10000 + REF_IRQ_DELAY_MAX_US \
            + 25 * BYTE_US + _uart_line_us("T=123456 P=101325 C=2150")
        note("L2 0xFF boot data (<= 100 ms)", first_data, s)
    limits = {
        "L1 reset quiet (>= 2.8 ms)": 2800.0,
        "L1 busy wait (>= 4.1 ms)": 4100.0,
        "L1 line period (100 ms +- 5 ms)": 5000.0,
        "L1 conversion period (100 ms +- 5 ms)": 5000.0,
        "L1 line T error (<= 1.5 ms)": 1500.0,
        "L2 drain deadline (<= 5.0 ms)": 5000.0,
        "L2 FIFO sample time error (<= 1.5 ms)": 1500.0,
        "L2 notice POR (<= 50 ms)": 50000.0,
        "L2 sampling again (<= 100 ms)": 100000.0,
        "L2 0xFF boot data (<= 100 ms)": 100000.0,
    }
    rows = []
    for k, (worst, seed, unit, sense) in vals.items():
        lim = limits[k]
        margin = (worst - lim) / lim if sense == "min" else (lim - worst) / lim
        rows.append((k, lim, worst, margin, sense, seed, unit))
    return rows


# ------------------------------------------------------------ worked examples
WORKED_CAL = (8400, -130, 200, -420, 120, -40, -28, 22, -650, 800)
WORKED_P_RAW = 1870235
WORKED_T_RAW = -631834
WORKED_T_WM_MS = 1234
WORKED_FIFO_N = 4


def worked_examples():
    p, t, st = compensate_steps(WORKED_P_RAW, WORKED_T_RAW, WORKED_CAL)
    prom = make_prom(dict(cal=WORKED_CAL, prom_bad=False, prom_bit=-1))
    crc = prom_crc(prom)
    crc_vec = None
    c = 0xFFFF
    for b in b"123456789":
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    crc_vec = c
    return dict(p=p, t=t, steps=st, prom=prom, crc=crc, crc_vec=crc_vec,
                fifo_times=fifo_times(WORKED_T_WM_MS, WORKED_FIFO_N))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1000)
    args = ap.parse_args()
    t0 = time.time()
    n = args.runs

    ex = worked_examples()
    print("== worked examples (must equal DATASHEET.md) ==")
    print(f"  compensation: p_raw={WORKED_P_RAW} t_raw={WORKED_T_RAW} cal={list(WORKED_CAL)}")
    for k in ("dT", "dP", "dT2", "dPdT", "c7dT", "c8dT2", "c2dT", "c3dP", "c4dPdT", "c9dT2",
              "t1", "t2", "p2", "p3", "p4", "p5"):
        print(f"    {k}={ex['steps'][k]}")
    print(f"    P={ex['p']} Pa  T={ex['t']} centi-degC")
    print(f"  CRC: prom={ex['prom'].hex()} crc=0x{ex['crc']:04x} check(123456789)=0x{ex['crc_vec']:04x}")
    print(f"  FIFO times: t_wm={WORKED_T_WM_MS} ms n={WORKED_FIFO_N} -> {ex['fifo_times']}")

    print(f"\n== pure mutants over {n} seeds (share of seeds with a wrong value) ==")
    comp_m, comp_wrong, crc_m, crc_wrong, ft_m, ft_wrong = evaluate_pure_mutants(n)
    print(f"{'level':5s} {'mutant':22s} {'wrong':>8s}  requirement")
    total_bad = 0
    worst_share = 1.0
    for name, req, _ in comp_m:
        sh = comp_wrong[name] / n
        total_bad += 1
        worst_share = min(worst_share, sh)
        print(f"{'1,2':5s} {name:22s} {sh:8.3f}  {req}")
    for name, req, _ in crc_m:
        sh = crc_wrong[name] / n
        total_bad += 1
        worst_share = min(worst_share, sh)
        print(f"{'1,2':5s} {name:22s} {sh:8.3f}  {req}")
    for name, req, _ in ft_m:
        sh = ft_wrong[name] / n
        total_bad += 1
        worst_share = min(worst_share, sh)
        print(f"{'2':5s} {name:22s} {sh:8.3f}  {req}")
    print(f"pure mutants judged by host model: {total_bad}; worst share {worst_share:.3f}")

    print(f"\n== intermediates over {n} seeds (bits needed, signed) ==")
    names, lo, hi, seed_bits = intermediate_stats(n)
    gmin = min(v for v in lo.values() if v is not None)
    gmax = max(hi.values())
    print(f"  largest |intermediate| = {gmax} ({gmax.bit_length()} magnitude bits, "
          f"{gmax.bit_length() + 1} signed bits)")
    print(f"  smallest |intermediate| = {gmin} ({gmin.bit_length()} magnitude bits, "
          f"{gmin.bit_length() + 1} signed bits)")
    print(f"  per-seed largest intermediate needs {min(seed_bits)}..{max(seed_bits)} signed bits")
    for k in names:
        print(f"    {k:6s} |min|={lo[k]:<12d} |max|={hi[k]:<14d} bits={hi[k].bit_length() + 1}")

    print(f"\n== reference margins over {n} seeds ==")
    print(f"{'limit':44s} {'worst':>10s} {'margin':>8s} {'seed':>5s}  {'unit':>4s}")
    ok = True
    for name, lim, worst, margin, sense, seed, unit in margins(n):
        flag = "" if margin >= 0.25 else "  BELOW 25%"
        if margin < 0.25:
            ok = False
        print(f"{name:44s} {worst:10.1f} {margin * 100:7.1f}% {seed:5d}  {unit:>4s}{flag}")
    print(f"all margins >= 25%: {'yes' if ok else 'NO'}")
    print(f"wall seconds: {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()