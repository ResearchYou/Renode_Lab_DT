#!/usr/bin/env python3
"""Python reference model of the UnderDeck plant (SPEC.md section 4, no noise).

It replays the motor columns and the `#` parameters of a plant.csv through the same
equations as trusted/renode/QuadPlant.cs: motor lag, thrust curve, battery, drag, ground and
the fixed flight script of section 5.  It is used by check_plant.py to prove the C# physics
tick by tick and by the unit tests in tools/tests.
"""

import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "trusted" / "tools"))
from seed_pair import DotNetRandom  # noqa: E402

GRAVITY_MS2 = 9.81
MASS_WITH_BUOY_KG = 1.40
MASS_WITHOUT_BUOY_KG = 1.15
MOTOR_LAG_S = 0.040
MAX_THRUST_PER_MOTOR_N = 8.0
MOTOR_COUNT = 4
DRAG_N_PER_S2 = 0.25
BATTERY_NOMINAL_V = 16.8
BATTERY_START_V = BATTERY_NOMINAL_V  # default full 4S pack; drawn per run in the plant
BATTERY_DROP_V_PER_S = 0.012
BROWNOUT_FRACTION = 0.30
GUST_WIND_MS = -3.0
OFF_PULSE_US = 1000.0
PHYSICS_HZ = 1000.0
DT = 1.0 / PHYSICS_HZ

INT_COLUMNS = {
    "t_us", "m0", "m1", "m2", "m3", "mode", "armed", "acc_z", "baro_p",
    "baro_seq", "range_mm", "imu_seq", "loop_seq", "loop_lat_us", "range_seq",
}


def read_plant_csv(path):
    """Return (params, header, rows).  params holds the `#` key=value lines."""
    params = {}
    data = []
    with open(path, newline="") as handle:
        for line in handle:
            if line.startswith("#"):
                body = line[1:].strip()
                if "=" in body:
                    key, value = body.split("=", 1)
                else:
                    parts = body.split(None, 1)
                    if len(parts) != 2:
                        continue
                    key, value = parts
                key = key.strip()
                value = value.strip()
                if key == "seed":
                    params[key] = int(value)
                else:
                    params[key] = float(value)
            elif line.strip():
                data.append(line)
    reader = csv.reader(data)
    header = next(reader)
    rows = []
    for parts in reader:
        row = {}
        for name, part in zip(header, parts):
            row[name] = int(part) if name in INT_COLUMNS else float(part)
        rows.append(row)
    return params, header, rows


