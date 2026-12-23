#!/usr/bin/env python3
"""Pure-Python flight simulation using plant_ref.PlantModel (no Renode).

Runs the reference control law (or a P-only variant) on the pure-Python plant model
with perfect state feedback.  Used to choose the battery-voltage range and steady-state
limit for Part A before cluster runs.  Not part of the graded image.
"""
import argparse
import math
import sys

import plant_ref

MODE_DISARMED, MODE_TAKEOFF, MODE_HOLD, MODE_FAILSAFE, MODE_LANDED = 0, 1, 2, 3, 4
DT = 0.002
PHYSICS_DT = 0.001


class Ctrl:
    def __init__(self, ki_v=0.25, kp_v=0.35, u_ff=0.60, kp_z=2.0,
                 int_min=-0.20, int_max=0.20, ev_band=1.20,
                 climb=1.65, sink=0.95):
        self.ki_v = ki_v
        self.kp_v = kp_v
        self.u_ff = u_ff
        self.kp_z = kp_z
        self.int_min = int_min
        self.int_max = int_max
        self.ev_band = ev_band
        self.climb = climb
        self.sink = sink
        self.mode = MODE_DISARMED
        self.landed = False
        self.integral = 0.0
        self.throttle = 0.0
        self.pulse_us = 1000

    def step(self, armed, sp, z, vz, baro_fault, touchdown, failsafe_vz):
        prev = self.mode
        if not armed:
            self.mode = MODE_DISARMED
            self.landed = False
            self.integral = 0.0
            self.throttle = 0.0
            self.pulse_us = 1000
            return self.mode, prev != self.mode, 0.0, self.pulse_us, 0.0
        if self.landed:
            self.mode = MODE_LANDED
            self.throttle = 0.0
            self.pulse_us = 1000
            return self.mode, prev != self.mode, 0.0, self.pulse_us, 0.0
        if touchdown:
            self.landed = True
            self.mode = MODE_LANDED
            self.throttle = 0.0
            self.pulse_us = 1000
            return self.mode, prev != self.mode, 0.0, self.pulse_us, 0.0
        if self.mode == MODE_DISARMED:
            self.mode = MODE_TAKEOFF
            self.integral = 0.0
            self.throttle = 0.0
            self.pulse_us = 1000
        if baro_fault:
            self.mode = MODE_FAILSAFE
        elif self.mode == MODE_FAILSAFE:
            pass
        elif self.mode == MODE_TAKEOFF and z >= sp - 0.05:
            self.mode = MODE_HOLD
        if self.mode == MODE_FAILSAFE:
            vz_cmd = max(-0.80, min(-0.20, failsafe_vz))
        else:
            ez = sp - z
            vz_cmd = max(-self.sink, min(self.climb, self.kp_z * ez))
        ev = vz_cmd - vz
        u_raw = self.u_ff + self.kp_v * ev + self.integral
        sat_high = u_raw >= 1.0 and ev > 0.0
        sat_low = u_raw <= 0.0 and ev < 0.0
        if not sat_high and not sat_low and -self.ev_band < ev < self.ev_band:
            self.integral = max(self.int_min, min(self.int_max,
                                self.integral + self.ki_v * ev * DT))
            u_raw = self.u_ff + self.kp_v * ev + self.integral
        u_cmd = max(0.0, min(1.0, u_raw))
        self.throttle = u_cmd
        pulse = int(1000.0 + 1000.0 * u_cmd + 0.5)
        pulse = max(1000, min(2000, pulse))
        max_step = 3000.0 * DT
        step = pulse - self.pulse_us
        if step > max_step:
            pulse = min(2000, self.pulse_us + int(max_step + 0.5))
        elif step < -1000.0:
            pulse = 1000
        self.pulse_us = pulse
        return self.mode, prev != self.mode, self.throttle, pulse, vz_cmd


