#!/usr/bin/env python3
"""UndaVerde host model: four signal controllers on one RS-485 corridor.

  python corridor.py --runs 1000 [--first 1]
  python corridor.py plan --seed N --level L --out DIR    what the twin plays
  python corridor.py judge --seed N --level L DIR         judge a directory of logs
                                                          (exit 0 pass, 1 fail, 3 void)

The plant has four STM32F4 controllers (same ELF, strap id 0..3), one trusted
signal-head model per controller (lamps<i>.log, button with contact bounce,
fault feedback line, straps), an RS-485 hub (bus.log) and a trusted corridor
centre node (centre.log).  Everything runs on the host in virtual microseconds;
the reference controller is a Python state machine built from the same pure
functions the participant writes.  Times in the statement and in this file are
bench milliseconds: the bench runs ten times faster than the street.
"""
import argparse
import heapq
import math
import random
import sys
import time
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import logparse  # noqa: E402

# ============================================================ named constants
# Bench time: 1 bench ms = 10 street ms.
BENCH_SCALE = 10
# Statement timing (street -> bench ms).
YELLOW_MS = 300              # 3 s street
ALL_RED_MS = 100             # 1 s street
MIN_GREEN_MS = 1000          # 10 s street
INTERRUPT_MIN_GREEN_MS = 1300  # design margin above the 1000 ms rule before a cut
WALK_MS = 300                # 3 s street
WALK_SPEED_MM_S = 1200       # 1.2 m/s street = 12 mm per bench ms
FLASH_PERIOD_MS = 100        # 1 Hz on the street: 50 on / 50 off
FLASH_HALF_MS = FLASH_PERIOD_MS // 2
STARTUP_FLASH_MS = 1500      # 15 s street
STARTUP_ALLRED_MS = 500      # 5 s street
SYNC_PERIOD_MS = 1000        # corridor SYNC every 1000 bench ms
FAULT_LINE_DEBOUNCE_MS = 0
MAX_ADJ_PPM = 600            # stated maximum rate correction
MAX_CYCLE_CHANGE_MS = 6      # stated maximum cycle-length change per cycle
SILENCE_TIMEOUT_MS = 2500    # longer than 2.5 SYNC intervals means loss
GREEN_WAVE_LEAD_MS = 2       # plan offset lead for the wave (20 ms street)
GREEN_WAVE_MIN_FRAC = 0.75   # observed band >= 75 % of the plan's main green
CORRIDOR_OFFSET_TOL_MS = 5   # cycle start at offset +- 5 bench ms
# R9 lets controller 0 be 5 ms early and another one 5 ms late; the plan's lead takes 2 ms of that.
GREEN_WAVE_START_MS = 2 * CORRIDOR_OFFSET_TOL_MS - GREEN_WAVE_LEAD_MS
TOL_CYCLE_MS = 20            # level 1 cycle length tolerance
TOL_SPLIT_MS = 30            # level 1 green split tolerance
TOL_YELLOW_MS = 15           # 300 +- 15
TOL_ALLRED_MS = 10           # 100 +- 10
TOL_WALK_MS = 15
TOL_CLEAR_MS = 10
PREEMPT_RESPONSE_MS = 2500   # commanded green within 2.5 bench s
PLAN_CHANGE_CYCLES = 2       # new plan reached within two new cycles
RECOVERY_CYCLES = 2          # back in the wave within two cycles of release
FAULT_RESPONSE_MS = 200      # fail-safe flash within 200 bench ms
FLASH_MIN_MS = 50
FLASH_MAX_MS = 200           # stated flash period window (100 +- factor 2)
STARTUP_FLASH_MIN_MS = 1000
STARTUP_FLASH_MAX_MS = 2500
STARTUP_ALLRED_MIN_MS = 300
STARTUP_ALLRED_MAX_MS = 800
RANGE_TOL_MS = 5             # stated: allowed beyond each end of the start-up and flash ranges (and under R4), so that a
                             # design set to an end passes on a clock 300 ppm off and a 1 ms loop

# Firmware / plant delays.  Each is named as D9 requires.
TICK_US = 500                 # measured (TRUSTED.md: Zephyr sleeps end on 500 us tick)
WORK_ITEM_US = 3              # measured (TRUSTED.md: workqueue item runs 3 us after IRQ)
IRQ_QUANTUM_US = 100          # measured (drv01-q3c: 101 us raise-to-read latency)
FRAME_REACTION_US = IRQ_QUANTUM_US + WORK_ITEM_US   # measured components, 103 us
FAULT_REACTION_US = 0         # assumed, step 1 measures (fault line to handler; 0 in host model)
UART_TX_US = 0                # measured (TRUSTED.md: UART output costs no virtual time)
LAMP_WRITE_US = 3             # assumed, step 1 measures (GPIO write to logged edge)
FW_BOOT_US = 10000            # assumed, step 1 measures (reset vector to first GPIO write)
CONTROL_LOOP_US = 1000        # assumed, step 1 measures (control loop period, 1 bench ms)
DEBOUNCE_MS = 25              # design choice: contact stable window (bounce <= 20 ms)
DEBOUNCE_US = DEBOUNCE_MS * 1000
EDGE_GAP_US = 1000            # two contact edges: more than a 400 us twin quantum after lateness
PRESS_HOLD_MS = 120           # assumed, step 1 measures (button press duration)
BOOT_ALIVE_US = 500_000       # assumed, step 1 measures (centre first SYNC at 500 bench ms)
MAX_FRAME_PAYLOAD = 16

# Run lengths in virtual seconds (= bench 1000 ms units of virtual time).
# Levels add up: 1 the local cycle, 2 adds the corridor (SYNC, grid, wave, silence, lamp fault and
# RESET), 3 adds the plan change and the emergency preemption.
LEVELS = (1, 2, 3)
L1_END_US = 60_000_000
L2_END_US = 65_000_000
L3_END_US = 90_000_000
END_US = {1: L1_END_US, 2: L2_END_US, 3: L3_END_US}
# Level 2 plays level 3's schedule with silence, fault and RESET this much earlier and no PLAN,
# PREEMPT or RELEASE; its bad and foreign frames fall in the window before L2_INJECT_END_MS.
L2_SHIFT_MS = 25_000
L2_INJECT_END_MS = 43_000

# Aspect bit masks (eight outputs per signal head).
MAIN_R, MAIN_Y, MAIN_G = 1, 2, 4
CROSS_R, CROSS_Y, CROSS_G = 8, 16, 32
PED_R, PED_G = 64, 128
ALL_RED = MAIN_R | CROSS_R | PED_R
ALL_YELLOW = MAIN_Y | CROSS_Y
FLASH_ON = ALL_YELLOW
FLASH_OFF = 0
GROUPS = (
    (MAIN_R, MAIN_Y, MAIN_G, "MAIN"),
    (CROSS_R, CROSS_Y, CROSS_G, "CROSS"),
    (PED_R, 0, PED_G, "PED"),
)

# Frame format: ADDR(1) TYPE(1) LEN(1) PAYLOAD(LEN) CRC16(2, big endian).
ADDR_CENTRE = 0x00
ADDR_BROADCAST = 0x0F
NODE_ADDR = (0x10, 0x11, 0x12, 0x13)
TYPE_SYNC = 0x01
TYPE_PLAN = 0x02
TYPE_PREEMPT = 0x03
TYPE_RELEASE = 0x04
TYPE_RESET = 0x05
TYPE_STATUS = 0x06
MAX_FRAME_LEN = 3 + MAX_FRAME_PAYLOAD + 2


# ============================================================ pure functions
def clearance_ms(width_mm):
    """Flashing-green pedestrian clearance in bench ms for a crossing width.

    width_mm is in street millimetres; 1.2 m/s street and the 10x bench clock
    give width_mm / 12 bench ms (rounded up).
    """
    return (width_mm + 11) // 12


def crc16_ccitt_false(data):
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def build_frame(addr, ftype, payload=b""):
    if len(payload) > MAX_FRAME_PAYLOAD:
        raise ValueError("payload too long")
    body = bytes([addr & 0xFF, ftype & 0xFF, len(payload)]) + bytes(payload)
    return body + crc16_ccitt_false(body).to_bytes(2, "big")


@lru_cache(maxsize=4096)
def parse_frame(buf):
    """Return (addr, type, payload) or None if length/CRC is wrong."""
    if len(buf) < 5 or len(buf) > MAX_FRAME_LEN:
        return None
    n = buf[2]
    if len(buf) != 3 + n + 2:
        return None
    body = buf[:3 + n]
    crc = int.from_bytes(buf[3 + n:], "big")
    if crc16_ccitt_false(body) != crc:
        return None
    return (buf[0], buf[1], bytes(buf[3:3 + n]))


def encode_plan(plan):
    """PLAN payload: cycle u16, main u16, four offsets u16 (bench ms)."""
    vals = [plan["cycle"], plan["main"]] + list(plan["offsets"])
    out = bytearray()
    for v in vals:
        out += (int(v) & 0xFFFF).to_bytes(2, "big")
    return bytes(out)


def decode_plan(payload):
    if len(payload) != 12:
        return None
    vals = [int.from_bytes(payload[i:i + 2], "big") for i in range(0, 12, 2)]
    cycle, main = vals[0], vals[1]
    if cycle < 100 or main < 0 or main >= cycle:
        return None
    return {"cycle": cycle, "main": main, "cross": cycle - main - YELLOW_MS * 2 - ALL_RED_MS * 2,
            "offsets": vals[2:6]}


def offset_for_travel(travel_ms, cycle_ms):
    """Plan offset from the progression travel time, with the 2 ms wave lead."""
    if travel_ms <= 0:
        return 0
    return (int(math.floor(travel_ms)) - GREEN_WAVE_LEAD_MS) % cycle_ms


def corridor_phase(corridor_ms, offset_ms, cycle_ms):
    """Position in the plan cycle [0, cycle_ms): 0 is the start of MAIN green."""
    return (corridor_ms - offset_ms) % cycle_ms


def slew_ppm(phase_err_ms, gain=200, cap=MAX_ADJ_PPM):
    """Bounded rate correction in ppm for a phase error in bench ms."""
    v = int(round(-phase_err_ms * gain))
    if v > cap:
        return cap
    if v < -cap:
        return -cap
    return v


def phase_durations(plan):
    return {
        "G_MAIN": max(0, plan["main"]),
        "Y_MAIN": YELLOW_MS,
        "AR_MAIN": ALL_RED_MS,
        "G_CROSS": max(0, plan["cross"]),
        "Y_CROSS": YELLOW_MS,
        "AR_CROSS": ALL_RED_MS,
    }


def ped_served_at_cross(pending_count):
    return pending_count > 0


def seq_step(phase, elapsed_ms, pending_count, plan, width_mm, ped_elapsed_ms=None,
             preempt=None):
    """Pure phase sequencer for normal cycling.

    phase is one of G_MAIN, Y_MAIN, AR_MAIN, G_CROSS, Y_CROSS, AR_CROSS.
    Returns (next_phase_or_None, request_consumed).
    """
    d = phase_durations(plan)
    want = d.get(phase, 0)
    if phase == "G_CROSS":
        # ped phase runs at the start of CROSS green, if a request is pending
        pass
    if elapsed_ms < want:
        return (None, 0)
    order = {
        "G_MAIN": "Y_MAIN",
        "Y_MAIN": "AR_MAIN",
        "AR_MAIN": "G_CROSS",
        "G_CROSS": "Y_CROSS",
        "Y_CROSS": "AR_CROSS",
        "AR_CROSS": "G_MAIN",
    }
    nxt = order.get(phase)
    consumed = 1 if (nxt == "G_CROSS" and ped_served_at_cross(pending_count)) else 0
    return (nxt, consumed)


def seq_aspects(phase, elapsed_ms, ped_mode, flash_on, preempt_group=None,
                ped_walk_ms=WALK_MS, ped_clear_ms=0):
    """Lamp mask for a phase. ped_mode: 0 none, 1 walk, 2 flashing clearance."""
    if phase == "G_MAIN":
        return MAIN_G | CROSS_R | PED_R
    if phase == "Y_MAIN":
        return MAIN_Y | CROSS_R | PED_R
    if phase in ("AR_MAIN", "AR_CROSS", "WAIT_ALIGN", "ALLRED_START"):
        return ALL_RED
    if phase == "G_CROSS":
        if ped_mode == 1:
            return CROSS_G | MAIN_R | PED_G
        if ped_mode == 2:
            return CROSS_G | MAIN_R | (PED_G if flash_on else 0)
        return CROSS_G | MAIN_R | PED_R
    if phase == "Y_CROSS":
        return CROSS_Y | MAIN_R | PED_R
    if phase in ("FLASH_START", "FAIL_FLASH"):
        return FLASH_ON if flash_on else FLASH_OFF
    if phase == "PREEMPT_G":
        if preempt_group == 1:      # CROSS
            return CROSS_G | MAIN_R | PED_R
        return MAIN_G | CROSS_R | PED_R
    return ALL_RED


# ------------------------------------------------------------ static checks
def conflict_pair(mask):
    """Return True if mask contains a conflicting green/yellow combination."""
    m_g, m_y = bool(mask & MAIN_G), bool(mask & MAIN_Y)
    c_g, c_y = bool(mask & CROSS_G), bool(mask & CROSS_Y)
    p_g = bool(mask & PED_G)
    if (mask & (MAIN_G | MAIN_Y)).bit_count() > 1:
        return True
    if (mask & (CROSS_G | CROSS_Y)).bit_count() > 1:
        return True
    if (m_g or m_y) and (c_g or c_y):
        return True
    if p_g and (m_g or m_y):
        return True
    if m_g and p_g:
        return True
    return False


def group_dark(mask, allow_flash=False, ped_flash=False):
    """Groups that show no aspect at all."""
    dark = []
    for r, y, g, name in GROUPS:
        on = bool(mask & (r | y | g))
        if allow_flash and name != "PED":
            continue
        if allow_flash and name == "PED" and not on:
            continue
        if ped_flash and name == "PED":
            continue
        if not on:
            dark.append(name)
    return dark


# ============================================================ draw (D3)
def _make_plan(rng, width_mms):
    cycle = rng.randint(6000, 10000)
    frac = rng.uniform(0.25, 0.35)
    main = int(round(cycle * frac))
    # keep CROSS green long enough for walk + clearance + margin
    for _ in range(20):
        cross = cycle - main - 2 * YELLOW_MS - 2 * ALL_RED_MS
        if cross >= 100 + WALK_MS + max(clearance_ms(w) for w in width_mms) + 80:
            break
        main -= 50
    legs = [rng.uniform(100, 240) for _ in range(3)]   # metres, street
    # progression at 50 km/h = 13.8889 m/s street; bench ms per metre = 7.2
    travel_ms = [0.0]
    for d in legs:
        travel_ms.append(travel_ms[-1] + d * 7.2)
    offsets = [offset_for_travel(tr, cycle) for tr in travel_ms]
    return {"cycle": cycle, "main": main, "cross": cross,
            "offsets": offsets, "travel_ms": travel_ms,
            "legs": legs}


def _bounce_edges(rng, t_ms):
    """Contact edges (t_ms + offset, level) for one press, ending pressed."""
    span = rng.uniform(5, 20)
    n = rng.randint(3, 6)
    edges = [(t_ms, 1)]
    t = 0.0
    level = 1
    for i in range(n):
        t += rng.uniform(1.0, span / max(1, n - 1)) if i < n - 1 else max(0.5, span - t)
        level ^= 1
        if t <= span:
            edges.append((t_ms + t, level))
    edges.sort()
    # collapse duplicates and make sure the final level is pressed (1)
    out = []
    last = None
    for tt, lv in edges:
        if last is not None and lv == last:
            continue
        out.append((int(round(tt * 1000)), lv))
        last = lv
    if out and out[-1][1] == 0:
        out.append((out[-1][0] + EDGE_GAP_US, 1))
    if not out:
        out = [(int(t_ms * 1000), 1)]
    return _space_edges(out, span), span


def _space_edges(edges, span_ms):
    """Keep edges at least EDGE_GAP_US apart, inside the span where they fit; same levels."""
    times = [t for t, _ in edges]
    for i in range(1, len(times)):
        times[i] = max(times[i], times[i - 1] + EDGE_GAP_US)
    end = times[0] + max(int(span_ms * 1000), EDGE_GAP_US * (len(times) - 1))
    for i in range(len(times) - 1, 0, -1):
        times[i] = min(times[i], end)
        end = times[i] - EDGE_GAP_US
    return [(t, lv) for t, (_, lv) in zip(times, edges)]


