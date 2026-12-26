import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plant_ref import PlantModel, hover_throttle  # noqa: E402

G = 9.81
DT = 0.001
DRAG_K = 0.25


def test_hover_throttle():
    with_buoy = hover_throttle(1.40)
    without_buoy = hover_throttle(1.15)
    assert abs(with_buoy - 0.60) < 0.02, with_buoy
    assert abs(without_buoy - 0.53) < 0.02, without_buoy


def test_free_fall_from_2m_lands_at_analytic_time():
    mass = 1.40
    height = 2.0
    model = PlantModel(script_enabled=False, armed=True, initial_z=height)
    steps = 0
    while model.z > 0.0 and steps < 5000:
        model.step((1000, 1000, 1000, 1000))
        steps += 1
    assert model.z == 0.0
    # Quadratic-drag analytic fall: s(t) = (m/k) ln(cosh(t sqrt(g k / m))).
    omega = math.sqrt(G * DRAG_K / mass)
    analytic = math.acosh(math.exp(height * DRAG_K / mass)) / omega
    measured = steps * DT
    assert abs(measured - analytic) < 0.002, (measured, analytic)


def test_battery_start_voltage_scales_hover_throttle():
    # The same throttle gives less thrust from a lower-charge pack.
    high = hover_throttle(1.40, voltage=16.8)
    low = hover_throttle(1.40, voltage=14.4)
    assert low > high + 0.1, (high, low)
    full = PlantModel(script_enabled=False, armed=True, initial_z=10.0,
                      battery_start_v=16.8)
    low_battery = PlantModel(script_enabled=False, armed=True, initial_z=10.0,
                             battery_start_v=14.4)
    for _ in range(100):
        full.step((1500, 1500, 1500, 1500))
        low_battery.step((1500, 1500, 1500, 1500))
    assert low_battery.vz < full.vz - 0.01, (low_battery.vz, full.vz)


def test_terminal_sink_speed_matches_drag_formula():
    mass = 1.40
    model = PlantModel(script_enabled=False, armed=True, initial_z=10000.0)
    for _ in range(15000):
        model.step((1000, 1000, 1000, 1000))
    expected = -math.sqrt(mass * G / DRAG_K)
    assert abs(model.vz - expected) <= 0.01 * abs(expected), (model.vz, expected)