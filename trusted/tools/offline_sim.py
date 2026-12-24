#!/usr/bin/env python3
"""Exact offline UnderDeck plant + firmware simulation (no Renode).

Port of trusted/renode/QuadPlant.cs, linked by ctypes to the pure-C firmware
modules (reference or a test fixture).  It draws the same per-seed parameters
and noise stream with seed_pair.DotNetRandom, runs the same 1 kHz physics and
500 Hz firmware call order, and returns plant rows/events in the same layout as
plant.csv/events.log (so validate.py / flight_metrics.py can grade them).

Used for the steady-window statistics and mutation/family pre-checks; the
cluster remains the graded evidence.  Usage:

    offline_sim.py run-lib LIB.so SEED [SECONDS] [--schedule qd08|qd09]
"""
from __future__ import annotations

import argparse
import ctypes
import math
import sys
from ctypes import POINTER, byref, c_double, c_float, c_int, c_uint
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import seed_pair  # noqa: E402

G = 9.81
MASS_WITH = 1.40
MASS_WITHOUT = 1.15
LAG = 0.040
TMAX = 8.0
MW = 4
DRAG = 0.25
VNOM = 16.8
DROP = 0.012
BROWNOUT = 0.30
GUST = -3.0
PHYS_HZ = 1000.0
ACC_NOISE = 0.15
BARO_NOISE = 4.0
RANGE_NOISE = 0.010
PA_PER_M = 11.9
DRIFT_START = 32.0
DRIFT_END = 50.0
RANGE_MIN = 0.050
RANGE_MAX = 4.0
BIAS_MIN = -0.30
BIAS_MAX = 0.30
P0_MIN = 99000.0
P0_MAX = 103000.0
GUST_MIN = 0.8
GUST_MAX = 1.2
MASS_SPREAD = 0.08
MASS_SPREAD_DROP = 0.03
BATT_MIN = 14.4
BATT_MAX = 14.8
STUCK_MIN = 1.5
STUCK_MAX = 3.0
DRIFT_MAX = 0.4

# qd09: the stuck flight fails at 30.5 s, after the brownout recovery climb has
# brought it above the 4 m rangefinder ceiling (5.38-5.96 m over seeds) before the
# 32 s setpoint change; the missing flight stays at 38 s.
QD09_STUCK_FAULT_TICK = 30500
QD08_FAULT_TICK = 38000


class Fusion(ctypes.Structure):
    _fields_ = [
        ("calibrated", c_int), ("acc_calib_n", c_uint), ("baro_calib_n", c_uint),
        ("acc_calib_sum", c_double), ("baro_calib_sum", c_double),
        ("bias_ms2", c_float), ("p0_pa", c_float), ("z", c_float), ("vz", c_float),
        ("baro_offset", c_float), ("p00", c_float), ("p01", c_float), ("p11", c_float),
        ("z_hist", c_float * 32), ("hist_idx", c_int), ("range_recent_s", c_float),
        ("baro_enabled", c_int), ("baro_updates", c_uint), ("range_updates", c_uint),
    ]


class Control(ctypes.Structure):
    _fields_ = [("initialized", c_int), ("mode", c_int), ("landed", c_int),
                ("integral", c_float), ("throttle", c_float), ("pulse_us", c_uint)]


class ControlOut(ctypes.Structure):
    _fields_ = [("mode", c_int), ("mode_changed", c_int), ("throttle", c_float),
                ("pulse_us", c_uint), ("vz_cmd", c_float)]


class Health(ctypes.Structure):
    _fields_ = [("have_baro", c_int), ("last_baro_seq", c_uint), ("last_baro_p", c_uint),
                ("same_count", c_int), ("since_baro_s", c_float),
                ("baro_fault", c_int), ("touchdown", c_int)]


class HealthOut(ctypes.Structure):
    _fields_ = [("new_baro_sample", c_int), ("new_fault", c_int),
                ("baro_fault", c_int), ("touchdown", c_int), ("disarm", c_int),
                ("descent_vz", c_float)]