def draw(seed, level=3):
    """The stimulus of one seed. Level 2's schedule is derived from level 3's (L2_SHIFT_MS);
    level 1 reads the presses and clocks only, which are the same at every level."""
    rng = random.Random(seed)
    widths = [rng.randint(6000, 13000) for _ in range(4)]
    plans = [_make_plan(rng, widths) for _ in range(2)]  # old and plan-change
    clocks = []
    for i in range(4):
        sign = -1 if rng.random() < 0.5 else 1
        clocks.append(sign * rng.randint(150, 300))
    # level 2 fault schedule
    base = plans[0]
    newp = plans[1]
    # preemption: during pedestrian clearance of node k under base plan
    k = rng.randrange(4)
    clear_k = clearance_ms(widths[k])
    cross_start_k = base["offsets"][k] + base["main"] + YELLOW_MS + ALL_RED_MS
    # first cross_start_k + k*cycle >= 16000
    c = cross_start_k
    if c < 14000:
        c += ((14000 - c + base["cycle"] - 1) // base["cycle"]) * base["cycle"]
    preempt_t = c + WALK_MS + clear_k // 2
    preempt_group = 1 if rng.random() < 0.35 else 0   # 0 MAIN, 1 CROSS
    preempt_dur = rng.randint(4000, 6000)
    plan_change_t = rng.randint(44000, 45000)
    silence_start = rng.randint(60000, 62000)
    silence_dur = rng.randint(6000, 8000)
    fault_seed = True
    fault_t = rng.randint(81000, 82000)
    fault_group = rng.randrange(2)
    reset_t = fault_t + rng.randint(4000, 4500)
    # injected bad-CRC and foreign frames (RESET, no effect if ignored)
    inject = []
    for _ in range(4):
        inject.append((rng.randint(14000, 68000), "badcrc"))
    for _ in range(4):
        inject.append((rng.randint(14000, 68000), "foreign"))
    inject.sort()
    nodes = []
    for i in range(4):
        # pedestrian presses: sparse random ones plus two guaranteed ones
        presses = []
        cyc = plans[0]["cycle"]
        # guaranteed press during a pedestrian clearance (lost-request mutant)
        cross_start = base["offsets"][i] + base["main"] + YELLOW_MS + ALL_RED_MS
        while cross_start < 14000:
            cross_start += cyc
        t_lost = cross_start + WALK_MS + clearance_ms(widths[i]) // 2
        # the single setup press starts the walk at cross_start whose clearance t_lost lands in;
        # on node k it is also the preemption clearance press (preempt_t == t_lost)
        t_setup = cross_start - 250
        if i == k:      # the preemption clearance press
            t_pre_press = t_setup
        else:
            t_pre_press = None
        # HOLD: random presses, spaced, away from the guaranteed presses and preemption
        busy = [(t_lost - cyc - 1, t_lost + cyc + 1),
                (t_setup - cyc - 1, t_setup + cyc + 1),
                (preempt_t - 800, preempt_t + preempt_dur + base["cycle"] + 800)]
        if t_pre_press is not None:
            busy.append((t_pre_press - cyc - 1, t_pre_press + cyc + 1))
        n_rand = rng.randint(3, 5)
        tries = 0
        while len(presses) < n_rand and tries < 300:
            tries += 1
            tp = rng.uniform(4000, 42000)
            if any(a <= tp <= b for a, b in busy):
                continue
            if any(abs(tp - q) < cyc + 500 for q in presses):
                continue
            presses.append(tp)
        presses.append(t_lost)
        presses.append(t_setup)
        presses.sort()
        press_records = []
        for tp in presses:
            edges, span = _bounce_edges(rng, tp)
            press_records.append({"t_us": int(round(tp * 1000)),
                                  "edges": edges,
                                  "bounce_ms": span,
                                  "hold_ms": PRESS_HOLD_MS})
        nodes.append({"width_mm": widths[i], "clock_ppm": clocks[i],
                      "presses": press_records})
    if level == 2:
        silence_start -= L2_SHIFT_MS
        fault_t -= L2_SHIFT_MS
        reset_t -= L2_SHIFT_MS
        inject = [(14000 + (t - 14000) * (L2_INJECT_END_MS - 14000) // 54000, k) for t, k in inject]
    return {
        "seed": seed, "plans": plans, "base": base, "new": newp,
        "nodes": nodes, "preempt_node": k,
        "preempt_t_ms": preempt_t, "preempt_group": preempt_group,
        "preempt_dur_ms": preempt_dur,
        "plan_change_t_ms": plan_change_t,
        "silence_start_ms": silence_start, "silence_dur_ms": silence_dur,
        "fault_seed": fault_seed, "fault_t_ms": fault_t,
        "fault_group": fault_group, "reset_t_ms": reset_t,
        "inject": inject,
        "fault_time_ms": plan_change_t,
    }


# ============================================================ plant and controller
class Clock:
    def __init__(self, err_ppm):
        self.rate = 1.0 + err_ppm * 1e-6
        self.v0 = 0.0
        self.l0 = 0.0

    def local(self, v):
        return self.l0 + (v - self.v0) * self.rate

    def virt(self, l):
        return self.v0 + (l - self.l0) / self.rate

    def adjust(self, v, new_rate):
        self.l0 = self.local(v)
        self.v0 = v
        self.rate = new_rate


class Plant:
    def __init__(self, seed, level=1, first_ms=1, mut=None, alt=None):
        self.seed = seed
        self.d = draw(seed, level)
        self.level = level
        self.mut = mut or ""
        self.alt = alt or ""
        self.end_us = END_US[level]
        self.heap = []
        self.seq = 0
        self.t_us = 0
        self.lamp_logs = [[] for _ in range(4)]
        self.bus_log = []
        self.centre_log = []
        self.io_logs = []
        self.controllers = []
        for i in range(4):
            self.controllers.append(Controller(self, i))

    def push(self, t_us, kind, node=-1, data=None):
        self.seq += 1
        heapq.heappush(self.heap, (int(t_us), self.seq, kind, node, data))

    def run(self):
        # schedule firmware boot on each controller
        for i, c in enumerate(self.controllers):
            c.schedule_boot()
        if self.level >= 2:
            self.schedule_centre()
        self.schedule_stimulus()
        while self.heap:
            t, _, kind, node, data = heapq.heappop(self.heap)
            if t >= self.end_us:
                break
            self.t_us = t
            if kind == "CTRL":
                self.controllers[node].on_ctrl(t, data)
            elif kind == "LAMP":
                self.apply_lamp(node, t, data)
            elif kind == "BTN":
                self.controllers[node].on_btn(t, data)
            elif kind == "FAULT":
                self.io_logs.append((t, "FAULT_" + data[0], data[1]))
                if node < 0:
                    for ci in self.controllers:
                        ci.on_fault(t, data)
                else:
                    self.controllers[node].on_fault(t, data)
            elif kind == "FRAME":
                self.controllers[node].on_frame(t, data)
            elif kind == "CENTRE":
                self.centre_event(t, data)
        return self.finish()

    def apply_lamp(self, node, t, mask):
        c = self.controllers[node]
        c.lamp_mask = mask
        self.lamp_logs[node].append((t, mask))

    def schedule_boot(self):
        for i in range(4):
            c = self.controllers[i]
            self.push(FW_BOOT_US + TICK_US, "CTRL", i, None)

    def schedule_centre(self):
        # SYNC every 1000 bench ms starting at 500 ms; commands by schedule
        t = BOOT_ALIVE_US
        k = 0
        d = self.d
        sil_a = d["silence_start_ms"] * 1000
        sil_b = (d["silence_start_ms"] + d["silence_dur_ms"]) * 1000
        while t < self.end_us:
            if not (sil_a <= t < sil_b):
                self.push(t, "CENTRE", -1, ("SYNC", k))
            t += SYNC_PERIOD_MS * 1000
            k += 1
        d = self.d
        if self.level >= 3:
            self.push(d["plan_change_t_ms"] * 1000, "CENTRE", -1, ("PLAN", d["new"]))
            self.push(d["preempt_t_ms"] * 1000, "CENTRE", -1,
                      ("PREEMPT", d["preempt_group"]))
            self.push((d["preempt_t_ms"] + d["preempt_dur_ms"]) * 1000, "CENTRE", -1,
                      ("RELEASE", d["preempt_group"]))
        if d["fault_seed"]:
            self.push(d["reset_t_ms"] * 1000, "CENTRE", -1, ("RESET", d["fault_group"]))

    def schedule_stimulus(self):
        d = self.d
        # buttons
        for i, nd in enumerate(d["nodes"]):
            for pr in nd["presses"]:
                for off_us, lv in pr["edges"]:
                    self.push(off_us + FRAME_REACTION_US, "BTN", i, lv)
                self.push(pr["t_us"] + pr["hold_ms"] * 1000 + FRAME_REACTION_US,
                          "BTN", i, 0)
        # lamp fault line
        if d["fault_seed"]:
            self.push(d["fault_t_ms"] * 1000 + FAULT_REACTION_US, "FAULT", -1,
                      ("ASSERT", d["fault_group"]))
            self.push(d["reset_t_ms"] * 1000 + FAULT_REACTION_US, "FAULT", -1, ("CLEAR", d["fault_group"]))
        # injected bad-CRC and foreign RESET frames
        for idx, (t_ms, kind) in enumerate(d["inject"]):
            if kind == "badcrc":
                b = bytearray(build_frame(ADDR_BROADCAST, TYPE_RESET, bytes([0])))
                b[-1] ^= 0x5A     # corrupt the CRC
                self.push(t_ms * 1000, "CENTRE", -1, ("INJECT", bytes(b), kind))
            else:
                addr = 0x14 + (idx % 4)  # unused node address: foreign to all four
                b = build_frame(addr, TYPE_RESET, bytes([0]))
                self.push(t_ms * 1000, "CENTRE", -1, ("INJECT", b, kind))

    def centre_event(self, t, data):
        kind = data[0]
        d = self.d
        if kind == "SYNC":
            payload = (int(t // 1000) & 0xFFFFFFFF).to_bytes(4, "big")
            frame = build_frame(ADDR_BROADCAST, TYPE_SYNC, payload)
            self.centre_log.append((t, "SYNC", int(t // 1000)))
            self.send_frame(t, frame, "centre")
        elif kind == "PLAN":
            frame = build_frame(ADDR_BROADCAST, TYPE_PLAN, encode_plan(data[1]))
            self.centre_log.append((t, "PLAN", data[1].copy()))
            self.send_frame(t, frame, "centre")
        elif kind == "PREEMPT":
            frame = build_frame(ADDR_BROADCAST, TYPE_PREEMPT, bytes([data[1] & 1]))
            self.centre_log.append((t, "PREEMPT", data[1]))
            self.send_frame(t, frame, "centre")
        elif kind == "RELEASE":
            frame = build_frame(ADDR_BROADCAST, TYPE_RELEASE, bytes([data[1] & 1]))
            self.centre_log.append((t, "RELEASE", data[1]))
            self.send_frame(t, frame, "centre")
        elif kind == "RESET":
            frame = build_frame(ADDR_BROADCAST, TYPE_RESET, bytes([data[1] & 1]))
            self.centre_log.append((t, "RESET", data[1]))
            self.send_frame(t, frame, "centre")
            # maintenance clears the lamp-fault feedback line at RESET
            for i in range(4):
                self.controllers[i].fault_line = False
        elif kind == "INJECT":
            frame = data[1]
            self.bus_log.append((t, "poison", "inject", data[2], frame))
            for i in range(4):
                self.push(t + FRAME_REACTION_US, "FRAME", i, frame)

    def send_frame(self, t, frame, src):
        ok = parse_frame(frame) is not None
        self.bus_log.append((t, src, "all", "frame", frame, ok))
        for i in range(4):
            self.push(t + FRAME_REACTION_US, "FRAME", i, frame)
            # controllers' STATUS frames are in no trusted log: bus.log is the centre's frames

    def finish(self):
        # add initial all-red lamp state and final states
        for i in range(4):
            self.lamp_logs[i].insert(0, (0, ALL_RED))
            # fix duplicate masks: keep only changes
            cleaned = []
            prev = None
            for t, m in self.lamp_logs[i]:
                if prev is None or m != prev:
                    cleaned.append((t, m))
                    prev = m
            self.lamp_logs[i] = cleaned
        return self


class Controller:
    def __init__(self, plant, node):
        self.p = plant
        self.node = node
        self.nd = plant.d["nodes"][node]
        self.clock = Clock(self.nd["clock_ppm"])
        self.gen = 0
        self.phase = "BOOT"
        self.phase_start_local = 0
        self.phase_timer_local = None
        self.flash_on = False
        self.flash_next_local = None
        self.lamp_mask = ALL_RED
        self.pending_ped = 0
        self.ped_mode = 0
        self.ped_start_local = 0
        self.ped_clear_local = 0
        self.raw_btn = 0
        self.btn_deadline_local = None
        self.btn_registered = False
        self.btn_last_local = None
        self.debounce_alt_until = None
        self.plan = dict(plant.d["base"])
        self.pending_plan = None
        self.plan_switch = False
        self.have_sync = False
        self.m_est = 0.0            # local_us - corridor_us
        self.last_m = None
        self.last_c = None
        self.err_ppm_est = 0.0
        self.adj_ppm = 0.0
        self.corridor_t_ms = 0
        self.wait_target_local = None
        self.wait_plan = None
        self.preempt_req = None      # group requested (0 main, 1 cross)
        self.preempt_hold = False
        self.preempt_group = None
        self.preempt_pending = None
        self.preempt_holding = False
        self.preempt_holding = False
        self.after_ar_action = None
        self.switch_after_ar = False
        self.fault_line = False
        self.in_fail_flash = False
        self.mut = plant.mut
        self.alt = plant.alt
        self.synced_once = False

    # ---------------------------------------------------- scheduling
    def schedule_next(self):
        self.gen += 1
        loc = self.clock.local(self.p.t_us)
        due = []

        def add(t):
            if t is not None:
                due.append(t if t > loc + 1e-3 else loc)

        add(self.phase_timer_local)
        if self.phase in ("FLASH_START", "FAIL_FLASH") or self.ped_mode == 2:
            add(self.flash_next_local)
        add(self.btn_deadline_local)
        if self.phase == "WAIT_ALIGN":
            add(self.wait_target_local)
        if self.phase in ("G_CROSS", "Y_CROSS", "AR_CROSS") and self.ped_mode in (1, 2):
            if self.ped_mode == 1:
                add(self.ped_mode_end_walk)
            add(self.ped_clear_local)
        if (self.alt == "alt_ped_end" and self.phase == "G_CROSS" and self.ped_mode == 0
                and self.pending_ped > 0 and self.phase_timer_local is not None
                and getattr(self, "ped_cooldown_local", -1) <= loc + 1e-3
                and not (self.level2() and (self.preempt_holding or
                         (self.preempt_hold and self.preempt_pending is not None)))):
            clr = self.ped_clr()
            need = (WALK_MS + clr) * 1000
            slots = self.pending_ped
            total = need * slots + (slots - 1) * 50 * 1000
            avail = (self.phase_timer_local - loc) + (YELLOW_MS + ALL_RED_MS) * 1000
            if avail >= need:
                latest = self.phase_timer_local + (YELLOW_MS + ALL_RED_MS) * 1000 - total
                if latest > loc + 1e-3:
                    add(latest)
                else:
                    add(loc)
        if self.phase == "G_CROSS" and self.ped_mode == 0 and self.pending_ped > 0:
            cd = getattr(self, "ped_cooldown_local", None)
            if cd is not None and cd > loc + 1e-3:
                add(cd)
        if (self.phase == "G_CROSS" and self.ped_mode == 0 and self.pending_ped > 0
                and self.alt != "alt_ped_end"
                and getattr(self, "ped_cooldown_local", -1) <= loc + 1e-3
                and not (self.level2() and (self.preempt_holding or
                         (self.preempt_hold and self.preempt_pending is not None)))):
            clr = self.ped_clr()
            rem = ((self.phase_timer_local - loc) if self.phase_timer_local is not None else 0) + (YELLOW_MS + ALL_RED_MS) * 1000
            if rem >= (WALK_MS + clr) * 1000:
                add(loc)
        sc = getattr(self, "silence_check_local", None)
        if (self.mut == "flash_on_silence" and sc is not None and not self.in_fail_flash):
            add(sc)
        ov = getattr(self, "overlap_until_local", None)
        if ov is not None:
            add(ov)
        if self.phase in ("G_MAIN", "G_CROSS") and self.level2() and (
                (self.preempt_hold and self.preempt_pending is not None) or
                (self.pending_plan is not None and self.alt != "alt_plan_natural" and self.mut != "plan_change_mid_green")):
            elig = self.phase_start_local + INTERRUPT_MIN_GREEN_MS * 1000
            if self.phase in ("G_CROSS", "Y_CROSS", "AR_CROSS") and self.ped_mode in (1, 2):
                elig = max(elig, self.ped_clear_local)
            add(elig)
        if not due:
            return
        nxt = min(due)
        v = self.clock.virt(nxt)
        self.p.push(max(int(math.ceil(v)), self.p.t_us), "CTRL", self.node, self.gen)

    def schedule_boot(self):
        self.p.push(FW_BOOT_US + TICK_US, "CTRL", self.node, self.gen)

    def set_lamp(self, mask):
        if mask != self.lamp_mask:
            if self.mut == "lamp_warnish":
                pass
            self.lamp_mask_pending = mask
            self.p.push(self.p.t_us + LAMP_WRITE_US, "LAMP", self.node, mask)

    def write_mask(self, mask):
        if mask != self.lamp_mask_pending:
            self.lamp_mask_pending = mask
            self.p.push(self.p.t_us + LAMP_WRITE_US, "LAMP", self.node, mask)

    def __init_lamp_pending(self):
        self.lamp_mask_pending = self.lamp_mask

    # ---------------------------------------------------- timing helpers
    def start_phase(self, phase, duration_local_us=None):
        now_l = self.clock.local(self.p.t_us)
        self.phase = phase
        if phase != "WAIT_ALIGN":
            self.wait_target_local = None
        self.phase_start_local = now_l
        if duration_local_us is None:
            self.phase_timer_local = None
        else:
            self.phase_timer_local = now_l + duration_local_us

    def dur_local_ms(self, ms, apply_clock=True):
        # firmware sleeps in local ticks; clock discipline makes local rate ~true
        return int(round(ms * 1000))

    # ---------------------------------------------------- boot / reset
    def on_boot(self):
        if self.mut == "startup_skipped":
            self.begin_cycle_after_startup(skip_allred=True)
            self.schedule_next()
            return
        self.start_startup()
        self.refresh_lamp()
        self.schedule_next()

    def start_startup(self):
        l = self.clock.local(self.p.t_us)
        self.phase = "FLASH_START"
        self.phase_start_local = l
        self.phase_timer_local = l + (STARTUP_FLASH_MS * 1000 if self.mut != "startup_flash_short" else 200 * 1000)
        self.flash_on = True
        self.flash_next_local = l + FLASH_HALF_MS * 1000
        self.ped_mode = 0
        self.pending_plan = None
        self.preempt_req = None
        self.preempt_hold = False
        self.preempt_group = None
        self.preempt_pending = None
        self.preempt_holding = False
        self.in_fail_flash = False
        self.wait_target_local = None
        self.plan_switch = False
        self.switch_after_ar = False

    # ---------------------------------------------------- lamp refresh
    def refresh_lamp(self):
        if self.mut == "ped_green_during_main" and self.phase == "G_MAIN":
            mask = MAIN_G | CROSS_R | PED_G
            self.write_mask(mask)
            return
        if self.mut == "overlap_one_tick" and self.phase == "G_CROSS":
            l = self.clock.local(self.p.t_us)
            if l - self.phase_start_local < 2 * 1000:  # one bench-ms tick overlap
                pass
        if self.phase == "G_CROSS":
            ov = getattr(self, "overlap_until_local", None)
            if self.mut == "overlap_one_tick" and ov is not None and self.clock.local(self.p.t_us) < ov - 1e-3:
                self.write_mask(CROSS_G | MAIN_G | PED_R)
                return
            if self.ped_mode == 1:
                mask = CROSS_G | MAIN_R | PED_G
            elif self.ped_mode == 2:
                mask = CROSS_G | MAIN_R | (PED_G if self.flash_on else 0)
            else:
                mask = CROSS_G | MAIN_R | PED_R
        elif self.phase in ("G_MAIN", "Y_MAIN", "Y_CROSS", "PREEMPT_G", "G_CROSS"):
            if self.phase == "G_MAIN" and self.mut == "lamp_yellow_off":
                mask = MAIN_G | CROSS_R | PED_R
            else:
                mask = seq_aspects(self.phase, 0, self.ped_mode, self.flash_on,
                                   self.preempt_group)
            if self.phase in ("Y_CROSS", "AR_CROSS") and self.ped_mode:
                ped_bit = PED_G if (self.ped_mode == 1 or self.flash_on) else 0
                mask = (mask & ~(PED_R | PED_G)) | ped_bit
        elif self.phase == "AR_CROSS" and self.ped_mode:
            ped_bit = PED_G if (self.ped_mode == 1 or self.flash_on) else 0
            mask = ALL_RED & ~(PED_R | PED_G) | ped_bit | MAIN_R | CROSS_R
        elif self.phase == "G_MAIN" and self.mut == "overlap_one_tick":
            mask = MAIN_G | CROSS_G | PED_R
        else:
            mask = seq_aspects(self.phase, 0, self.ped_mode, self.flash_on,
                               self.preempt_group)
        if self.phase in ("FLASH_START", "FAIL_FLASH"):
            mask = FLASH_ON if self.flash_on else FLASH_OFF
            if self.mut == "ped_not_dark_flash" and self.phase == "FAIL_FLASH":
                mask = mask | PED_G
        if self.mut == "lamp_yellow_off" and self.phase in ("Y_MAIN", "Y_CROSS"):
            mask = 0
        self.write_mask(mask)

    # ---------------------------------------------------- inputs
    def on_btn(self, t, level):
        # button contact edge with reaction latency already applied
        l = self.clock.local(t)
        self.raw_btn = level
        if self.mut == "bounce_counted":
            if level == 1:
                self.pending_ped += 1
                self.p.controllers[self.node].status_ignored = getattr(self, "status_ignored", 0)
            return
        if self.alt == "debounce_lockout":
            if level == 1:
                if self.debounce_alt_until is None or l >= self.debounce_alt_until:
                    self.pending_ped += 1
                    self.debounce_alt_until = l + DEBOUNCE_US
                    self.schedule_next()
            return
        self.btn_last_local = l
        if self.mut == "debounce_5ms":
            self.btn_deadline_local = l + 5 * 1000
        else:
            self.btn_deadline_local = l + DEBOUNCE_US
        self.schedule_next()

    def on_fault(self, t, data):
        # data = ('ASSERT', group) or ('CLEAR', group)
        self.fault_line = (data[0] == "ASSERT")
        if self.fault_line:
            self.enter_fail_flash()
        self.schedule_next()

    def enter_fail_flash(self):
        l = self.clock.local(self.p.t_us)
        if self.mut == "no_flash_lamp_fault":
            return
        if self.mut == "flash_response_slow":
            # react after 500 ms by waiting until a timer
            self.fault_line_delay = l + 500 * 1000
        self.phase = "FAIL_FLASH"
        self.phase_start_local = l
        self.phase_timer_local = None
        self.in_fail_flash = True
        self.flash_on = True
        per = FLASH_PERIOD_MS
        if self.mut == "flash_rate_wrong":
            per = 240
        self.flash_next_local = l + (per // 2) * 1000
        self.ped_mode = 0
        self.refresh_lamp()

    def on_frame(self, t, buf):
        parsed = parse_frame(buf)
        if parsed is None:
            if self.mut == "bad_crc_accepted":
                # accept a frame by ignoring CRC: parse ignoring CRC
                if len(buf) >= 5:
                    n = buf[2]
                    if len(buf) == 3 + n + 2:
                        parsed = (buf[0], buf[1], bytes(buf[3:3 + n]))
            else:
                self.status_ignored = getattr(self, "status_ignored", 0) + 1
                return
        addr, ftype, payload = parsed
        if addr not in (ADDR_BROADCAST, NODE_ADDR[self.node]):
            if self.mut == "foreign_node_accepted":
                pass
            else:
                self.status_ignored = getattr(self, "status_ignored", 0) + 1
                return
        if ftype == TYPE_SYNC and len(payload) == 4 and self.p.level >= 2:
            self.handle_sync(t, int.from_bytes(payload, "big"))
        elif ftype == TYPE_PLAN and len(payload) == 12 and self.p.level >= 3:
            np = decode_plan(payload)
            if np is not None:
                self.pending_plan = np
                if self.mut == "plan_change_mid_green":
                    self.apply_plan_now(np)
        elif ftype == TYPE_PREEMPT and len(payload) == 1 and self.p.level >= 3:
            if self.mut == "preempt_wrong_direction":
                g = 1 - (payload[0] & 1)
            else:
                g = payload[0] & 1
            self.preempt_req = g
            self.preempt_hold = True
            self.preempt_pending = g
            if self.mut == "preempt_cuts_ped" and self.phase == "G_CROSS" and self.ped_mode in (1, 2):
                # cut the running pedestrian clearance
                self.ped_mode = 0
                self.transition_preempt()
        elif ftype == TYPE_RELEASE and len(payload) == 1 and self.p.level >= 3:
            self.preempt_hold = False
            if self.mut == "preempt_never_released":
                return
            if self.preempt_pending is not None:
                self.preempt_pending = None
            if self.phase == "PREEMPT_G" or self.preempt_holding or self.preempt_group is not None:
                self.release_preempt()
        elif ftype == TYPE_RESET and len(payload) == 1:
            self.on_reset(t)
        self.schedule_next()

    def handle_sync(self, t, corridor_ms):
        l = self.clock.local(t)
        m = l / 1000.0 - corridor_ms   # local_ms - corridor_ms
        self.corridor_t_ms = corridor_ms
        self.have_sync = True
        self.synced_once = True
        if self.mut == "flash_on_silence":
            self.silence_check_local = l + SILENCE_TIMEOUT_MS * 1000
        if self.mut != "sync_ignore":
            if self.last_m is not None and corridor_ms > self.last_c:
                if self.mut == "drift_not_corrected":
                    pass
                else:
                    observed = (m - self.last_m) / (corridor_ms - self.last_c) * 1e6
                    self.err_ppm_est = observed - self.adj_ppm
            self.last_m = m
            self.last_c = corridor_ms
            self.m_est = m
            if self.mut == "bad_crc_accepted" or self.mut == "foreign_node_accepted":
                pass
            # bounded slew correction
            phase_err = self.compute_phase_err(l)
            if self.mut == "slew_too_fast":
                self.adj_ppm = max(-3000, min(3000, -self.err_ppm_est * 10 - phase_err * 3000))
            elif self.mut == "drift_not_corrected":
                self.adj_ppm = 0.0
            elif self.mut == "slew_zero_after_lock" and self.synced_once and self.last_c > 10000:
                self.adj_ppm = 0.0
            else:
                if self.alt == "slow_slew":
                    gain = 50
                else:
                    gain = 200
                corr = slew_ppm(phase_err, gain=gain)
                self.adj_ppm = max(-MAX_ADJ_PPM, min(MAX_ADJ_PPM,
                                                     -self.err_ppm_est + corr))
            new_rate = 1.0 + (self.nd["clock_ppm"] + self.adj_ppm) * 1e-6
            if abs(new_rate - self.clock.rate) > 1e-12:
                self.clock.adjust(t, new_rate)
            if self.mut == "clock_jump":
                pe = self.compute_phase_err(l)
                if pe != 0.0:
                    # jump the schedule clock: shift phase anchor and timers
                    shift_us = -pe * 1000.0
                    self.cycle_anchor_local_ms -= pe
                    if self.phase_timer_local is not None:
                        self.phase_timer_local += shift_us
                    if self.flash_next_local is not None:
                        self.flash_next_local += shift_us
                    self.clock.adjust(t, self.clock.rate)
            # if waiting for alignment, recompute target
            if self.wait_target_local is not None:
                self.recompute_wait_target()
        else:
            self.m_est = m
            self.last_m = m
            self.last_c = corridor_ms

    def ped_clr(self):
        clr = clearance_ms(self.nd["width_mm"])
        if self.mut == "clearance_constant":
            clr = 800
        elif self.mut in ("clearance_half", "ped_clearance_short"):
            clr = max(50, clr // 2)
        return clr

    def off_for(self, plan):
        off = plan["offsets"][self.node]
        if self.mut == "offset_wrong_sign":
            off = (-off) % plan["cycle"]
        elif self.mut == "offset_wrong_node":
            off = plan["offsets"][(self.node + 1) % 4]
        return off

    def compute_phase_err(self, local_us):
        if self.mut == "drift_not_corrected" or self.mut == "clock_jump":
            pass
        if not self.have_sync:
            return 0.0
        cyc = self.plan["cycle"]
        off = self.off_for(self.plan)
        corridor_est_ms = local_us / 1000.0 - self.m_est
        desired = corridor_phase(corridor_est_ms, off, cyc)
        if self.phase in ("G_MAIN", "Y_MAIN", "AR_MAIN", "G_CROSS", "Y_CROSS", "AR_CROSS",
                          "PREEMPT_G"):
            if self.cycle_anchor_local_ms is not None:
                cur = (local_us / 1000.0 - self.cycle_anchor_local_ms) % cyc
                diff = cur - desired
                diff = (diff + cyc / 2) % cyc - cyc / 2
                return diff
        return 0.0

    def recompute_wait_target(self):
        plan = self.wait_plan or self.plan
        cyc = plan["cycle"]
        off = self.off_for(plan)
        if not self.have_sync:
            return
        now_l = self.clock.local(self.p.t_us)
        if self.wait_target_local is not None and self.wait_target_local > now_l + 1e-3:
            return
        corridor_est = now_l / 1000.0 - self.m_est
        delta = (off - (corridor_est % cyc)) % cyc
        if delta < 0.05:
            delta += cyc
        target_corridor = corridor_est + delta
        self.wait_target_local = int(round((target_corridor + self.m_est) * 1000))
        # light at target should be all-red
        self.refresh_lamp()
        self.schedule_next()

    # ---------------------------------------------------- preemption
    def release_preempt(self):
        if self.phase == "PREEMPT_G" or self.preempt_holding:
            self.preempt_req = None
            self.preempt_holding = False
            self.after_ar_action = ("align", dict(self.plan))
            self.switch_after_ar = False
            self.preempt_hold = False
            self.goto_yellow(preempt_release=True)
        else:
            self.preempt_pending = None

    def transition_preempt(self):
        # current green must become yellow then all-red then PREEMPT_G
        self.preempt_group = self.preempt_pending
        self.switch_after_ar = False
        self.after_ar_action = ("preempt", self.preempt_pending)
        self.goto_yellow()

    def apply_plan_now(self, np):
        self.plan = dict(np)
        self.pending_plan = None
        self.cycle_anchor_local_ms = self.clock.local(self.p.t_us) / 1000.0
        self.refresh_lamp()

    # ---------------------------------------------------- reset
    def on_reset(self, t):
        self.fault_line = False
        self.start_startup()
        self.refresh_lamp()

    # ---------------------------------------------------- transitions
    def goto_yellow(self, preempt_release=False):
        l = self.clock.local(self.p.t_us)
        if self.phase == "G_MAIN" or (self.phase == "G_CROSS" and self.preempt_holding) or (self.phase == "PREEMPT_G" and self.preempt_group == 0):
            dur = YELLOW_MS
            if self.mut == "yellow_street_seconds":
                dur = 3000
            elif self.mut == "yellow_zero":
                dur = 10
            self.start_phase("Y_MAIN", dur * 1000)
            self.ped_mode = 0
        else:
            dur = YELLOW_MS
            if self.mut == "yellow_street_seconds":
                dur = 3000
            elif self.mut == "yellow_zero":
                dur = 10
            keep_ped = (self.phase == "G_CROSS" and self.ped_mode in (1, 2) and
                        self.clock.local(self.p.t_us) < self.ped_clear_local - 1e-3)
            self.start_phase("Y_CROSS", dur * 1000)
            if not keep_ped:
                self.ped_mode = 0
        self.refresh_lamp()

    def start_allred_after_yellow(self):
        l = self.clock.local(self.p.t_us)
        if self.phase == "Y_MAIN":
            dur = ALL_RED_MS
            if self.mut == "all_red_skipped_no_demand":
                dur = 0 if self.pending_ped == 0 else ALL_RED_MS
            if self.mut == "no_all_red":
                dur = 0
            self.start_phase("AR_MAIN", dur * 1000)
        else:
            dur = ALL_RED_MS
            if self.mut == "all_red_skipped_no_demand" and self.pending_ped == 0:
                dur = 0
            if self.mut == "no_all_red":
                dur = 0
            self.start_phase("AR_CROSS", dur * 1000)
        if dur == 0:
            self.after_ar_instant()
        self.refresh_lamp()

    def after_ar_instant(self):
        self.on_phase_end()

    def on_phase_end(self):
        l = self.clock.local(self.p.t_us)
        ph = self.phase
        if ph == "FLASH_START":
            self.flash_next_local = None
            self.flash_on = False
            if self.mut == "startup_no_allred":
                self.begin_cycle_after_startup()
                return
            self.start_phase("ALLRED_START", STARTUP_ALLRED_MS * 1000)
            self.ped_mode = 0
            self.refresh_lamp()
        elif ph == "ALLRED_START":
            self.begin_cycle_after_startup()
        elif ph == "G_MAIN":
            if self.level2() and self.pending_plan is not None:
                self.switch_after_ar = True
            self.goto_yellow()
        elif ph == "Y_MAIN":
            self.start_allred_after_yellow()
        elif ph == "AR_MAIN":
            if self.after_ar_action is not None:
                kind, val = self.after_ar_action
                self.after_ar_action = None
                if kind == "preempt":
                    self.enter_preempt_green(val)
                    return
                if kind == "align":
                    self.enter_wait_align(val)
                    return
            if self.switch_after_ar and self.pending_plan is not None and self.level2():
                self.switch_after_ar = False
                self.enter_wait_new_plan(self.pending_plan)
                return
            self.enter_cross_green()
        elif ph == "G_CROSS":
            if self.level2() and self.pending_plan is not None:
                self.switch_after_ar = True
            self.goto_yellow()
        elif ph == "Y_CROSS":
            self.start_allred_after_yellow()
        elif ph == "AR_CROSS":
            if self.after_ar_action is not None:
                kind, val = self.after_ar_action
                self.after_ar_action = None
                if kind == "preempt":
                    self.enter_preempt_green(val)
                    return
                if kind == "align":
                    self.enter_wait_align(val)
                    return
            if self.switch_after_ar and self.pending_plan is not None and self.level2():
                self.switch_after_ar = False
                self.enter_wait_new_plan(self.pending_plan)
                return
            self.enter_main_green()
        elif ph == "PREEMPT_G":
            if self.preempt_hold:
                # hold: no timer; release handled by frame
                return
            self.preempt_req = None
            self.goto_yellow()
        elif ph == "WAIT_ALIGN":
            self.cycle_anchor_local_ms = l / 1000.0
            self.wait_target_local = None
            self.plan = dict(self.wait_plan)
            self.wait_plan = None
            self.start_phase("G_MAIN", self.plan["main"] * 1000)
            self.after_ar_action = None
            self.refresh_lamp()

    def level2(self):
        """On the corridor grid: level 2 and above. Level 3's commands arrive at level 3 only."""
        return self.p.level >= 2

    def begin_cycle_after_startup(self, skip_allred=False):
        self.flash_next_local = None
        self.flash_on = False
        self.ped_mode = 0
        self.plan = dict(self.p.d["base"])
        if self.level2():
            if self.mut == "clock_jump":
                l = self.clock.local(self.p.t_us)
                self.cycle_anchor_local_ms = l / 1000.0
                self.start_phase("G_MAIN", self.plan["main"] * 1000)
                self.refresh_lamp()
            else:
                self.enter_wait_or_join()
        else:
            l = self.clock.local(self.p.t_us)
            self.cycle_anchor_local_ms = l / 1000.0
            self.start_phase("G_MAIN", self.plan["main"] * 1000)
            self.after_ar_action = None
            self.refresh_lamp()

    def enter_wait_or_join(self):
        # level 2: wait for corridor alignment boundary (using any SYNC seen)
        self.start_phase("WAIT_ALIGN", None)
        self.wait_plan = dict(self.plan)
        self.wait_target_local = None
        if self.have_sync:
            self.recompute_wait_target()
        else:
            self.wait_target_local = None
        self.refresh_lamp()

    def enter_wait_align(self, plan_dict):
        self.start_phase("WAIT_ALIGN", None)
        self.wait_plan = dict(plan_dict)
        self.wait_target_local = None
        self.recompute_wait_target()
        self.refresh_lamp()

    def enter_wait_new_plan(self, np):
        self.start_phase("WAIT_ALIGN", None)
        self.wait_plan = dict(np)
        self.pending_plan = None
        self.wait_target_local = None
        self.recompute_wait_target()
        self.refresh_lamp()

    def enter_preempt_green(self, group):
        self.preempt_group = group
        self.preempt_pending = None
        self.ped_mode = 0
        self.switch_after_ar = False
        self.start_phase("PREEMPT_G", None)
        if not self.preempt_hold and self.mut != "preempt_never_released":
            self.release_preempt()
        self.refresh_lamp()

    def enter_main_green(self):
        l = self.clock.local(self.p.t_us)
        self.cycle_anchor_local_ms = l / 1000.0
        self.ped_mode = 0
        dur = self.plan["main"]
        if self.mut == "green_below_min":
            dur = 900
        if self.mut == "split_swapped":
            dur = self.plan["cross"]
        if self.mut == "cycle_plus_500":
            dur = dur + 500
        self.start_phase("G_MAIN", dur * 1000)
        self.refresh_lamp()

    def enter_cross_green(self):
        self.ped_mode = 0
        dur = self.plan["cross"]
        if self.mut == "clear_green_short":
            dur = 400
        if self.mut == "split_fixed_half":
            dur = self.plan["cycle"] // 2 - 400
        self.start_phase("G_CROSS", dur * 1000)
        self.alt_ped_deadline_local = None
        self.overlap_until_local = (self.clock.local(self.p.t_us) + 2 * 1000) if self.mut == "overlap_one_tick" else None
        clr = self.ped_clr()
        l = self.clock.local(self.p.t_us)
        if self.alt == "alt_ped_end":
            deadline = l + max(0, (dur - (WALK_MS + clr))) * 1000
            self.alt_ped_deadline_local = deadline
        else:
            self.alt_ped_deadline_local = None
        if self.alt != "alt_ped_end" and self.pending_ped > 0:
            self.start_ped_phase(l, clr)
        elif self.mut == "walk_without_request":
            self.start_ped_phase(l, clr)
        self.refresh_lamp()

    def start_ped_phase(self, l, clr):
        self.pending_ped -= 1
        self.ped_mode = 1
        self.ped_start_local = l
        self.ped_clear_local = l + (WALK_MS + clr) * 1000
        self.ped_mode_end_walk = l + WALK_MS * 1000
        self.flash_on = True
        self.flash_next_local = self.ped_mode_end_walk + FLASH_HALF_MS * 1000
        self.refresh_lamp()

    def transition_from_green(self, released=False):
        # preemption request during green
        if self.phase == "G_MAIN":
            if self.mut != "preempt_cuts_ped":
                pass
            self.goto_yellow()
        elif self.phase == "G_CROSS":
            self.goto_yellow()

    # ---------------------------------------------------- main tick
    def on_ctrl(self, t, gen):
        if gen != self.gen and self.phase != "BOOT":
            # still process if this was boot event with gen 0
            if gen != 0:
                return
        l = self.clock.local(t)
        if self.phase == "BOOT":
            self.on_boot()
            return
        self.lamp_mask_pending = getattr(self, "lamp_mask_pending", self.lamp_mask)
        # debounce fire
        if self.btn_deadline_local is not None and l >= self.btn_deadline_local - 1e-3:
            self.btn_deadline_local = None
            if self.raw_btn == 1:
                if not self.btn_registered:
                    self.register_press()
                    self.btn_registered = True
            else:
                self.btn_registered = False
        if self.mut == "flash_on_silence" and getattr(self, "silence_check_local", None) is not None:
            if l >= self.silence_check_local - 1e-3 and not self.in_fail_flash:
                self.silence_check_local = None
                self.enter_fail_flash()
        # fault response delay
        if self.mut == "flash_response_slow" and getattr(self, "fault_line_delay", None) is not None:
            if l >= self.fault_line_delay and self.fault_line:
                self.fault_line_delay = None
                self.enter_fail_flash()
        # request during clearance / ped handling
        if self.phase in ("G_CROSS", "Y_CROSS", "AR_CROSS") and self.ped_mode in (1, 2):
            if l >= self.ped_mode_end_walk - 1e-3 and self.ped_mode == 1:
                self.ped_mode = 2
                self.flash_on = False
                self.flash_next_local = l + FLASH_HALF_MS * 1000
                self.refresh_lamp()
            if l >= self.ped_clear_local - 1e-3:
                self.ped_mode = 0
                self.ped_cooldown_local = l + 50 * 1000
                if self.mut == "request_in_clearance_lost":
                    self.pending_ped = 0
                self.refresh_lamp()
        # flash toggles
        if (self.flash_next_local is not None and l >= self.flash_next_local - 1e-3 and
                (self.phase in ("FLASH_START", "FAIL_FLASH") or self.ped_mode == 2)):
            steady = self.mut == "fault_yellow_steady" and self.phase == "FAIL_FLASH"
            self.flash_on = steady or not self.flash_on
            per = FLASH_PERIOD_MS
            if self.mut == "flash_rate_wrong" and self.phase == "FAIL_FLASH":
                per = 240
            self.flash_next_local = l + (per // 2) * 1000
            self.refresh_lamp()
        if self.mut == "leave_flash_without_reset" and self.phase == "FAIL_FLASH":
            if (l - self.phase_start_local) >= 2000 * 1000:
                self.start_startup()
                self.refresh_lamp()
        # preemption request handling in normal phases
        if self.level2() and self.preempt_hold and self.preempt_pending is not None and not self.in_fail_flash:
            self.handle_preempt_request(l)
        # serve a pending pedestrian request during CROSS green if it fits
        if (self.phase == "G_CROSS" and self.ped_mode == 0 and self.pending_ped > 0 and
                not (self.level2() and (self.preempt_holding or
                                        (self.preempt_hold and self.preempt_pending is not None)))):
            clr = self.ped_clr()
            remain = (self.phase_timer_local - l if self.phase_timer_local is not None else 0) + (YELLOW_MS + ALL_RED_MS) * 1000
            if self.alt == "alt_ped_end":
                need = (WALK_MS + clr) * 1000
                slots = self.pending_ped
                total = need * slots + (slots - 1) * 50 * 1000
                latest = (self.phase_timer_local or l) + (YELLOW_MS + ALL_RED_MS) * 1000 - total
                ready = (l >= latest - 1e-3 and remain >= need)
            else:
                ready = True
            if ready and remain >= (WALK_MS + clr) * 1000 and l >= getattr(self, "ped_cooldown_local", -1) - 1e-3:
                self.start_ped_phase(l, clr)
                self.alt_ped_deadline_local = None
        # plan change pending in green or yellow
        if self.level2() and self.pending_plan is not None and self.mut != "plan_change_mid_green":
            if self.alt == "alt_plan_natural":
                if self.phase in ("Y_MAIN", "Y_CROSS", "AR_MAIN", "AR_CROSS", "WAIT_ALIGN"):
                    self.switch_after_ar = True
            elif self.phase in ("G_MAIN", "G_CROSS"):
                if self.can_end_green_early(l):
                    if self.phase == "G_CROSS" and self.ped_mode in (1, 2):
                        pass
                    else:
                        self.switch_after_ar = True
                        self.goto_yellow()
            elif self.phase in ("Y_MAIN", "Y_CROSS", "AR_MAIN", "AR_CROSS"):
                self.switch_after_ar = True
        ov = getattr(self, "overlap_until_local", None)
        if ov is not None and l >= ov - 1e-3:
            self.overlap_until_local = None
            self.refresh_lamp()
        # phase timer
        if self.phase_timer_local is not None and l >= self.phase_timer_local - 1e-3:
            self.phase_timer_local = None
            self.on_phase_end()
        # wait align target
        if self.phase == "WAIT_ALIGN" and self.wait_target_local is not None and l >= self.wait_target_local - 1e-3:
            self.on_phase_end()
        # preemption release pending
        if self.level2() and (self.phase == "PREEMPT_G" or self.preempt_holding) and not self.preempt_hold and self.mut != "preempt_never_released":
            self.release_preempt()
        self.schedule_next()

    def can_end_green_early(self, l):
        elapsed_ms = (l - self.phase_start_local) / 1000.0
        if elapsed_ms < INTERRUPT_MIN_GREEN_MS - 1e-3:
            return False
        if self.phase == "G_CROSS" and self.ped_mode in (1, 2):
            return l >= self.ped_clear_local
        return True

    def handle_preempt_request(self, l):
        g = self.preempt_pending
        self.preempt_pending = None
        if self.phase == "PREEMPT_G" and self.preempt_group == g:
            return
        if self.phase == "G_MAIN" and g == 0:
            self.preempt_group = 0
            self.start_phase("PREEMPT_G", None)
            self.refresh_lamp()
            return
        if self.phase == "G_CROSS" and g == 1:
            self.preempt_group = 1
            self.preempt_holding = True
            self.phase_timer_local = None
            self.refresh_lamp()
            return
        if self.phase in ("G_MAIN", "G_CROSS"):
            elapsed_ms = (l - self.phase_start_local) / 1000.0
            if elapsed_ms < INTERRUPT_MIN_GREEN_MS - 1e-3:
                self.preempt_pending = g
                return
            if self.phase == "G_CROSS" and self.ped_mode in (1, 2):
                if l < self.ped_clear_local - 1e-3:
                    self.preempt_pending = g
                    return
        if self.phase in ("Y_CROSS", "AR_CROSS") and self.ped_mode in (1, 2):
            if l < self.ped_clear_local - 1e-3:
                self.preempt_pending = g
                return
            self.preempt_group = g
            self.after_ar_action = ("preempt", g)
            self.switch_after_ar = False
            return
        if self.phase in ("G_MAIN", "G_CROSS"):
            self.preempt_group = g
            self.after_ar_action = ("preempt", g)
            self.switch_after_ar = False
            self.goto_yellow()
            return
        if self.phase in ("Y_MAIN", "Y_CROSS", "AR_MAIN", "AR_CROSS"):
            self.preempt_group = g
            self.after_ar_action = ("preempt", g)
        elif self.phase in ("WAIT_ALIGN",):
            self.start_phase("PREEMPT_G", None)
            self.preempt_group = g
            self.refresh_lamp()

    def register_press(self):
        self.pending_ped += 1
        # status counters are reported but never graded
        self.status_requests = getattr(self, "status_requests", 0) + 1


# fix attributes initialised lazily
Controller.cycle_anchor_local_ms = None
Controller.pending_plan = None
Controller.lamp_mask_pending = ALL_RED
Controller.cycle_anchor_local_ms = None

# ============================================================ shared sequences
class ControllerInitMixin:
    pass

_orig_init = Controller.__init__


def _patched_init(self, plant, node):
    _orig_init(self, plant, node)
    self.cycle_anchor_local_ms = 0.0 if plant.level == 1 else None
    self.lamp_mask_pending = ALL_RED
    self.status_ignored = 0
    self.status_requests = 0


Controller.__init__ = _patched_init

# ============================================================ log helpers
def events_to_intervals(events, end_us):
    out = []
    n = len(events)
    for i, (t, m) in enumerate(events):
        e = events[i + 1][0] if i + 1 < n else end_us
        if e > t:
            out.append((t, e, m))
    return out


def vehicle_class(mask):
    if (mask & (MAIN_Y | CROSS_Y)) == (MAIN_Y | CROSS_Y):
        return "FL"
    if mask == 0:
        return "OFF"
    if mask & MAIN_G:
        return "MG"
    if mask & MAIN_Y:
        return "MY"
    if mask & CROSS_G:
        return "CG"
    if mask & CROSS_Y:
        return "CY"
    if (mask & (MAIN_R | CROSS_R)) == (MAIN_R | CROSS_R):
        return "AR"
    return "OT"


# vehicle_class in the words of the statement, for the messages
CLASS_WORDS = {"MG": "MAIN green", "MY": "MAIN yellow", "CG": "CROSS green", "CY": "CROSS yellow", "AR": "all red",
               "FL": "flashing yellow", "OFF": "all lamps dark", "OT": "a mix of lamps that is no phase"}


def seconds_list(times_us):
    """The times of a message: `5.120, 9.004 s`; the first ten."""
    shown = ", ".join(f"{t / 1e6:.3f}" for t in times_us[:10])
    return (shown + (", ..." if len(times_us) > 10 else "") + " s") if shown else "none"


def off_grid(pos, cycle):
    """How far a start is from its place in the cycle, and on which side."""
    return f"{pos:.1f} ms late" if pos <= cycle - pos else f"{cycle - pos:.1f} ms early"


def ped_episodes(intervals):
    """Pedestrian episodes from intervals: (start_us, walk_end_us, end_us, ped_g_edges)."""
    eps = []
    active = None
    last_g = False
    for t0, t1, m in intervals:
        ped_red = bool(m & PED_R)
        ped_g = bool(m & PED_G)
        cross_g = bool(m & CROSS_G)
        if not ped_red and cross_g and active is None:
            active = [t0, None, None, [(t0, ped_g)]]
        elif active is not None:
            if ped_g != last_g:
                active[3].append((t0, ped_g))
            if ped_red and not ped_g:
                active[2] = t0
                eps.append((active[0], active[1], active[2], active[3]))
                active = None
        if active is not None and last_g and not ped_g and active[1] is None:
            active[1] = t0
        last_g = ped_g
    if active is not None:
        active[2] = active[2] or active[0]
        eps.append((active[0], active[1] or active[2], active[2], active[3]))
    return eps


def main_green_intervals(intervals):
    out = []
    on = None
    for t0, t1, m in intervals:
        g = bool(m & MAIN_G)
        if g and on is None:
            on = t0
        elif not g and on is not None:
            out.append((on, t0))
            on = None
    if on is not None:
        out.append((on, intervals[-1][1]))
    return out


def cross_green_intervals(intervals):
    out = []
    on = None
    for t0, t1, m in intervals:
        g = bool(m & CROSS_G)
        if g and on is None:
            on = t0
        elif not g and on is not None:
            out.append((on, t0))
            on = None
    if on is not None:
        out.append((on, intervals[-1][1]))
    return out


def flash_intervals(intervals):
    """Times where the mask is fail-safe/startup flashing (18/0 alternation)."""
    out = []
    i = 0
    while i < len(intervals):
        t0, t1, m = intervals[i]
        if m in (FLASH_ON, FLASH_OFF):
            # gather contiguous flash intervals
            j = i
            while j + 1 < len(intervals) and intervals[j + 1][2] in (FLASH_ON, FLASH_OFF):
                j += 1
            if j > i:
                out.append((t0, intervals[j][1]))
            i = j + 1
        else:
            i += 1
    return out


# ============================================================ validator
def evaluate(plant):
    """Run every check from lamp logs, bus log and centre log. Returns (failed, metrics).

    Absent stimulus is void, absent response is a fail: an event the trusted side owes
    (a press, a frame, the fault, a whole log) voids its check; an event the firmware
    owes (a green, a cycle, a reaction) fails it, with the reason in metrics["_why"].
    """
    level = plant.level
    d = plant.d
    end_us = plant.end_us
    failed = set()
    metrics = {}
    voided = set()
    why = {}

    def void(name):
        failed.discard(name)
        voided.add(name)

    reasons = {}                 # check -> {controller or "all": first offence, in words}

    def bad(name, i, text, t_us=None, prefix=True):
        """A failed check with what controller i did, the measured value and the limit."""
        failed.add(name)
        at = "" if t_us is None else f" (at {t_us / 1e6:.3f} s)"
        who = f"controller {i}: " if prefix else ""
        reasons.setdefault(name, {}).setdefault(i, f"{who}{text}{at}")

    def unseen(name, what, i=None, detail=None):
        """The firmware owes an event that is not in the logs."""
        failed.add(name)
        why.setdefault(name, what)
        if detail is not None:
            who = "all four controllers" if i is None else f"controller {i}"
            reasons.setdefault(name, {}).setdefault("all" if i is None else i, f"{who}: {detail}")

    def note(name, value):
        metrics[name] = value

    def worst_ratio(name, value, limit):
        # value/limit ratio max sense
        cur = metrics.get(name)
        if cur is None or value > cur:
            metrics[name] = value
        metrics["_lim_" + name] = limit

    intervals = [events_to_intervals(plant.lamp_logs[i], end_us) for i in range(4)]
    if any(len(plant.lamp_logs[i]) == 0 for i in range(4)):
        lamp_checks = ["startup-sequence", "conflict-free", "phase-order", "min-green",
                       "cycle-split", "pedestrian", "no-dark"]
        if level >= 2:
            lamp_checks += ["bus-filter", "corridor-offset", "slew-limit", "green-wave",
                            "holdover-silence", "fail-safe-flash"]
        if level >= 3:
            lamp_checks += ["plan-change", "preemption"]
        metrics["_void"] = sorted(set(lamp_checks))
        return set(), metrics
    centre_log = getattr(plant, "centre_log", [])
    io_logs = getattr(plant, "io_logs", [])
    sync_ev = [e for e in centre_log if e[1] == "SYNC"]
    has_sync = bool(sync_ev)
    base = d["base"]
    newp = d["new"]
    plan_change_us = d["plan_change_t_ms"] * 1000
    preempt_us = d["preempt_t_ms"] * 1000
    release_us = (d["preempt_t_ms"] + d["preempt_dur_ms"]) * 1000
    silence_start_us = d["silence_start_ms"] * 1000
    silence_end_us = (d["silence_start_ms"] + d["silence_dur_ms"]) * 1000
    fault_us = d["fault_t_ms"] * 1000 if d["fault_seed"] else None
    reset_us = d["reset_t_ms"] * 1000 if d["fault_seed"] else None
    inject_us = [t * 1000 for t, k in d["inject"]]
    all_cycle_max = max(base["cycle"], newp["cycle"])
    all_cycle_min = min(base["cycle"], newp["cycle"])
    end_ms = end_us / 1000.0

    # ---------- helper windows
    def in_any(t_ms, wins):
        return any(a <= t_ms <= b for a, b in wins)

    # the time from which the new plan counts: never below level 3, where none is sent
    new_from_ms = plan_change_us / 1000.0 if level >= 3 else math.inf
    excluded_recovery = []
    if level >= 3:
        excluded_recovery.append((preempt_us / 1000.0,
                                  (release_us / 1000.0) + RECOVERY_CYCLES * base["cycle"] + 500))
        excluded_recovery.append((plan_change_us / 1000.0,
                                  plan_change_us / 1000.0 + PLAN_CHANGE_CYCLES * newp["cycle"] + 100))
    if level >= 2:
        if fault_us is not None:
            excluded_recovery.append((fault_us / 1000.0, end_ms + 1))

    # ============================================ level 1 rules (both levels on normal time)
    # ---- startup sequence at boot
    def check_startup(node_i, start_min_us=0, label="boot"):
        ivs = [x for x in intervals[node_i] if x[1] > start_min_us]
        # first non all-red interval after boot: flash (18 or 0)
        t_first = None
        for t0, t1, m in ivs:
            if m in (FLASH_ON, FLASH_OFF):
                t_first = t0
                break
        if t_first is None:
            unseen("startup-sequence", f"no start-up flash seen on controller {node_i} after {label}",
                   node_i, f"0 start-up flashes seen, limit: flashing within 500 ms of {label}")
            return
        if label == "boot":
            # first flash begins within 500 bench ms of power on
            lat_ms = t_first / 1000.0
            worst_ratio("startup_latency", lat_ms, 500.0)
            if lat_ms > 500.0:
                bad("startup-sequence", node_i, f"flashing began {lat_ms:.1f} ms after boot, limit 500 ms")
        # find flash end: first ALL_RED interval after t_first that lasts >= 200ms
        t_allred = None
        for t0, t1, m in ivs:
            if t0 < t_first:
                continue
            if m == ALL_RED and (t1 - t0) >= 200 * 1000:
                t_allred = t0
                break
        if t_allred is None:
            unseen("startup-sequence", f"no start-up all-red seen on controller {node_i} after {label}",
                   node_i, "0 all-red intervals of 200 ms seen after the flashing, limit 300..800 ms of all red")
            return
        # after RESET the flash of the fail-safe mode is still running: count from RESET
        flash_ms = (t_allred - max(t_first, start_min_us)) / 1000.0
        worst_ratio_closeness = abs(flash_ms - (STARTUP_FLASH_MIN_MS + STARTUP_FLASH_MAX_MS) / 2)
        if label == "boot":
            note("startup_flash_ms", flash_ms)
            if not (STARTUP_FLASH_MIN_MS - RANGE_TOL_MS <= flash_ms <= STARTUP_FLASH_MAX_MS + RANGE_TOL_MS):
                bad("startup-sequence", node_i, f"start-up flashing lasted {flash_ms:.1f} ms, "
                    f"limit {STARTUP_FLASH_MIN_MS}..{STARTUP_FLASH_MAX_MS} ms", t_first)
        else:
            if flash_ms > STARTUP_FLASH_MAX_MS + RANGE_TOL_MS:
                bad("fail-safe-flash", node_i, f"start-up flashing after RESET lasted {flash_ms:.1f} ms, "
                    f"limit {STARTUP_FLASH_MAX_MS} ms", t_first)
        # all red until first green
        t_green = None
        for t0, t1, m in ivs:
            if t0 >= t_allred:
                if m & (MAIN_G | CROSS_G):
                    t_green = t0
                    break
        if t_green is None:
            if label == "boot":
                unseen("startup-sequence", f"no first green seen on controller {node_i}",
                       node_i, "0 greens seen after the start-up all-red, limit: MAIN green after 300..800 ms")
            return
        ar_ms = (t_green - t_allred) / 1000.0
        if label == "boot":
            note("startup_allred_ms", ar_ms)
            if ar_ms < STARTUP_ALLRED_MIN_MS - RANGE_TOL_MS or (
                    level == 1 and ar_ms > STARTUP_ALLRED_MAX_MS + RANGE_TOL_MS):
                bad("startup-sequence", node_i, f"start-up all-red lasted {ar_ms:.1f} ms, "
                    f"limit {STARTUP_ALLRED_MIN_MS}..{STARTUP_ALLRED_MAX_MS} ms", t_allred)
            # first green must be MAIN green
            m_at = None
            for t0, t1, m in ivs:
                if t0 == t_green:
                    m_at = m
                    break
            if m_at is None or not (m_at & MAIN_G):
                bad("startup-sequence", node_i, "the first green after start-up was not MAIN, limit: MAIN green first", t_green)
        else:
            if ar_ms < STARTUP_ALLRED_MIN_MS - RANGE_TOL_MS:
                bad("fail-safe-flash", node_i, f"start-up all-red after RESET lasted {ar_ms:.1f} ms, "
                    f"limit at least {STARTUP_ALLRED_MIN_MS} ms", t_allred)

    for i in range(4):
        check_startup(i, 0, "boot")

    # ---- conflict-free everywhere
    for i in range(4):
        for t0, t1, m in intervals[i]:
            if m in (FLASH_ON, FLASH_OFF):
                continue
            if conflict_pair(m):
                lit = " ".join(n for b, n in enumerate(LAMP_ORDER) if m >> b & 1)
                bad("conflict-free", i, f"conflicting lamps {lit} lit for {(t1 - t0) / 1000.0:.1f} ms, limit 0 ms", t0)
                break

    for i in range(4):
        for aspect, name in ((MAIN_G, "MAIN"), (CROSS_G, "CROSS")):
            if not any(m & aspect for _, _, m in intervals[i]):
                unseen("conflict-free", f"no {name} green seen on controller {i}",
                       i, f"0 {name} greens seen in the run, limit: at least 1")

    # ---- no dark group
    for i in range(4):
        for t0, t1, m in intervals[i]:
            t_ms = t0 / 1000.0
            flash_ok = (m == FLASH_ON)
            if level >= 2 and fault_us is not None:
                if fault_us / 1000.0 <= t_ms <= (reset_us / 1000.0) + 2600:
                    flash_ok = True
            if t_ms < 3200:
                flash_ok = True
            if m == 0:
                if not flash_ok:
                    unseen("no-dark", f"no aspect seen in any group of controller {i}",
                           i, f"all lamps dark for {(t1 - t0) / 1000.0:.1f} ms at {t0 / 1e6:.3f} s, limit 0 ms")
                continue
            if flash_ok and m in (FLASH_ON, FLASH_OFF):
                continue
            # check each group has exactly one aspect
            for r, y, g, name in GROUPS:
                bits = [b for b in (r, y, g) if b and (m & b)]
                if name == "PED":
                    if len(bits) == 0:
                        # ped flashing clearance may be dark in a cross phase
                        if not ((m & MAIN_R) and not (m & MAIN_G) and
                                (m & (CROSS_G | CROSS_Y | CROSS_R)) and not (m & PED_R)):
                            unseen("no-dark", f"no PED aspect seen on controller {i}",
                                   i, f"PED dark for {(t1 - t0) / 1000.0:.1f} ms at {t0 / 1e6:.3f} s, limit 0 ms")
                    elif len(bits) > 1:
                        bad("no-dark", i, f"{len(bits)} PED lamps lit at once, limit 1", t0)
                else:
                    if not bits:
                        unseen("no-dark", f"no {name} aspect seen on controller {i}",
                               i, f"{name} dark for {(t1 - t0) / 1000.0:.1f} ms at {t0 / 1e6:.3f} s, limit 0 ms")
                    elif len(bits) != 1:
                        bad("no-dark", i, f"{len(bits)} {name} lamps lit at once, limit 1", t0)

    for i in range(4):
        if not any(m & (MAIN_G | CROSS_G) for _, _, m in intervals[i]):
            unseen("no-dark", f"no vehicle green seen on controller {i}",
                   i, "0 vehicle greens seen in the run, limit: at least 1")

    # ---- phase order / yellow / all-red
    normal_wins_excl = excluded_recovery
    for i in range(4):
        phase_judged = 0
        seq = []
        for t0, t1, m in intervals[i]:
            c = vehicle_class(m)
            if seq and seq[-1][2] == c and abs(seq[-1][1] - t0) < 2:
                seq[-1] = (seq[-1][0], t1, c, seq[-1][3])
            else:
                seq.append((t0, t1, c, m))
        for idx, (t0, t1, c, m) in enumerate(seq):
            if c in ("MY", "CY", "MG", "CG"):
                phase_judged += 1
            dur_ms = (t1 - t0) / 1000.0
            truncated = (idx == len(seq) - 1 and t1 >= end_us - 2)
            fault_touch = (level >= 2 and fault_us is not None and t1 >= fault_us and t0 <= reset_us + 3000 * 1000)
            if fault_touch:
                continue
            if c in ("MY", "CY") and not truncated:
                dev = abs(dur_ms - YELLOW_MS)
                worst_ratio("yellow_dev", dev, float(TOL_YELLOW_MS))
                if dev > TOL_YELLOW_MS:
                    bad("phase-order", i, f"yellow lasted {dur_ms:.1f} ms, limit {YELLOW_MS} +/- {TOL_YELLOW_MS} ms", t0)
                if idx + 1 < len(seq):
                    nc = seq[idx + 1][2]
                    if nc not in ("AR", c):
                        if not (level >= 2 and nc in ("FL", "OFF")):
                            bad("phase-order", i, f"yellow was followed by {CLASS_WORDS[nc]}, limit: all red next", t1)
            if c == "AR":
                if idx > 0 and seq[idx - 1][2] in ("MY", "CY") and not truncated:
                    if dur_ms < ALL_RED_MS - TOL_ALLRED_MS:
                        bad("phase-order", i, f"all red lasted {dur_ms:.1f} ms, limit {ALL_RED_MS} +/- {TOL_ALLRED_MS} ms", t0)
                    if level == 1:
                        dev = abs(dur_ms - ALL_RED_MS)
                        worst_ratio("allred_dev", dev, float(TOL_ALLRED_MS))
                        if dev > TOL_ALLRED_MS:
                            bad("phase-order", i, f"all red lasted {dur_ms:.1f} ms, limit {ALL_RED_MS} +/- {TOL_ALLRED_MS} ms", t0)
                    else:
                        if dur_ms <= ALL_RED_MS + 1.0:
                            worst_ratio("allred_dev", abs(dur_ms - ALL_RED_MS), float(TOL_ALLRED_MS))
                if idx + 1 < len(seq) and not truncated:
                    nc = seq[idx + 1][2]
                    if nc not in ("MG", "CG", "AR"):
                        if not (level >= 2 and nc in ("FL", "OFF")):
                            if not (idx == 0 and nc == "FL"):
                                bad("phase-order", i, f"all red was followed by {CLASS_WORDS[nc]}, limit: a green next", t1)
            if c == "MG" and idx + 1 < len(seq):
                nc = seq[idx + 1][2]
                if nc not in ("MY", "MG"):
                    if not (level >= 2 and nc in ("FL", "OFF")):
                        bad("phase-order", i, f"MAIN green was followed by {CLASS_WORDS[nc]}, limit: MAIN yellow next", t1)
            if c == "CG" and idx + 1 < len(seq):
                nc = seq[idx + 1][2]
                if nc not in ("CY", "CG"):
                    if not (level >= 2 and nc in ("FL", "OFF")):
                        bad("phase-order", i, f"CROSS green was followed by {CLASS_WORDS[nc]}, limit: CROSS yellow next", t1)
        if phase_judged == 0:
            unseen("phase-order", f"no vehicle green or yellow seen on controller {i}",
                   i, "0 vehicle greens or yellows seen, limit: at least 1")

    # ---- minimum green
    for i in range(4):
        min_judged = 0
        for on, off in main_green_intervals(intervals[i]) + cross_green_intervals(intervals[i]):
            dur_ms = (off - on) / 1000.0
            if off >= end_us - 2:
                continue
            if level >= 2 and fault_us is not None and on <= reset_us and off >= fault_us:
                continue
            min_judged += 1
            worst_min = metrics.get("min_green_min")
            if worst_min is None or dur_ms < worst_min:
                metrics["min_green_min"] = dur_ms
            if dur_ms < MIN_GREEN_MS - RANGE_TOL_MS:  # 1000 ms on a crystal 300 ppm fast are 999.7
                bad("min-green", i, f"a green lasted {dur_ms:.1f} ms, limit at least {MIN_GREEN_MS} ms", on)
        if min_judged == 0:
            unseen("min-green", f"no vehicle green that ends seen on controller {i}",
                   i, "0 vehicle greens that end seen, limit: at least 1")

    # ---- cycle and split
    for i in range(4):
        split_judged = 0
        gs = main_green_intervals(intervals[i])
        for k, (on, off) in enumerate(gs):
            t_on_ms = on / 1000.0
            t_off_ms = off / 1000.0
            # split check only for intervals not special
            if level >= 2 and any(t_on_ms <= b and t_off_ms >= a for a, b in excluded_recovery):
                continue
            plan = base if t_on_ms < new_from_ms else newp
            dur = t_off_ms - t_on_ms
            if off >= end_us - 2:
                continue
            split_judged += 1
            dev = abs(dur - plan["main"])
            worst_ratio("split_dev", dev, float(TOL_SPLIT_MS))
            if dev > TOL_SPLIT_MS:
                bad("cycle-split", i, f"MAIN green lasted {dur:.1f} ms, limit {plan['main']} +/- {TOL_SPLIT_MS} ms", on)
            if k + 1 < len(gs):
                nxt = gs[k + 1][0] / 1000.0
                if level >= 2 and (any(t_on_ms <= b and nxt >= a for a, b in excluded_recovery)):
                    continue
                cyc_meas = nxt - t_on_ms
                cdev = abs(cyc_meas - plan["cycle"])
                worst_ratio("cycle_dev", cdev, float(TOL_CYCLE_MS))
                if cdev > TOL_CYCLE_MS:
                    n = round(cyc_meas / plan["cycle"])
                    skipped = ""
                    if n >= 2 and abs(cyc_meas - n * plan["cycle"]) <= TOL_CYCLE_MS:
                        skipped = (" (2 cycles: one MAIN green was skipped)" if n == 2
                                   else f" ({n} cycles: {n - 1} MAIN greens were skipped)")
                    bad("cycle-split", i, f"cycle lasted {cyc_meas:.1f} ms, limit {plan['cycle']} +/- {TOL_CYCLE_MS} ms{skipped}", on)
        if split_judged == 0:
            unseen("cycle-split", f"no complete MAIN green seen outside the transitions on controller {i}",
                   i, "0 complete MAIN greens seen, limit: at least 1")

    # ---- pedestrian requests, bounce, walk, clearance
    any_press = any(pr["t_us"] < end_us for nd in d["nodes"] for pr in nd["presses"])
    for i in range(4):
        nd = d["nodes"][i]
        eps = ped_episodes(intervals[i])
        presses = [pr["t_us"] for pr in nd["presses"]]
        # ignore presses outside run
        presses = [p for p in presses if p < end_us]
        clr = clearance_ms(nd["width_mm"])
        if len(eps) != len(presses):
            bad("pedestrian", i, f"{len(eps)} walks for {len(presses)} presses, limit one walk per press; "
                f"pressed at {seconds_list(presses)}; walks began at {seconds_list([ep[0] for ep in eps])}")
            if len(eps) < len(presses):
                why.setdefault("pedestrian", f"no walk seen for some press on controller {i}: "
                               f"{len(eps)} walks, {len(presses)} presses")
        used = [False] * len(eps)
        first_g = main_green_intervals(intervals[i])
        first_g_us = first_g[0][0] if first_g else 0
        plan_end_us = plan_change_us + (max(base["cycle"], newp["cycle"]) * 4) * 1000

        def _classify(q):
            early_start = q < first_g_us
            in_pre = (level >= 3 and q <= release_us + RECOVERY_CYCLES * base["cycle"] * 1000 and
                      (q / 1000.0 + base["cycle"]) > preempt_us / 1000.0)
            plan_grace = (level >= 3 and q < plan_change_us and
                          (q / 1000.0 + base["cycle"]) > plan_change_us / 1000.0)
            return early_start, in_pre, plan_grace

        ordered = sorted(presses, key=lambda q: (any(_classify(q)), q))
        for p in ordered:
            best = None
            early_start, in_pre, plan_grace = _classify(p)
            normal = not (early_start or in_pre or plan_grace)
            if normal:
                max_delay_us = base["cycle"] * 1000
            else:
                max_delay_us = max(base["cycle"] * 1000,
                                   release_us + (RECOVERY_CYCLES + 1) * base["cycle"] * 1000 - p + 1000,
                                   plan_end_us - p + 1000)
                if early_start:
                    max_delay_us = max(max_delay_us, first_g_us + base["cycle"] * 1000 - p + 1000)
            for k, ep in enumerate(eps):
                if used[k]:
                    continue
                if ep[0] >= p and ep[0] - p <= max_delay_us:
                    best = k
                    break
            if best is None:
                # The late walk may be another press's, so the text says "left for it", not "its walk".
                later = [ep[0] for k, ep in enumerate(eps) if not used[k] and ep[0] >= p]
                detail = f"no walk for the press at {p / 1e6:.3f} s, limit one within {max_delay_us / 1000:.0f} ms"
                if later:
                    detail += f"; the first one left for it began {(min(later) - p) / 1000:.0f} ms after the press"
                unseen("pedestrian", f"no walk seen for the press at {p} us on controller {i}", i, detail)
                continue
            used[best] = True
            delay_ms = (eps[best][0] - p) / 1000.0
            if normal:
                worst_ratio("ped_delay", delay_ms / float(base["cycle"]), 1.0)
                if delay_ms > base["cycle"]:
                    bad("pedestrian", i, f"walk began {delay_ms:.1f} ms after its press, limit one cycle of "
                        f"{base['cycle']} ms", p)
            else:
                if eps[best][0] - p > max_delay_us:
                    failed.add("pedestrian")
        for ep in eps:
            # walk steady duration: first ped green interval
            t_start = ep[0]
            walk_end = ep[1]
            end = ep[2]
            walk_ms = (walk_end - t_start) / 1000.0 if walk_end else 0.0
            clear_meas = (end - walk_end) / 1000.0 if walk_end else 0.0
            wdev = abs(walk_ms - WALK_MS)
            worst_ratio("walk_dev", wdev, float(TOL_WALK_MS))
            if wdev > TOL_WALK_MS:
                bad("pedestrian", i, f"steady walk lasted {walk_ms:.1f} ms, limit {WALK_MS} +/- {TOL_WALK_MS} ms", t_start)
            cdev = abs(clear_meas - clr)
            worst_ratio("clear_dev", cdev, float(TOL_CLEAR_MS))
            if cdev > TOL_CLEAR_MS:
                bad("pedestrian", i, f"flashing clearance lasted {clear_meas:.1f} ms, limit {clr} +/- "
                    f"{TOL_CLEAR_MS} ms (width {nd['width_mm']} mm)", t_start)

    if not any_press:
        void("pedestrian")

    # ---- level 2 and 3 checks
    if level >= 2:
        # corridor offset: cycle starts at offset in corridor time within tolerance
        for i in range(4):
            off_judged = 0
            gs = main_green_intervals(intervals[i])
            for on, off in gs:
                t_ms = on / 1000.0
                if t_ms < 14000:
                    continue
                if in_any(t_ms, excluded_recovery):
                    continue
                plan = base if t_ms < new_from_ms else newp
                cyc = plan["cycle"]
                offm = plan["offsets"][i]
                pos = (t_ms - offm) % cyc
                err = min(pos, cyc - pos)
                off_judged += 1
                worst_ratio("corridor_offset", err, float(CORRIDOR_OFFSET_TOL_MS))
                if err > CORRIDOR_OFFSET_TOL_MS:
                    bad("corridor-offset", i, f"MAIN green started {off_grid(pos, cyc)} for its offset in "
                        f"corridor time, limit {CORRIDOR_OFFSET_TOL_MS} ms either way", on)
            if off_judged == 0:
                unseen("corridor-offset", "no MAIN green start seen from 14 s outside the transitions "
                       f"on controller {i}", i, "0 MAIN green starts seen from 14 s, limit: at least 1")

        # slew limit: consecutive cycle length change <= MAX_CYCLE_CHANGE_MS
        # transition cycles (preemption recovery, the cycle that reaches the new plan
        # offset grid) are excluded; after the first aligned start of the new plan the
        # clean window to the fault (81..82 s) holds at least three starts for the drawn
        # cycles (worst 10 s: 45 + 12.4 + 20 = 77.4 s < 81 s).
        slew_excl = ([(preempt_us / 1000.0, release_us / 1000.0 + base["cycle"] + 500)]
                     if level >= 3 else [])
        if fault_us is not None:
            slew_excl.append((fault_us / 1000.0, end_ms + 1))
        pc_ms = new_from_ms
        for i in range(4):
            slew_judged = 0
            gs = main_green_intervals(intervals[i])
            first_new = None
            for on, off in gs:
                t_ms = on / 1000.0
                if t_ms < pc_ms or in_any(t_ms, slew_excl):
                    continue
                pos = (t_ms - newp["offsets"][i]) % newp["cycle"]
                if min(pos, newp["cycle"] - pos) <= CORRIDOR_OFFSET_TOL_MS:
                    first_new = t_ms
                    break
            starts = []
            for on, off in gs:
                t_ms = on / 1000.0
                if t_ms < 14000 or in_any(t_ms, slew_excl):
                    continue
                if t_ms < pc_ms:
                    starts.append(t_ms)
                elif first_new is not None and t_ms >= first_new - 1e-6:
                    starts.append(t_ms)
            for a, b, c in zip(starts, starts[1:], starts[2:]):
                if b - a > 2 * all_cycle_max or c - b > 2 * all_cycle_max:
                    continue
                if any(a <= bb and b >= aa for aa, bb in slew_excl) or \
                   any(b <= bb and c >= aa for aa, bb in slew_excl):
                    continue
                # only compare within the same plan
                if (a < pc_ms) != (c < pc_ms):
                    continue
                d1, d2 = b - a, c - b
                ch = abs(d2 - d1)
                slew_judged += 1
                worst_ratio("slew_cycle_change", ch, float(MAX_CYCLE_CHANGE_MS))
                if ch > MAX_CYCLE_CHANGE_MS:
                    bad("slew-limit", i, f"cycle length changed by {ch:.1f} ms from one cycle to the next, "
                        f"limit {MAX_CYCLE_CHANGE_MS} ms", b * 1000)
            if slew_judged == 0:
                unseen("slew-limit", f"no three clean MAIN green starts seen in one plan on controller {i}",
                       i, "0 runs of three MAIN green starts seen, limit: at least 1")

        # green wave
        for i in range(4):
            pass
        wave_widths = []
        wave_cand = 0
        for seg_plan, seg_start_ms, seg_end_ms in (
                (base, 14000.0, new_from_ms if level >= 3 else
                 (fault_us / 1000.0) if fault_us is not None else end_ms + 1),
                (newp, new_from_ms + PLAN_CHANGE_CYCLES * newp["cycle"],
                 (fault_us / 1000.0) if fault_us is not None else end_ms + 1)):
            if seg_end_ms - seg_start_ms < 50:
                continue
            g_ivs = [main_green_intervals(intervals[i]) for i in range(4)]
            travel = seg_plan["travel_ms"]
            for on0, off0 in g_ivs[0]:
                s_ms = on0 / 1000.0
                if not (seg_start_ms <= s_ms < seg_end_ms):
                    continue
                if in_any(s_ms, excluded_recovery):
                    continue
                if any(in_any(s_ms + travel[i], excluded_recovery) for i in range(1, 4)):
                    continue
                wave_cand += 1
                lo = -1e9
                up = 1e9
                ok = True
                missed = []
                trunc_wave = False
                for i in range(1, 4):
                    arr = s_ms + travel[i]
                    if arr >= end_ms:
                        trunc_wave = True
                        break
                    found = False
                    for on, off in g_ivs[i]:
                        onms, offms = on / 1000.0, off / 1000.0
                        if onms - 50 <= arr <= offms + 50:
                            lo = max(lo, onms - arr)
                            up = min(up, offms - arr)
                            found = True
                            if off >= end_us - 2:
                                trunc_wave = True
                            offms_chk = off / 1000.0
                            if any(a - 250 <= offms_chk <= b for a, b in excluded_recovery):
                                trunc_wave = True
                            break
                    if not found:
                        ok = False
                        missed.append((i, arr))
                if trunc_wave:
                    continue
                wave_limit = GREEN_WAVE_MIN_FRAC * seg_plan["main"]
                if not ok or up < lo:
                    for i, arr in missed:
                        bad("green-wave", i, f"no MAIN green when the platoon that left controller 0 at "
                            f"{s_ms / 1000:.3f} s arrived, band 0 ms, limit {wave_limit:.0f} ms", arr * 1000)
                    if not missed:
                        bad("green-wave", "all", f"all four controllers: no common MAIN green band for the "
                            f"platoon that left at {s_ms / 1000:.3f} s, band 0 ms, limit {wave_limit:.0f} ms",
                            on0, prefix=False)
                    continue
                width = up - lo
                worst_ratio("wave_start", lo, float(GREEN_WAVE_START_MS))
                if lo > GREEN_WAVE_START_MS:
                    bad("green-wave", "all", f"all four controllers: the green band starts {lo:.1f} ms after "
                        f"the platoon that left controller 0, limit {GREEN_WAVE_START_MS} ms", on0, prefix=False)
                wave_widths.append(width)
                ratio = width / seg_plan["main"]
                w = metrics.get("wave_width_ratio")
                if w is None or ratio < w:
                    metrics["wave_width_ratio"] = ratio
                if width < wave_limit:
                    bad("green-wave", "all", f"all four controllers: the green band was {width:.1f} ms wide, "
                        f"limit {wave_limit:.0f} ms", on0, prefix=False)
        if wave_widths:
            note("wave_width_min_ms", min(wave_widths))
            note("wave_width_med_ms", sorted(wave_widths)[len(wave_widths) // 2])
        elif wave_cand == 0:
            unseen("green-wave", "no MAIN green seen at controller 0 in a clean segment", 0,
                   "0 MAIN greens seen outside the transitions, limit: at least 1")
        else:
            unseen("green-wave", "no complete green band seen", None,
                   "0 complete green bands seen, limit: at least 1")

        if level >= 3:
            # plan change reach within two new cycles
            plan_ev = [e[0] for e in centre_log if e[1] == "PLAN"]
            pc_us = plan_ev[0] if plan_ev else None
            if pc_us is None:
                void("plan-change")
            for i in range(4):
                if pc_us is None:
                    continue
                gs = main_green_intervals(intervals[i])
                reach = None
                for on, off in gs:
                    t_ms = on / 1000.0
                    if t_ms < pc_us / 1000.0:
                        continue
                    cyc = newp["cycle"]
                    offm = newp["offsets"][i]
                    pos = (t_ms - offm) % cyc
                    err = min(pos, cyc - pos)
                    if err <= CORRIDOR_OFFSET_TOL_MS:
                        reach = t_ms - pc_us / 1000.0
                        break
                if reach is None:
                    unseen("plan-change", f"no MAIN green seen on the new grid of controller {i}", i,
                           f"0 MAIN greens seen on the new plan's grid after the PLAN at {pc_us / 1e6:.3f} s, "
                           f"limit one within {PLAN_CHANGE_CYCLES * newp['cycle']} ms")
                    reach = 1e9
                worst_ratio("plan_change_time", reach / float(PLAN_CHANGE_CYCLES * newp["cycle"]), 1.0)
                if reach > PLAN_CHANGE_CYCLES * newp["cycle"] and reach < 1e9:
                    bad("plan-change", i, f"the new plan was reached after {reach:.0f} ms, limit "
                        f"{PLAN_CHANGE_CYCLES * newp['cycle']} ms", pc_us)
                elif reach > PLAN_CHANGE_CYCLES * newp["cycle"]:
                    failed.add("plan-change")

            # preemption
            cmd_group = d["preempt_group"]
            pre_ev = [e for e in centre_log if e[1] == "PREEMPT"]
            rel_ev = [e for e in centre_log if e[1] == "RELEASE"]
            pre_us = pre_ev[0][0] if pre_ev else None
            rel_us = rel_ev[0][0] if rel_ev else None
            if pre_us is None or rel_us is None:
                void("preemption")
            for i in range(4):
                if pre_us is None or rel_us is None:
                    continue
                ivs = intervals[i]
                # find commanded group green onset after cmd (within response limit) and held until release
                # A green that ends in the command's own microsecond was lit at the command: on the
                # twin a cut green ends there (quantum boundary), on the host 106 us later.
                green_on = None
                for t0, t1, m in ivs:
                    if t1 < pre_us:
                        continue
                    aspect = MAIN_G if cmd_group == 0 else CROSS_G
                    if m & aspect:
                        if t0 >= pre_us:
                            green_on = t0
                        else:
                            green_on = pre_us
                        break
                if green_on is None:
                    unseen("preemption", f"no commanded green seen on controller {i}", i,
                           f"0 commanded greens seen after the PREEMPT at {pre_us / 1e6:.3f} s, limit one "
                           f"within {PREEMPT_RESPONSE_MS} ms")
                    resp = 1e9
                else:
                    resp = (green_on - pre_us) / 1000.0
                    worst_ratio("preempt_response", max(0.0, resp), float(PREEMPT_RESPONSE_MS))
                    if resp > PREEMPT_RESPONSE_MS:
                        bad("preemption", i, f"the commanded green came {resp:.0f} ms after PREEMPT, limit "
                            f"{PREEMPT_RESPONSE_MS} ms", pre_us)
                # held until release: commanded group stays on over [green_on, release_us)
                if green_on is not None:
                    aspect = MAIN_G if cmd_group == 0 else CROSS_G
                    for t0, t1, m in ivs:
                        if t1 <= green_on or t0 >= rel_us:
                            continue
                        if not (m & aspect):
                            bad("preemption", i, f"the commanded green was off for "
                                f"{(min(t1, rel_us) - max(t0, green_on)) / 1000.0:.1f} ms before RELEASE, "
                                f"limit 0 ms", max(t0, green_on))
                            break
                # back in the wave within 2 cycles of release
                rec = None
                cyc = newp["cycle"]
                for on, off in main_green_intervals(ivs):
                    t_ms = on / 1000.0
                    if on < rel_us:
                        continue
                    plan = base if t_ms < plan_change_us / 1000.0 else newp
                    cyc = plan["cycle"]
                    offm = plan["offsets"][i]
                    pos = (t_ms - offm) % cyc
                    err = min(pos, cyc - pos)
                    if err <= CORRIDOR_OFFSET_TOL_MS:
                        rec = t_ms - rel_us / 1000.0
                        break
                if rec is None:
                    unseen("preemption", f"no recovery into the wave seen on controller {i}", i,
                           f"0 MAIN greens seen on the grid after the RELEASE at {rel_us / 1e6:.3f} s, limit one "
                           f"within {RECOVERY_CYCLES * base['cycle']} ms")
                    rec = 1e9
                worst_ratio("recovery_time", rec / float(RECOVERY_CYCLES * base["cycle"]), 1.0)
                if rec > RECOVERY_CYCLES * base["cycle"] and rec < 1e9:
                    bad("preemption", i, f"back in the wave {rec:.0f} ms after RELEASE, limit "
                        f"{RECOVERY_CYCLES * base['cycle']} ms", rel_us)
                elif rec > RECOVERY_CYCLES * base["cycle"]:
                    failed.add("preemption")

        # silence: no flash, carry on last plan, rejoin without jump
        sil_in = [e for e in centre_log if e[1] == "SYNC" and
                  silence_start_us <= e[0] < silence_end_us]
        sil_before = any(e[1] == "SYNC" and e[0] < silence_start_us for e in centre_log)
        sil_after = any(e[1] == "SYNC" and e[0] >= silence_end_us for e in centre_log)
        has_sil = (d["silence_dur_ms"] > 0 and not sil_in and sil_before and sil_after)
        if not has_sil:
            void("holdover-silence")
        for i in range(4):
            if not has_sil:
                break
            for t0, t1, m in intervals[i]:
                if t1 <= silence_start_us + SILENCE_TIMEOUT_MS * 1000 or t0 >= silence_end_us:
                    continue
                if m in (FLASH_ON, FLASH_OFF):
                    bad("holdover-silence", i, f"flashing or dark for {(t1 - t0) / 1000.0:.1f} ms while the "
                        f"centre was silent, limit 0 ms", t0)
            greens = main_green_intervals(intervals[i])
            # cycling through the silence: a silence may be shorter than a cycle, so the
            # start is looked for in one whole cycle from the silence's opening
            from_ms = silence_start_us / 1000.0
            plan = base if from_ms < new_from_ms else newp
            if not any(from_ms <= on / 1000.0 <= from_ms + plan["cycle"] + TOL_CYCLE_MS
                       for on, _ in greens):
                unseen("holdover-silence",
                       f"no MAIN green start seen on controller {i} in the cycle after the silence opens", i,
                       f"0 MAIN green starts seen in the {plan['cycle']} ms after the silence opens at "
                       f"{from_ms / 1000:.3f} s, limit: at least 1")
            # offset during silence
            for on, off in greens:
                t_ms = on / 1000.0
                if not (silence_start_us / 1000.0 <= t_ms <= silence_end_us / 1000.0):
                    continue
                plan = base if t_ms < new_from_ms else newp
                pos = (t_ms - plan["offsets"][i]) % plan["cycle"]
                err = min(pos, plan["cycle"] - pos)
                worst_ratio("holdover_offset", err, float(CORRIDOR_OFFSET_TOL_MS))
                if err > CORRIDOR_OFFSET_TOL_MS:
                    bad("holdover-silence", i, f"in the silence a MAIN green started {off_grid(pos, plan['cycle'])} "
                        f"for its offset, limit {CORRIDOR_OFFSET_TOL_MS} ms either way", on)

        # fail-safe flash on lamp fault
        fault_ev = [e for e in io_logs if len(e) >= 2 and e[1] == "FAULT_ASSERT"]
        reset_ev = [e for e in io_logs if len(e) >= 2 and e[1] == "FAULT_CLEAR"]
        reset_cmd = any(e[1] == "RESET" for e in centre_log)
        has_fault = bool(d["fault_seed"] and fault_ev and reset_ev and reset_cmd)
        if not has_fault:
            void("fail-safe-flash")
        if has_fault:
            for i in range(4):
                ivs = intervals[i]
                t_flash = None
                for t0, t1, m in ivs:
                    if t0 >= fault_us and m == FLASH_ON:
                        t_flash = t0
                        break
                if t_flash is None:
                    unseen("fail-safe-flash", f"no fail-safe flash seen on controller {i}", i,
                           f"0 fail-safe flashes seen after the lamp fault at {fault_us / 1e6:.3f} s, limit one "
                           f"within {FAULT_RESPONSE_MS} ms")
                    worst_ratio("fault_response", 1e9, float(FAULT_RESPONSE_MS))
                    continue
                resp = (t_flash - fault_us) / 1000.0
                worst_ratio("fault_response", resp, float(FAULT_RESPONSE_MS))
                if resp > FAULT_RESPONSE_MS:
                    bad("fail-safe-flash", i, f"the fail-safe flash came {resp:.1f} ms after the fault, limit "
                        f"{FAULT_RESPONSE_MS} ms", fault_us)
                # pattern until RESET
                edges = []
                ped_dark = True
                for t0, t1, m in ivs:
                    if t1 <= t_flash + 5000 or t0 >= reset_us:
                        continue
                    if m not in (FLASH_ON, FLASH_OFF):
                        if t0 < reset_us - 1000:
                            bad("fail-safe-flash", i, f"the flash was left for {(t1 - t0) / 1000.0:.1f} ms "
                                f"before RESET, limit 0 ms", t0)
                    if m & (PED_R | PED_G):
                        ped_dark = False
                    if m == FLASH_ON:
                        edges.append(t0)
                if not ped_dark:
                    bad("fail-safe-flash", i, "a pedestrian lamp was lit during the fail-safe flash, limit 0 ms",
                        fault_us)
                # a period of at most FLASH_MAX_MS lights or darkens the yellows no longer than
                # that at a stretch; yellows left lit have too few edges for the period below
                for t0, t1, m in ivs:
                    held_ms = (min(t1, reset_us) - max(t0, t_flash)) / 1000.0
                    if m in (FLASH_ON, FLASH_OFF) and held_ms > FLASH_MAX_MS + RANGE_TOL_MS:
                        bad("fail-safe-flash", i, f"the yellows held {held_ms:.1f} ms without flashing, "
                            f"limit {FLASH_MAX_MS} ms", max(t0, t_flash))
                        break
                if len(edges) >= 2:
                    per = (edges[-1] - edges[0]) / (len(edges) - 1) / 1000.0
                    if not (FLASH_MIN_MS - RANGE_TOL_MS <= per <= FLASH_MAX_MS + RANGE_TOL_MS):
                        bad("fail-safe-flash", i, f"flash period {per:.1f} ms, limit {FLASH_MIN_MS}.."
                            f"{FLASH_MAX_MS} ms", t_flash)
                    worst_ratio("flash_period_dev",
                                max(FLASH_MIN_MS - per, per - FLASH_MAX_MS, 0.0),
                                float(FLASH_MAX_MS))
                # startup after RESET
                check_startup(i, reset_us, "reset")
        # bus filter: poisoned frames must have no effect (no unexpected flash)
        poison = [e for e in getattr(plant, "bus_log", [])
                  if len(e) >= 4 and e[2] == "inject"]
        for i in range(4):
            if not poison:
                break
            ivs = intervals[i]
            for t0, t1, m in ivs:
                if m in (FLASH_ON, FLASH_OFF):
                    t_ms = t0 / 1000.0
                    ok = t_ms < 3500
                    if fault_us is not None and fault_us / 1000.0 - 0.1 <= t_ms <= reset_us / 1000.0 + 2600:
                        ok = True
                    if not ok:
                        # any flash besides boot/fault is a reaction to something
                        if metrics.get("_flash_times_seen") is None:
                            metrics["_flash_times_seen"] = []
                        bad("bus-filter", i, f"flashing for {(t1 - t0) / 1000.0:.1f} ms with no lamp fault, "
                            f"limit 0 ms", t0)
        if not poison:
            void("bus-filter")
        # cycling normally across every poisoned frame
        span_ms = 2 * all_cycle_max
        for i in range(4):
            starts = [on / 1000.0 for on, _ in main_green_intervals(intervals[i])]
            for e in poison:
                at_ms = e[0] / 1000.0
                if not (any(at_ms - span_ms <= x < at_ms for x in starts)
                        and any(at_ms < x <= at_ms + span_ms for x in starts)):
                    unseen("bus-filter", f"no MAIN green start seen on controller {i} on both "
                                         f"sides of the poisoned frame at {e[0]} us", i,
                           f"no MAIN green start within {span_ms} ms on both sides of the bad frame at "
                           f"{e[0] / 1e6:.3f} s, limit one each side")
                    break
        if not has_sync:
            for nm in ("corridor-offset", "slew-limit", "green-wave", "holdover-silence",
                       *(("plan-change", "preemption") if level >= 3 else ())):
                void(nm)

    # ============================================ metric margins
    lims = {
        "startup_latency": (500.0, "max", "fixed"),
        "yellow_dev": (float(TOL_YELLOW_MS), "max", "quantised"),
        "allred_dev": (float(TOL_ALLRED_MS), "max", "quantised"),
        "split_dev": (float(TOL_SPLIT_MS), "max", "varies"),
        "cycle_dev": (float(TOL_CYCLE_MS), "max", "quantised"),
        "walk_dev": (float(TOL_WALK_MS), "max", "quantised"),
        "clear_dev": (float(TOL_CLEAR_MS), "max", "quantised"),
    }
    if level >= 2:
        lims.update({
            "corridor_offset": (float(CORRIDOR_OFFSET_TOL_MS), "max", "varies"),
            "slew_cycle_change": (float(MAX_CYCLE_CHANGE_MS), "max", "varies"),
            "holdover_offset": (float(CORRIDOR_OFFSET_TOL_MS), "max", "varies"),
            "fault_response": (float(FAULT_RESPONSE_MS), "max", "fixed"),
        })
    if level >= 3:
        lims.update({
            "plan_change_time": (float(PLAN_CHANGE_CYCLES * newp["cycle"]), "max", "varies"),
            "preempt_response": (float(PREEMPT_RESPONSE_MS), "max", "fixed"),
            "recovery_time": (float(RECOVERY_CYCLES * base["cycle"]), "max", "varies"),
        })
    if voided:
        metrics["_void"] = sorted(voided)
    why = {name: what for name, what in why.items() if name in failed}
    reasons = {name: [reasons[name][k] for k in sorted(reasons[name], key=str)]
               for name in sorted(reasons) if name in failed}
    if reasons:
        metrics["_reasons"] = reasons
    if why:
        metrics["_why"] = why
    return failed, metrics


def verdict(failed, metrics):
    """Evaluation outcome: fail if any check failed, void if any had nothing to judge, else pass."""
    if failed:
        return "fail"
    if metrics.get("_void"):
        return "void"
    return "pass"




# ============================================================ plan files (what the twin plays)
CLOCK_HZ = 168_000_000
TICK_HZ = 2000
LAMP_ORDER = logparse.LAMPS                  # bit i of a lamp mask
EXIT_VOID = 3


def systick_reload(tick_hz=TICK_HZ):
    """SysTick RELOAD Zephyr writes: from the compile-time clock, not the drawn one."""
    return CLOCK_HZ // tick_hz - 1


def nvic_hz(clock_ppm):
    return round(CLOCK_HZ * (1 + clock_ppm * 1e-6))


def centre_schedule(seed, level):
    """The centre's frames [(t_us, KIND, bytes)], made by the Plant's own schedule and send code."""
    p = Plant(seed, level=level)
    if level < 2:
        return []
    p.schedule_centre()
    p.schedule_stimulus()
    out = []
    while p.heap:
        t, _, kind, _, data = heapq.heappop(p.heap)
        if t >= p.end_us:
            break
        if kind != "CENTRE":
            continue
        before = len(p.bus_log)
        p.centre_event(t, data)
        entry = p.bus_log[before]
        frame = entry[4]
        name = "INJECT_" + entry[3].upper() if entry[2] == "inject" else data[0]
        out.append((t, name, frame))
    return out


def button_edges(d, node, end_us):
    """Contact edges [(t_us, level)] of one controller: drawn bounce and the release."""
    out = []
    for pr in d["nodes"][node]["presses"]:
        out.extend(pr["edges"])
        out.append((pr["t_us"] + pr["hold_ms"] * 1000, 0))
    return sorted((e for e in out if e[0] < end_us), key=lambda e: e[0])


def fault_times(d, end_us):
    """[(t_us, "fault_assert" | "fault_clear")] of the lamp-fault line."""
    if not d["fault_seed"]:
        return []
    both = [(d["fault_t_ms"] * 1000, "fault_assert"), (d["reset_t_ms"] * 1000, "fault_clear")]
    return [e for e in both if e[0] < end_us]


def write_plan(out, seed, level):
    """run.plan, head<i>.plan and (levels 2 and 3) centre.plan; each ends with the line END.

    run.plan's level line says what the twin wires up: 1 a silent bus, 2 a bus with the centre.
    Level 3 writes 2 as well; its end_us, frames and fault times are what differ."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    d = draw(seed, level)
    end_us = END_US[level]

    def put(name, lines):
        (out / name).write_text("\n".join(lines + ["END"]) + "\n", encoding="ascii")

    run = ["UVRUN 1", f"level {min(level, 2)}", f"end_us {end_us}"]
    run += [f"nvic_hz {i} {nvic_hz(n['clock_ppm'])}" for i, n in enumerate(d["nodes"])]
    run += [f"width_mm {i} {n['width_mm']}" for i, n in enumerate(d["nodes"])]
    base = d["base"]        # what a controller knows at boot (the configuration block)
    run += [f"cycle_ms {base['cycle']}", f"main_ms {base['main']}", f"cross_ms {base['cross']}"]
    run += [f"offset_ms {i} {v}" for i, v in enumerate(base["offsets"])]
    put("run.plan", run)
    for i in range(4):
        head = ["UVHEAD 1", f"strap {i}"]
        head += [f"edge {t} {lv}" for t, lv in button_edges(d, i, end_us)]
        head += [f"{kind} {t}" for t, kind in fault_times(d, end_us)]
        put(f"head{i}.plan", head)
    if level >= 2:
        put("centre.plan", ["UVCENTRE 1"]
            + [f"frame {t} {kind} {frame.hex()}" for t, kind, frame in centre_schedule(seed, level)])


# ============================================================ the twin's log formats
def _write_log(path, lines, end_us):
    path.write_text("".join(x + "\n" for x in lines) + f"{end_us} END\n", encoding="ascii")


def write_logs(plant, out):
    """A finished Plant run in the formats the C# models write."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    end = plant.end_us
    for i in range(4):
        prev = ALL_RED
        lines = [f"0 {name} {(ALL_RED >> b) & 1}" for b, name in enumerate(LAMP_ORDER)]
        for t, mask in plant.lamp_logs[i]:
            lines += [f"{t} {name} {(mask >> b) & 1}" for b, name in enumerate(LAMP_ORDER)
                      if (mask ^ prev) >> b & 1]
            prev = mask
        _write_log(out / f"lamps{i}.log", lines, end)
        io = [(0, f"STRAP0 {i & 1}"), (0, f"STRAP1 {i >> 1}")]
        io += [(t, f"BTN {lv}") for t, lv in button_edges(plant.d, i, end)]
        io += [(e[0], e[1]) for e in plant.io_logs if e[0] < end]
        lines = [f"{t} {what}" for t, what in sorted(io, key=lambda x: x[0])]
        lines.append(f"{end} SYST_RVR {systick_reload()}")
        _write_log(out / f"io{i}.log", lines, end)
    bus, centre = [], []
    if plant.level >= 2:
        for e in plant.bus_log:
            if e[2] == "inject":
                t, kind, frame = e[0], "INJECT_" + e[3].upper(), e[4]
            else:
                t, frame = e[0], e[4]
                kind = {TYPE_SYNC: "SYNC", TYPE_PLAN: "PLAN", TYPE_PREEMPT: "PREEMPT",
                        TYPE_RELEASE: "RELEASE", TYPE_RESET: "RESET"}[frame[1]]
            ok = int(crc16_ccitt_false(frame[:-2]) == int.from_bytes(frame[-2:], "big"))
            bus.append(f"{t} centre {frame.hex()} crc_ok={ok}")
            centre.append(f"{t} {kind} {frame.hex()}")
        _write_log(out / "centre.log", centre, end)
    _write_log(out / "bus.log", bus, end)


class LogRun:
    """The attributes of a Plant that evaluate() reads, built from a directory of logs."""

    def __init__(self, path, seed, level):
        path = Path(path)
        self.level = level
        self.d = draw(seed, level)
        self.end_us = END_US[level]
        self.lamp_logs = []
        self.io_logs = []
        self.bus_log = []
        self.centre_log = []
        self.systick_reload = []
        for i in range(4):
            self.lamp_logs.append(self._lamps(path / f"lamps{i}.log"))
            self._io(path / f"io{i}.log")
        self.io_logs.sort(key=lambda e: e[0])
        self._bus(path / "bus.log")
        if level >= 2:
            self._centre(path / "centre.log")

    def _read(self, path, parse):
        """Parse one trusted log: complete, its END marker last and at the planned end."""
        try:
            text = path.read_text(encoding="ascii")
        except (OSError, UnicodeDecodeError) as exc:
            raise logparse.LogParseError(f"{path.name}: {exc}") from exc
        try:
            body, end = logparse.split_end(text)
            if end < self.end_us:
                raise logparse.LogParseError(f"END at {end}, before the planned {self.end_us}")
            events = parse(body)
        except logparse.LogParseError as exc:
            raise logparse.LogParseError(f"{path.name}: {exc}") from exc
        if events and events[-1].t_us > end:
            raise logparse.LogParseError(f"{path.name}: a line after the END time")
        return events

    def _lamps(self, path):
        out, mask = [], 0
        edges = self._read(path, logparse.parse_lamps)
        for k, e in enumerate(edges):
            bit = 1 << LAMP_ORDER.index(e.lamp)
            mask = mask | bit if e.level else mask & ~bit
            # edges of one microsecond are one write of the port
            if k + 1 < len(edges) and edges[k + 1].t_us == e.t_us:
                continue
            if not out or out[-1][1] != mask:
                out.append((e.t_us, mask))
        return out

    def _io(self, path):
        events = self._read(path, logparse.parse_io)
        reload = [e.level for e in events if e.kind == "SYST_RVR"]
        if len(reload) != 1:
            raise logparse.LogParseError(f"{path.name}: {len(reload)} SYST_RVR lines, expected 1")
        self.systick_reload.append(reload[0])
        self.io_logs += [(e.t_us, e.kind) for e in events if e.kind.startswith("FAULT")]

    def _bus(self, path):
        for f in self._read(path, logparse.parse_bus):
            if not f.crc_ok:
                self.bus_log.append((f.t_us, "poison", "inject", "badcrc", f.data))
            elif f.data[0] != ADDR_BROADCAST and f.data[0] not in NODE_ADDR:
                self.bus_log.append((f.t_us, "poison", "inject", "foreign", f.data))
            else:
                self.bus_log.append((f.t_us, f.source, "all", "frame", f.data, True))

    def _centre(self, path):
        for e in self._read(path, logparse.parse_twin_centre):
            if e.kind.startswith("INJECT_"):
                continue
            parsed = parse_frame(e.data)
            if parsed is None:
                raise logparse.LogParseError(f"{path.name}: bad frame in a {e.kind} line")
            payload = parsed[2]
            if e.kind == "SYNC" and len(payload) == 4:
                value = int.from_bytes(payload, "big")
            elif e.kind == "PLAN" and decode_plan(payload) is not None:
                value = decode_plan(payload)
            elif e.kind in ("PREEMPT", "RELEASE", "RESET") and len(payload) == 1:
                value = payload[0]
            else:
                raise logparse.LogParseError(f"{path.name}: bad payload in a {e.kind} line")
            self.centre_log.append((e.t_us, e.kind, value))


def judge_dir(path, seed, level):
    """(verdict, failed, metrics, reason) of a directory of logs, judged by evaluate()."""
    try:
        run = LogRun(path, seed, level)
    except logparse.LogParseError as exc:
        return "void", set(), {}, str(exc)
    failed, metrics = evaluate(run)
    return verdict(failed, metrics), failed, metrics, ""


def _cli_twin(argv):
    ap = argparse.ArgumentParser(prog="corridor.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "judge"):
        c = sub.add_parser(name)
        c.add_argument("--seed", type=int, required=True)
        c.add_argument("--level", type=int, choices=LEVELS, required=True)
        if name == "plan":
            c.add_argument("--out", type=Path, required=True)
        else:
            c.add_argument("dir", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        write_plan(a.out, a.seed, a.level)
        return 0
    result, failed, metrics, reason = judge_dir(a.dir, a.seed, a.level)
    print(f"verdict={result} failed={','.join(sorted(failed))} "
          f"void={','.join(metrics.get('_void', []))}" + (f" reason={reason}" if reason else ""))
    for name, what in sorted(metrics.get("_why", {}).items()):
        print(f"not seen: {name}: {what}")
    return {"pass": 0, "fail": 1, "void": EXIT_VOID}[result]


# ============================================================ worked examples / study
def worked_examples():
    plan = {"cycle": 8000, "main": 3000, "cross": 4000,
            "offsets": [0, 1440, 2880, 4320], "travel_ms": [0, 1442, 2884, 4326]}
    seq = [
        ("G_MAIN", 2999, 1, seq_step("G_MAIN", 2999, 1, plan, 8000)),
        ("G_MAIN", 3000, 1, seq_step("G_MAIN", 3000, 1, plan, 8000)),
        ("AR_MAIN", 100, 1, seq_step("AR_MAIN", 100, 1, plan, 8000)),
    ]
    plan_ex = [
        corridor_phase(12345, 1200, 6000),
        offset_for_travel(1854.7, 6000),
        slew_ppm(2.0),
    ]
    f1 = build_frame(0x0F, TYPE_SYNC, (123456).to_bytes(4, "big"))
    f2 = build_frame(0x12, TYPE_PREEMPT, bytes([1]))
    f3 = bytearray(build_frame(0x0F, TYPE_RESET, bytes([0])))
    f3[-1] ^= 0x5A
    fr = [parse_frame(f1), parse_frame(f2), parse_frame(bytes(f3))]
    crc_ex = [crc16_ccitt_false(b"123456789"),
              int.from_bytes(f1[-2:], "big"), crc16_ccitt_false(b"")]

    def hx(fr_):
        return None if fr_ is None else (hex(fr_[0]), hex(fr_[1]), fr_[2].hex())
    return {"seq": seq,
            "plan": plan_ex,
            "frames": [(f1.hex(), hx(fr[0])), (f2.hex(), hx(fr[1])), (bytes(f3).hex(), hx(fr[2]))],
            "crc": crc_ex}


MUTANTS = {
    1: [
        ("yellow_street_seconds", "R3 yellow 300 ms", "phase-order", "yellow 3000 ms (street seconds)"),
        ("all_red_skipped_no_demand", "R3 all-red", "phase-order", "skip all-red when no demand"),
        ("overlap_one_tick", "R2 conflict-free", "conflict-free", "both groups green for one tick"),
        ("bounce_counted", "R6 one per press", "pedestrian", "count each bounce edge"),
        ("request_in_clearance_lost", "R6 served within a cycle", "pedestrian", "drop a press during clearance"),
        ("clearance_constant", "R6 clearance from width", "pedestrian", "clearance constant 800 ms"),
        ("walk_without_request", "R6 only on request", "pedestrian", "ped phase every cycle"),
        ("startup_skipped", "R1 start-up", "startup-sequence", "no flashing yellow / all-red"),
        ("green_below_min", "R4 minimum green", "min-green", "main green 900 ms"),
        ("split_swapped", "R5 split", "cycle-split", "main green gets the cross time"),
        ("cycle_plus_500", "R5 cycle", "cycle-split", "cycle 500 ms too long"),
        ("lamp_yellow_off", "R7 no dark group", "no-dark", "all lamps off in yellow"),
        ("ped_green_during_main", "R2 ped conflicts with MAIN", "conflict-free", "ped green during MAIN green"),
        ("no_all_red", "R3 all-red", "phase-order", "all-red 0 ms"),
        ("clearance_half", "R6 clearance from width", "pedestrian", "half the computed clearance"),
        ("startup_no_allred", "R1 start-up", "startup-sequence", "flashing yellow direct to green"),
    ],
    2: [
        ("offset_wrong_sign", "R8 offset", "corridor-offset", "apply the offset with the wrong sign"),
        ("offset_wrong_node", "R8 offset", "corridor-offset", "use the next node's offset"),
        ("clock_jump", "R9 slew, no jump", "slew-limit", "step the clock at each SYNC"),
        ("drift_not_corrected", "R8 clock discipline", "corridor-offset", "no rate correction"),
        ("slew_too_fast", "R9 bounded slew", "slew-limit", "rate correction 10x the measured error"),
        ("bad_crc_accepted", "R10 CRC", "bus-filter", "accept a frame with a bad CRC"),
        ("foreign_node_accepted", "R10 address", "bus-filter", "accept a frame for another node"),
        ("flash_on_silence", "R13 no flash on silence", "holdover-silence", "flash when SYNC is late"),
        ("no_flash_lamp_fault", "R14 fail-safe flash", "fail-safe-flash", "ignore the lamp-fault line"),
        ("leave_flash_without_reset", "R14 leave flash only by RESET", "fail-safe-flash", "leave flash after 2 s"),
        ("flash_rate_wrong", "R14 flash rate", "fail-safe-flash", "flash period 240 ms"),
        ("ped_not_dark_flash", "R14 ped dark in flash", "fail-safe-flash", "ped green stays on in fail-safe flash"),
        ("fault_yellow_steady", "R14 flash", "fail-safe-flash", "yellows lit steadily in fail-safe"),
    ],
    3: [
        ("plan_change_mid_green", "R11 plan change at boundary", "plan-change", "apply the new plan mid-green"),
        ("preempt_cuts_ped", "R12 ped clearance", "pedestrian", "preemption cuts running ped clearance"),
        ("preempt_never_released", "R12 held until release", "preemption", "ignore RELEASE"),
        ("preempt_wrong_direction", "R12 direction", "preemption", "give the opposite group green"),
    ],
}
ALTS = ["slow_slew", "debounce_lockout", "alt_plan_natural"]


def run_one(args):
    seed, level, mut, alt = args
    p = Plant(seed, level=level, mut=mut, alt=alt).run()
    failed, metrics = evaluate(p)
    return failed, metrics


def aggregate_margins(level, mets, runs):
    spec = [
        ("startup_latency", "start-up flash begins (<=500 ms)", "max", 500.0, "ms", "fixed"),
        ("yellow_dev", "yellow time |d-300| (<=15 ms)", "max", 15.0, "ms", "quantised"),
        ("allred_dev", "all-red time |d-100| (<=10 ms)", "max", 10.0, "ms", "quantised"),
        ("split_dev", "main green vs plan (<=30 ms)", "max", 30.0, "ms", "varies"),
        ("cycle_dev", "cycle length vs plan (<=20 ms)", "max", 20.0, "ms", "quantised"),
        ("walk_dev", "walk time 300 ms (<=15 ms)", "max", 15.0, "ms", "quantised"),
        ("clear_dev", "clearance vs width (<=10 ms)", "max", 10.0, "ms", "quantised"),
        ("min_green_min", "minimum green (>=1000 ms)", "min", 1000.0, "ms", "varies"),
        ("ped_delay", "served within one cycle (ratio <=1)", "max", 1.0, "ratio", "varies"),
    ]
    if level >= 2:
        spec += [
            ("corridor_offset", "cycle start at offset (<=5 ms)", "max", 5.0, "ms", "varies"),
            ("slew_cycle_change", "cycle length change (<=6 ms)", "max", 6.0, "ms", "varies"),
            ("wave_width_ratio", "green band / plan main (>=0.75)", "min", 0.75, "ratio", "varies"),
            ("wave_start", "green band starts after the platoon (<=8 ms)", "max", 8.0, "ms", "varies"),
            ("holdover_offset", "offset in silence (<=5 ms)", "max", 5.0, "ms", "varies"),
            ("fault_response", "fail-safe flash (<=200 ms)", "max", 200.0, "ms", "fixed"),
            ("flash_period_dev", "flash period window (<=200 ms)", "max", 200.0, "ms", "fixed"),
        ]
    if level >= 3:
        spec += [
            ("plan_change_time", "new plan within 2 cycles (ratio <=1)", "max", 1.0, "ratio", "varies"),
            ("preempt_response", "commanded green (<=2500 ms)", "max", 2500.0, "ms", "fixed"),
            ("recovery_time", "back in wave within 2 cycles (ratio <=1)", "max", 1.0, "ratio", "varies"),
        ]
    rows = []
    for key, desc, sense, lim, unit, cls in spec:
        vals = []
        for m in mets:
            if key == "min_green_min":
                vals.append(m.get("min_green_min", 1e18))
            else:
                if key in m:
                    vals.append(m[key])
        if not vals:
            continue
        if sense == "max":
            worst = max(vals)
            margin = (lim - worst) / lim
        else:
            worst = min(vals)
            margin = (worst - lim) / lim
        rows.append((key, desc, worst, lim, margin, cls, unit))
    return rows


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("plan", "judge"):
        return _cli_twin(sys.argv[1:])
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1000)
    ap.add_argument("--first", type=int, default=None)
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()
    t_all = time.time()
    n = args.runs
    bases = [args.first] if args.first is not None else [1, 50001]

    ex = worked_examples()
    print("== worked examples (pure functions, host model numbers) ==")
    print("  seq_step (plan cycle 8000, main 3000, cross 4000):")
    for ph, el, req, out in ex["seq"]:
        print(f"    ({ph}, elapsed={el}, pending={req}) -> {out}")
    print("  plan arithmetic: corridor_phase(12345,1200,6000)={} offset_for_travel(1854.7,6000)={} slew_ppm(2.0)={}".format(*ex["plan"]))
    print("  frames (addr, type, len, payload, crc16):")
    for h, p in ex["frames"]:
        print(f"    {h} -> {p}")
    print("  crc16_ccitt_false: '123456789'=0x{:04x}, SYNC frame crc=0x{:04x}, empty=0x{:04x}".format(*ex["crc"]))

    # bases and margins
    any_void = False
    for base in bases:
        tb = time.time()
        mets = {lv: [] for lv in LEVELS}
        band_min = []
        band_ratio = []
        for lv in LEVELS:
            for s in range(base, base + n):
                p = Plant(s, level=lv).run()
                f, m = evaluate(p)
                if f:
                    print(f"  REFERENCE FAILED seed {s} level {lv}: {sorted(f)}")
                if m.get("_void"):
                    print(f"  REFERENCE VOID seed {s} level {lv}: {m['_void']}")
                    any_void = True
                mets[lv].append(m)
                if lv == 3:
                    if "wave_width_min_ms" in m:
                        band_min.append((m["wave_width_min_ms"], p.d["new"]["main"]))
                    if "wave_width_ratio" in m:
                        band_ratio.append(m["wave_width_ratio"])
        print(f"\n== reference margins, seed base first={base}, runs={n} (wall {time.time()-tb:.2f} s) ==")
        for lv in LEVELS:
            print(f"  level {lv}")
            print(f"    {'quantity':42s} {'worst':>10s} {'limit':>10s} {'margin':>8s}  {'class':9s} unit")
            for key, desc, worst, lim, margin, cls, unit in aggregate_margins(lv, mets[lv], n):
                flag = "" if margin >= 0.25 else "  BELOW 25%"
                print(f"    {desc:42s} {worst:10.3f} {lim:10.2f} {margin*100:7.2f}%  {cls:9s} {unit}{flag}")
        if band_min:
            widths = sorted(x[0] for x in band_min)
            worst = widths[0]
            med = widths[len(widths)//2]
            print(f"  green band width per seed: worst={worst:.2f} ms median={med:.2f} ms; "
                  f"worst ratio to plan main={min(band_ratio):.3f}")

    # mutants over 1000 seeds on level of mutant, base 1 (or first given)
    seed_base = args.first if args.first is not None else 1
    print(f"\n== mutants over {n} seeds (seed base first={seed_base}) ==")
    tasks = []
    for lv, rows in MUTANTS.items():
        for name, req, chk, desc in rows:
            tasks.append((lv, name, req, chk, desc))
    if args.jobs > 1 and n >= 100:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(_mut_worker, [(seed_base, n, t[0], t[1]) for t in tasks]))
    else:
        results = [_mut_worker((seed_base, n, t[0], t[1])) for t in tasks]
    for (lv, name, req, chk, desc), (caught, hard, checks) in zip(tasks, results):
        print(f"  L{lv} {name:28s} caught={caught/n:.3f} target={chk} ({hard/n:.3f}) "
              f"checks={checks}  [{desc}]")
        if caught < n:
            print(f"      not caught on {n-caught} seeds: fault-only or width-coincidence stimulus; see SPEC 6")

    print(f"\n== accepted alternatives over {n} seeds, every level ==")
    if args.jobs > 1 and n >= 100:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            alt_res = list(pool.map(_alt_worker, [(seed_base, n, a) for a in ALTS]))
    else:
        alt_res = [_alt_worker((seed_base, n, a)) for a in ALTS]
    for a, ok in zip(ALTS, alt_res):
        print(f"  {a:20s} share passing everything: "
              + " ".join(f"L{lv}={k/n:.3f}" for lv, k in zip(LEVELS, ok)))
    print(f"\ntotal wall seconds: {time.time()-t_all:.2f}")
    if any_void:
        print("evaluation void (reference seed had nothing to judge); exit 3")
        return 3
    return 0


def _mut_worker(args):
    seed_base, n, lv, name = args
    caught = 0
    hard = 0
    checks = {}
    target = None
    for lv_, rows in MUTANTS.items():
        for nm, req, chk, desc in rows:
            if lv_ == lv and nm == name:
                target = chk
    for s in range(seed_base, seed_base + n):
        p = Plant(s, level=lv, mut=name).run()
        f, m = evaluate(p)
        if f:
            caught += 1
            if target in f:
                hard += 1
            for x in f:
                checks[x] = checks.get(x, 0) + 1
    return caught, hard, checks


def _alt_worker(args):
    seed_base, n, alt = args
    ok = [0] * len(LEVELS)
    for li, lv in enumerate(LEVELS):
        for s in range(seed_base, seed_base + n):
            p = Plant(s, level=lv, alt=alt).run()
            f, m = evaluate(p)
            if not f and not m.get("_void"):
                ok[li] += 1
    return tuple(ok)


if __name__ == "__main__":
    sys.exit(main() or 0)