def simulate(voltage, ctrl, seed=0, noise=False, duration=50.0, touchdown_est=None):
    model = plant_ref.PlantModel(gust_factor=1.0, drop_mass_kg=1.15,
                                 script_enabled=True, battery_start_v=voltage)
    rows = []
    armed = False
    setpoint = 0.0
    baro_fault = False
    touchdown = False
    failsafe = False
    pul = 1000
    nsteps = int(duration / DT)
    for i in range(nsteps):
        t = i * DT
        tick = i * 500  # physics ticks elapsed at 500 Hz
        # script events on this controller step (at 1 kHz ticks 1000, 8000, ...)
        if i == 500:
            armed = True
            setpoint = 1.5
        elif i == 4000:
            setpoint = 6.0
        elif i == 16000:
            setpoint = 2.0
        elif i == 19000:  # 38 s
            baro_fault = True
        # apply plant script ticks for the two 1 ms steps
        for k in range(2):
            tk = i * 2 + k
            model.apply_script_tick(tk)
            if tk == 1000:
                pass
        # true-state feedback (optionally with a simple height error offset)
        z = model.z if touchdown_est is None else model.z + touchdown_est
        vz = model.vz
        if baro_fault:
            failsafe = True
        if failsafe and z <= -0.015:
            touchdown = True
        mode, changed, u, pulse, vzc = ctrl.step(armed, setpoint, z, vz,
                                                 baro_fault, touchdown, -0.40)
        for k in range(2):
            tk = i * 2 + k
            model.apply_script_tick(tk)
            model.step((pulse, pulse, pulse, pulse))
        rows.append((t, model.z, model.vz, pulse, mode))
    return rows


def window_mean(rows, t0, t1, sp):
    vals = [r[1] - sp for r in rows if t0 <= r[0] < t1]
    return sum(vals) / len(vals) if vals else None


def window_rms(rows, t0, t1, sp):
    vals = [r[1] - sp for r in rows if t0 <= r[0] < t1]
    return math.sqrt(sum(v * v for v in vals) / len(vals)) if vals else None


def report(voltage, ctrl):
    rows = simulate(voltage, ctrl)
    w1 = window_rms(rows, 5.0, 8.0, 1.5)
    w2 = window_rms(rows, 12.0, 14.0, 6.0)
    w3 = window_rms(rows, 22.0, 26.0, 6.0)
    m1 = window_mean(rows, 7.0, 8.0, 1.5)
    m2 = window_mean(rows, 13.0, 14.0, 6.0)
    m3 = window_mean(rows, 25.0, 26.0, 6.0)
    at19 = min(rows, key=lambda r: abs(r[0] - 19.0))[1] - 6.0
    at22 = min(rows, key=lambda r: abs(r[0] - 22.0))[1] - 6.0
    maxz_takeoff = max(r[1] for r in rows if 1.0 <= r[0] < 8.0)
    t_reach = None
    for r in rows:
        if 1.0 <= r[0] < 8.0 and abs(r[1] - 1.5) <= 0.15:
            t_reach = r[0] - 1.0
            break
    max13 = max(r[1] for r in rows if 14.0 <= r[0] < 17.0)
    min13 = min(r[1] for r in rows if 14.0 <= r[0] < 17.0)
    max27 = max(r[1] for r in rows if 27.5 <= r[0] < 32.0)
    min27 = min(r[1] for r in rows if 27.5 <= r[0] < 32.0)
    return dict(voltage=voltage, rms=(w1, w2, w3), mean=(m1, m2, m3),
                err19=at19, err22=at22, t_reach=t_reach,
                takeoff_over=maxz_takeoff - 1.5, gust_max=max13 - 6.0,
                gust_min=min13 - 6.0, windup_over=max27 - 6.0,
                z32=min(rows, key=lambda r: abs(r[0] - 32.0))[1])


def fmt(name, d):
    print(f"{name} V={d['voltage']:.2f} rms=" +
          "/".join(f"{v:.3f}" for v in d["rms"]) + " mean=" +
          "/".join(f"{v:+.3f}" for v in d["mean"]) +
          f" err19={d['err19']:+.3f} err22={d['err22']:+.3f} "
          f"t_reach={d['t_reach']} to={d['takeoff_over']:+.3f} "
          f"gustmax={d['gust_max']:+.3f} windup={d['windup_over']:+.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voltages", default="12,12.5,13,13.5,14,15,16.8")
    ap.add_argument("--ki", type=float, default=0.25)
    ap.add_argument("--kp", type=float, default=0.35)
    ap.add_argument("--ff", type=float, default=0.60)
    ap.add_argument("--intmax", type=float, default=0.20)
    args = ap.parse_args()
    for vs in args.voltages.split(","):
        v = float(vs)
        c = Ctrl(ki_v=args.ki, kp_v=args.kp, u_ff=args.ff,
                 int_min=-args.intmax, int_max=args.intmax)
        fmt("ref" if args.ki > 0 else "p", report(v, c))


if __name__ == "__main__":
    main()