class Lib:
    """ctypes binding of one firmware module library (fusion+control+health)."""

    _ARGS = {
        "fusion_init": [POINTER(Fusion)],
        "fusion_calibrate_acc": [POINTER(Fusion), ctypes.c_int32],
        "fusion_calibrate_baro": [POINTER(Fusion), c_uint],
        "fusion_finish_calibration": [POINTER(Fusion)],
        "fusion_predict": [POINTER(Fusion), ctypes.c_int32, c_float],
        "fusion_update_baro": [POINTER(Fusion), c_uint],
        "fusion_update_range": [POINTER(Fusion), c_uint],
        "fusion_set_baro_enabled": [POINTER(Fusion), c_int],
        "control_init": [POINTER(Control)],
        "control_begin_flight": [POINTER(Control)],
        "control_step": [POINTER(Control), c_int, c_float, c_float, c_float, c_int,
                         c_int, c_float, c_float, POINTER(ControlOut)],
        "health_init": [POINTER(Health)],
        "health_begin_flight": [POINTER(Health), c_uint],
        "health_step": [POINTER(Health), c_int, c_uint, c_uint, c_float, c_float, c_float,
                        POINTER(HealthOut)],
    }

    def __init__(self, path):
        self.cdll = ctypes.CDLL(str(path))
        for name, args in self._ARGS.items():
            fn = getattr(self.cdll, name)
            fn.argtypes = args
            fn.restype = None
            setattr(self, name, fn)


_DEFAULT_LIB = None


def default_lib_path():
    return HERE.parent.parent / "reference" / "firmware" / "libref_offline.so"


def get_default_lib():
    global _DEFAULT_LIB
    if _DEFAULT_LIB is None:
        _DEFAULT_LIB = Lib(default_lib_path())
    return _DEFAULT_LIB


def gaussian_gen(rng):
    spare = None
    while True:
        if spare is not None:
            v = spare
            spare = None
            yield v
        else:
            u1 = 1.0 - rng.next_double()
            u2 = rng.next_double()
            r = math.sqrt(-2.0 * math.log(u1))
            spare = r * math.sin(2.0 * math.pi * u2)
            yield r * math.cos(2.0 * math.pi * u2)