class PlantModel:
    """Vertical dynamics of SPEC.md section 4, explicit Euler at 1 kHz, without noise."""

    def __init__(self, gust_factor=1.0, drop_mass_kg=MASS_WITHOUT_BUOY_KG,
                 script_enabled=True, armed=False, initial_z=0.0, initial_v=0.0,
                 initial_mass_kg=MASS_WITH_BUOY_KG, battery_start_v=BATTERY_START_V):
        self.gust_factor = gust_factor
        self.battery_start_v = battery_start_v
        self.drop_mass_kg = drop_mass_kg
        self.script_enabled = script_enabled
        self.armed = armed
        self.z = initial_z
        self.vz = initial_v
        self.mass_kg = initial_mass_kg
        self.wind_ms = 0.0
        self.brownout = False
        self.armed_seconds = 0.0
        self.motor_throttle = [0.0] * MOTOR_COUNT
        self.thrust_n = 0.0
        self.accel_ms2 = 0.0

    def apply_script_tick(self, tick):
        if not self.script_enabled:
            return
        if tick == 1000:
            self.armed = True
        elif tick == 14000:
            self.wind_ms = GUST_WIND_MS * self.gust_factor
        elif tick == 17000:
            self.wind_ms = 0.0
        elif tick == 20000:
            self.mass_kg = self.drop_mass_kg
        elif tick == 26000:
            self.brownout = True
        elif tick == 27500:
            self.brownout = False

    def step(self, motor_pulses):
        if not self.armed:
            return self.z, self.vz

        targets = []
        for pulse in motor_pulses:
            u = (float(pulse) - OFF_PULSE_US) / 1000.0
            if u < 0.0:
                u = 0.0
            if u > 1.0:
                u = 1.0
            targets.append(u)

        battery = self.battery_start_v - BATTERY_DROP_V_PER_S * self.armed_seconds
        if battery < 0.0:
            battery = 0.0
        voltage_ratio = battery / BATTERY_NOMINAL_V
        volume = voltage_ratio * voltage_ratio

        thrust_sum = 0.0
        for i in range(MOTOR_COUNT):
            self.motor_throttle[i] += (
                (targets[i] - self.motor_throttle[i]) * (1.0 / PHYSICS_HZ) / MOTOR_LAG_S
            )
            u = self.motor_throttle[i]
            thrust_sum += MAX_THRUST_PER_MOTOR_N * (0.3 * u + 0.7 * u * u)
        thrust_n = thrust_sum * volume
        if self.brownout:
            cap = BROWNOUT_FRACTION * MAX_THRUST_PER_MOTOR_N * MOTOR_COUNT * volume
            if thrust_n > cap:
                thrust_n = cap
        self.thrust_n = thrust_n

        rel = self.vz - self.wind_ms
        drag_n = -DRAG_N_PER_S2 * rel * abs(rel)
        accel = (thrust_n + drag_n) / self.mass_kg - GRAVITY_MS2
        self.accel_ms2 = accel

        new_vz = self.vz + accel / PHYSICS_HZ
        new_z = self.z + new_vz / PHYSICS_HZ
        if new_z <= 0.0:
            if new_vz < 0.0:
                new_vz = 0.0
            new_z = 0.0
        self.z = new_z
        self.vz = new_vz
        self.armed_seconds += 1.0 / PHYSICS_HZ
        return self.z, self.vz


def baro_jump_draw(seed):
    """(tick, signed metres) of the jump at SEED, drawn as the plant draws it: time, sign, size."""
    rng = DotNetRandom(int(seed) ^ 0x4A554D50)
    tick = 30500 + 20 * int((52000 - 30500) / 20.0 * rng.next_double())
    sign = -1.0 if rng.next_double() < 0.5 else 1.0
    return tick, sign * (1.25 + (1.75 - 1.25) * rng.next_double())


def hover_throttle(mass_kg, voltage=BATTERY_START_V):
    """Throttle u at which the static thrust curve balances mass_kg at the given voltage."""
    ratio = (mass_kg * GRAVITY_MS2) / (
        MAX_THRUST_PER_MOTOR_N * MOTOR_COUNT * (voltage / BATTERY_NOMINAL_V) ** 2
    )
    disc = 0.3 * 0.3 + 4.0 * 0.7 * ratio
    return (-0.3 + math.sqrt(disc)) / (2.0 * 0.7)


def run_reference(params, rows):
    """Replay the plant rows through the reference model; return [(z_m, v_ms), ...]."""
    model = PlantModel(
        gust_factor=params.get("gust_factor", 1.0),
        drop_mass_kg=params.get("drop_mass_kg", MASS_WITHOUT_BUOY_KG),
        script_enabled=True,
        initial_mass_kg=params.get("mass_kg", MASS_WITH_BUOY_KG),
        battery_start_v=params.get("battery_start_v", BATTERY_START_V),
    )
    result = []
    for row in rows:
        tick = int(round(row["t_us"] / 1000.0))
        model.apply_script_tick(tick)
        model.step((row["m0"], row["m1"], row["m2"], row["m3"]))
        result.append((model.z, model.vz))
    return result


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        raise SystemExit("usage: plant_ref.py PLANT_CSV")
    params, _header, rows = read_plant_csv(sys.argv[1])
    reference = run_reference(params, rows)
    for row, (z_m, v_ms) in zip(rows, reference):
        print(f"{row['t_us']},{z_m * 1000.0:.3f},{v_ms * 1000.0:.3f}")