class PlantSim:
    def __init__(self, seed, lib=None, duration=50.0, overrides=None,
                 hub_mode="normal", baro_not_disabled=False, offset_inject=0.0,
                 schedule="qd09"):
        self.seed = int(seed)
        self.lib = lib or get_default_lib()
        self.rng = seed_pair.DotNetRandom(self.seed)
        self.bias = BIAS_MIN + (BIAS_MAX - BIAS_MIN) * self.rng.next_double()
        self.p0 = P0_MIN + (P0_MAX - P0_MIN) * self.rng.next_double()
        self.gust = GUST_MIN + (GUST_MAX - GUST_MIN) * self.rng.next_double()
        self.drop_mass = MASS_WITHOUT + MASS_SPREAD_DROP * (2 * self.rng.next_double() - 1)
        self.battery_start = BATT_MIN + (BATT_MAX - BATT_MIN) * self.rng.next_double()
        self.mass_scale = 1.0 + MASS_SPREAD * (2 * self.rng.next_double() - 1)
        self.drop_mass *= self.mass_scale
        self.fault_missing = self.rng.next_double() < 0.5
        self.stuck_sign = -1.0 if self.rng.next_double() < 0.5 else 1.0
        self.stuck_offset = self.stuck_sign * (
            STUCK_MIN + (STUCK_MAX - STUCK_MIN) * self.rng.next_double())
        self.drift = -DRIFT_MAX * self.rng.next_double()
        if overrides:
            for key, value in overrides.items():
                setattr(self, key, value)
        self.norm = gaussian_gen(self.rng)
        self.schedule = schedule
        self.duration = duration
        self.hub_mode = hub_mode
        self.baro_not_disabled = baro_not_disabled
        self.offset_inject = offset_inject
        self.offset_injected = False
        self.tick = 0
        self.z = 0.0
        self.vz = 0.0
        self.mass = MASS_WITH * self.mass_scale
        self.wind = 0.0
        self.armed = False
        self.armed_s = 0.0
        self.brownout = False
        self.baro_stuck = False
        self.baro_missing = False
        self.baro_stuck_val = 0
        self.baro_fault_tick = self._fault_tick()
        self.zh = [0.0]
        self.motor_thr = [0.0] * 4
        self.motor_reg = [1000] * 4
        self.setpoint = 0
        self.mode = 0
        self.time_us = 0
        self.acc_z = round((G + self.bias) * 1000)
        self.baro_p = self.encode_baro(self.p0)
        self.range_mm = 0xFFFFFFFF
        self.baro_seq = 0
        self.range_seq = 0
        self.imu_seq = 0
        self.motor_seq = 0
        self.last_pulse = 1000
        self.motor_wrote = False
        self.fus = Fusion()
        self.ctl = Control()
        self.hlt = Health()
        self.lib.fusion_init(byref(self.fus))
        self.lib.control_init(byref(self.ctl))
        self.lib.health_init(byref(self.hlt))
        self.last_imu = 0
        self.last_baro = 0
        self.last_range = 0
        self.flight = 0
        self.rows = []
        self.events = []

    def _fault_tick(self):
        if self.schedule == "qd08":
            return QD08_FAULT_TICK
        if self.schedule == "qd09":
            return QD08_FAULT_TICK if self.fault_missing else QD09_STUCK_FAULT_TICK
        if self.schedule == "qd09_late":
            return QD08_FAULT_TICK
        raise ValueError(self.schedule)

    def encode_baro(self, p):
        v = p * 16.0
        if v < 0:
            return 0
        if v > 0xFFFFFFFF:
            return 0xFFFFFFFF
        return int(math.floor(v + 0.5))

    def gauss(self):
        return next(self.norm)

    def drift_at(self, tick):
        t = tick / PHYS_HZ
        if t <= DRIFT_START:
            return 0.0
        frac = (t - DRIFT_START) / (DRIFT_END - DRIFT_START)
        if frac > 1.0:
            frac = 1.0
        return self.drift * frac

    def apply_script(self, tick):
        if tick == 1000:
            self.armed = True
            self.setpoint = 1500
            self.events.append((tick * 1000, "arm", "1500"))
        elif tick == 8000:
            self.setpoint = 6000
            self.events.append((tick * 1000, "setpoint", "6000"))
        elif tick == 14000:
            self.wind = GUST * self.gust
            self.events.append((tick * 1000, "gust_start", f"{self.wind:.3f}"))
        elif tick == 17000:
            self.wind = 0.0
            self.events.append((tick * 1000, "gust_end", "0.000"))
        elif tick == 20000:
            self.mass = self.drop_mass
            self.events.append((tick * 1000, "drop", f"{self.mass:.3f}"))
        elif tick == 26000:
            self.brownout = True
            self.events.append((tick * 1000, "brownout", "0"))
        elif tick == 27500:
            self.brownout = False
            self.events.append((tick * 1000, "brownout_end", "0"))
        elif tick == 32000:
            self.setpoint = 2000
            self.events.append((tick * 1000, "setpoint", "2000"))
        elif tick == self.baro_fault_tick:
            if self.fault_missing:
                self.baro_missing = True
                self.events.append((tick * 1000, "baro_missing", "0"))
            else:
                self.baro_stuck = True
                zstuck = max(0.0, self.z + self.stuck_offset)
                self.baro_stuck_val = self.encode_baro(
                    self.p0 - PA_PER_M * (zstuck + self.drift_at(tick)))
                self.events.append((tick * 1000, "baro_stuck", "0"))

    def step_physics(self):
        if not self.armed:
            return
        targets = []
        for i in range(4):
            u = (self.motor_reg[i] - 1000.0) / 1000.0
            u = max(0.0, min(1.0, u))
            targets.append(u)
        battery = self.battery_start - DROP * self.armed_s
        if battery < 0:
            battery = 0.0
        vr = battery / VNOM
        vol = vr * vr
        tsum = 0.0
        for i in range(4):
            self.motor_thr[i] += (targets[i] - self.motor_thr[i]) * (1.0 / PHYS_HZ) / LAG
            u = self.motor_thr[i]
            tsum += TMAX * (0.3 * u + 0.7 * u * u)
        thrust = tsum * vol
        if self.brownout:
            cap = BROWNOUT * TMAX * MW * vol
            if thrust > cap:
                thrust = cap
        rel = self.vz - self.wind
        drag = -DRAG * rel * abs(rel)
        accel = (thrust + drag) / self.mass - G
        old_vz = self.vz
        new_vz = self.vz + accel / PHYS_HZ
        new_z = self.z + new_vz / PHYS_HZ
        on_ground = False
        if new_z <= 0.0:
            if new_vz < 0:
                new_vz = 0.0
            new_z = 0.0
            on_ground = True
        ground_force = self.mass * (G - old_vz / (1.0 / PHYS_HZ)) - thrust - drag if on_ground else 0.0
        self.z = new_z
        self.vz = new_vz
        specific = thrust + drag + ground_force
        self.acc_z = round((specific / self.mass + self.bias + self.gauss() * ACC_NOISE) * 1000.0)
        self.armed_s += 1.0 / PHYS_HZ

    def update_sensors(self, tick):
        if tick % 2 == 0:
            self.imu_seq += 1
        if tick % 20 == 0:
            if not self.baro_missing:
                self.baro_seq += 1
                if self.baro_stuck:
                    self.baro_p = self.baro_stuck_val
                else:
                    delayed = self.zh[tick - 20] if tick >= 20 else 0.0
                    self.baro_p = self.encode_baro(
                        self.p0 - PA_PER_M * (delayed + self.drift_at(tick))
                        + self.gauss() * BARO_NOISE)
        if tick % 40 == 0:
            self.range_seq += 1
            metres = self.z + self.gauss() * RANGE_NOISE
            if RANGE_MIN <= metres <= RANGE_MAX:
                self.range_mm = int(math.floor(metres * 1000.0 + 0.5))
            else:
                self.range_mm = 0xFFFFFFFF

    def run_firmware(self):
        self.motor_wrote = False
        dt = 0.002
        acc = self.acc_z
        bseq = self.baro_seq
        braw = self.baro_p
        rseq = self.range_seq
        rraw = self.range_mm
        armed = self.armed
        sp = self.setpoint
        if not armed:
            self.lib.fusion_calibrate_acc(byref(self.fus), acc)
            if bseq != self.last_baro:
                self.last_baro = bseq
                self.lib.fusion_calibrate_baro(byref(self.fus), braw)
            self.last_range = rseq
            if self.flight:
                co = ControlOut()
                self.lib.control_step(byref(self.ctl), 0, 0.0, 0.0, 0.0, 0, 0, 0.0, dt, byref(co))
                self.mode = co.mode
                if co.mode_changed:
                    self.events.append((self.tick * 1000 + 2, "mode", str(co.mode)))
                self.flight = 0
            else:
                if self.ctl.mode != 0:
                    self.mode = 0
                    self.events.append((self.tick * 1000 + 2, "mode", "0"))
            self.motor_wrote = True
            self.motor_reg = [1000] * 4
            self.motor_seq = 0
            return
        if not self.flight:
            self.lib.fusion_finish_calibration(byref(self.fus))
            self.lib.health_begin_flight(byref(self.hlt), bseq)
            self.lib.control_begin_flight(byref(self.ctl))
            self.flight = 1
        self.lib.fusion_predict(byref(self.fus), acc, dt)
        if bseq != self.last_baro:
            self.last_baro = bseq
            self.lib.fusion_update_baro(byref(self.fus), braw)
            if (self.offset_inject and not self.offset_injected
                    and self.tick > 9000 and self.fus.range_recent_s > 0.06):
                self.fus.baro_offset += self.offset_inject
                self.offset_injected = True
        if rseq != self.last_range:
            self.last_range = rseq
            self.lib.fusion_update_range(byref(self.fus), rraw)
        ho = HealthOut()
        infs = 1 if self.ctl.mode == 3 else 0
        self.lib.health_step(byref(self.hlt), infs, bseq, braw, self.fus.z, self.fus.vz, dt, byref(ho))
        if ho.new_fault and not self.baro_not_disabled:
            self.lib.fusion_set_baro_enabled(byref(self.fus), 0)
        if self.hub_mode == "short_loop_no_control":
            self.mode = 0
            self.motor_wrote = True
            self.motor_reg = [1000] * 4
            return
        if self.hub_mode in ("step_every_second", "step_every_second_no_write") and (self.imu_seq & 1) == 1:
            if self.hub_mode == "step_every_second" and self.mode > 0:
                self.motor_reg = [self.last_pulse] * 4
                self.motor_wrote = True
                if self.last_pulse > 1000:
                    self.motor_seq += 1
            else:
                self.motor_wrote = False
            return
        co = ControlOut()
        self.lib.control_step(byref(self.ctl), 1, sp * 0.001, self.fus.z, self.fus.vz,
                              ho.baro_fault, ho.touchdown, ho.descent_vz, dt, byref(co))
        self.mode = co.mode
        if co.mode_changed:
            self.events.append((self.tick * 1000 + 2, "mode", str(co.mode)))
        pulse = co.pulse_us
        self.last_pulse = pulse
        self.motor_wrote = True
        self.motor_reg = [pulse] * 4
        if pulse > 1000:
            self.motor_seq += 1

    def run(self, keep_rows=False):
        n = int(self.duration * PHYS_HZ)
        for tick in range(1, n + 1):
            self.tick = tick
            self.time_us = tick * 1000
            self.apply_script(tick)
            self.step_physics()
            self.zh.append(self.z)
            self.update_sensors(tick)
            if tick % 2 == 0:
                self.run_firmware()
            if keep_rows:
                self.rows.append({
                    "t_us": tick * 1000, "z_mm": self.z * 1000.0, "v_mms": self.vz * 1000.0,
                    "wind_mms": self.wind * 1000.0, "mass_g": self.mass * 1000.0,
                    "thrust_mN": 0.0,
                    "m0": self.motor_reg[0], "m1": self.motor_reg[1],
                    "m2": self.motor_reg[2], "m3": self.motor_reg[3],
                    "mode": self.mode, "armed": 1 if self.armed else 0,
                    "acc_z": self.acc_z, "baro_p": self.baro_p,
                    "baro_seq": self.baro_seq, "range_mm": self.range_mm,
                    "imu_seq": self.imu_seq, "loop_seq": self.imu_seq if self.armed else 0,
                    "loop_lat_us": 2 if self.armed else -1,
                    "range_seq": self.range_seq, "motor_seq": self.motor_seq,
                })
        return self


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("lib", nargs="?")
    ap.add_argument("seed", type=int, nargs="?")
    ap.add_argument("seconds", type=float, nargs="?", default=50.0)
    ap.add_argument("--schedule", default="qd09")
    args = ap.parse_args(argv)
    if not args.seed:
        ap.print_help()
        return 2
    lib = Lib(args.lib) if args.lib else get_default_lib()
    sim = PlantSim(args.seed, lib=lib, duration=args.seconds, schedule=args.schedule).run()
    print(f"seed={sim.seed} z={sim.z:.4f} vz={sim.vz:.4f} mode={sim.mode} events={len(sim.events)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())