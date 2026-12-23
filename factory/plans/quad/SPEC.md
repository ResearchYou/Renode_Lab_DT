# UnderDeck: altitude hold for a bridge-inspection quadcopter (design spec)

Branch: `stm32f4/quad-altitude-hold`. Image tags: `stm32f4-quad-altitude-hold` (full) and
`...-core` (course lab). Status: build (plant, qd01). The plant spike (`qd-sp1`, `dev/spike-quad` 6bb3f5d) is done.

What is already known, and why the design looks like this:
- A polled I2C sensor is too slow for a flight loop in Renode. QuakeNet's LIS2DW12 at 100 Hz
  through `STM32F4_I2C` needs `CONFIG_I2C_STM32_INTERRUPT=n` and costs about 7.6 wall s per
  virtual s (renode-factory-w12 `factory/spikes/quakenet/FINDINGS.md`, qn-lis-probe1..11).
  A 500 Hz loop over I2C would run for hours. The sensors are therefore a **memory-mapped
  sensor hub** (a C# peripheral, like the YubiKey lab's `MockUSBHIDHost` at 0x50000000), read
  with plain loads. The spike measures the I2C cost at 500 Hz for the record.
- A C# model compiled from `include @file.cs` works in the lab images (`LabSTMCAN.cs`,
  `MockUSBHIDHost.cs`).
- Trusted and participant firmware use the fixed 2 kHz tick (contract, section 3).

## 1. Story

The Anghel Saligny bridge carries the railway over the Danube at Cernavodă. Its steel deck is
inspected from below by a small quadcopter that flies 2-6 m above the water, under the deck,
where there is no GPS. It holds its height from a barometer, an accelerometer and a downward
rangefinder. It drops a floating water-quality sensor into the river during the flight. Trains
passing overhead push gusts of air down from the deck.

The flight controller's altitude firmware was rewritten in a hurry and crashed the last
drone into the river. The participant writes it again: arming, sensor fusion, a cascaded
height controller that does not wind up, and a safe landing when the barometer fails. The
test is one scripted 50-second flight on a trusted physics model with a fresh random seed.

## 2. Topology

One Renode machine (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`.

| Part | What | Trusted |
|---|---|---|
| `fc` | participant `fc.elf` | no |
| `sysbus.hub` | `QuadPlant.cs` at 0x50000000: sensor hub registers, data-ready IRQ, the physics, the flight script, the evidence log | yes |
| `MOTOR0..3` | motor commands, hub registers 0x30..0x3C (section 3); TIM3 PWM is not used (spike Q2) | yes |
| USART2 | participant debug log (shown in the report, never graded) | |

## 3. The sensor hub (the participant's datasheet, `include/quad_hub.h`)

All registers are 32-bit, little-endian, at 0x50000000 + offset. Reads have no side effects
except `STATUS` (read clears the NEW bits). The data-ready IRQ (NVIC line chosen by the spike)
fires once per IMU sample, every 2 ms.

| Off | Name | R/W | Meaning |
|---|---|---|---|
| 0x00 | `ID` | R | 0x51484231 ("QHB1") |
| 0x04 | `STATUS` | R | bit0 IMU_NEW, bit1 BARO_NEW, bit2 RANGE_NEW, bit3 RC_NEW |
| 0x08 | `IMU_SEQ` | R | +1 per IMU sample (500 Hz) |
| 0x0C | `ACC_Z` | R | specific force along the body z axis, mm/s^2, int32 (about +9810 at rest) |
| 0x10 | `BARO_SEQ` | R | +1 per baro sample (50 Hz) |
| 0x14 | `BARO_P` | R | static pressure, 1/16 Pa, uint32 |
| 0x18 | `RANGE_SEQ` | R | +1 per rangefinder sample (25 Hz) |
| 0x1C | `RANGE_MM` | R | distance to the water, mm; 0xFFFFFFFF when out of range (> 4000 mm) |
| 0x20 | `RC_SEQ` | R | +1 per pilot command |
| 0x24 | `RC_ARM` | R | 1 armed, 0 disarmed |
| 0x28 | `RC_ALT_MM` | R | altitude set point above the take-off point, mm |
| 0x40 | `MODE` | W | 0 DISARMED, 1 TAKEOFF, 2 HOLD, 3 FAILSAFE_LAND, 4 LANDED (logged by the plant) |
| 0x44 | `LOOP` | W | written at the end of every control step with the `IMU_SEQ` it used; the plant samples the motor outputs at this moment |

Motor command (decided 2026-12-23 after spike Q2): four hub registers `MOTOR0..3` at 0x30..0x3C,
R/W, pulse width in us, 1000 (off) to 2000 (full); unwritten reads 1000. The TIM3 PWM read-back
of the first design is dropped: Renode's bus read of CCR1..4 goes stale in a closed loop. The
IRQ is NVIC line 62 (level, dropped by a `STATUS` read).

## 4. Physics and sensors (trusted, `QuadPlant.cs`, integrated at 1 kHz virtual)

Vertical axis only (the attitude loop is a black box that keeps the drone level).

- Mass 1.40 kg with the sensor buoy, 1.15 kg after the drop; g = 9.81 m/s^2.
- Motor i: throttle `u = (pulse - 1000) / 1000` clamped to [0, 1]; first-order lag, time
  constant 40 ms; static thrust `T = 8.0 N * (0.3 u + 0.7 u^2) * (V / 16.8)^2`.
- Battery `V = 16.8 V - 0.012 V/s * t_armed` (slow thrust loss: needs integral action).
- Air drag `-0.25 * v_rel * |v_rel|` N with `v_rel = v - w` (w: vertical wind).
- Ground (water platform) at z = 0: no penetration; touchdown speed recorded.
- Hover throttle: about 0.60 with the buoy, 0.53 without (arithmetic from the thrust curve).

Sensors, from a seeded PRNG (seed drawn after the build; section 9):
- `ACC_Z` = `(F_thrust + F_drag + F_ground) / m` + bias b + noise (sigma 0.15 m/s^2,
  vibration); b uniform in [-0.30, 0.30] m/s^2 per run.
- `BARO_P` = `p0 - 11.9 Pa/m * z(t - 20 ms)` + noise (sigma 4 Pa, about 0.34 m); p0 uniform in
  [99000, 103000] Pa per run (the weather); 50 Hz.
- `RANGE_MM` = z + noise (sigma 10 mm), 25 Hz, valid 50-4000 mm.

## 5. The flight (fixed; problem.md lists the phases, the report shows the times)

| t (s) | Event |
|---|---|
| 0.0-1.0 | on the platform, disarmed: calibrate (baro reference, accelerometer bias) |
| 1.0 | `RC_ARM` = 1, set point 1.5 m: take off |
| 8.0 | set point 6.0 m |
| 14.0-17.0 | train overhead: downdraft w = -3.0 m/s (+-20% per run) |
| 20.0 | buoy released: mass 1.40 -> 1.15 kg (+-0.03 kg per run) |
| 26.0-27.5 | ESC brownout: total thrust capped at 30% of maximum (below hover): the drone sinks and the controller saturates |
| 32.0 | set point 2.0 m |
| 38.0 | barometer stuck: `BARO_P` repeats its last value, `BARO_SEQ` keeps counting |
| 38.0-50.0 | the drone must detect it, land on accelerometer + rangefinder, and disarm |

## 6. What the participant builds

Core (course lab): `hub.c` (read the hub, IRQ handler that only wakes the control thread),
`control.c` (arming and mode logic, cascaded altitude -> vertical speed -> throttle PI(D)
controllers, output saturation, anti-windup, climb and sink limits), `motors.c` (PWM).
The complementary filter is given in core.

Full (hackathon): also `fusion.c` (complementary or 2-state Kalman filter: altitude and
vertical speed from accelerometer + baro, the rangefinder blended near the water, bias
estimate) and `health.c` (stuck or missing baro detection, failsafe descent on accelerometer
+ rangefinder, touchdown detection, disarm).

Host tests (`native-tests`): fusion on a recorded trace, PID step and saturation.

## 7. Checks (labkit ids, group, weight; evidence from the plant's log only)

| Id | Group | W | Pass condition |
|---|---|---|---|
| `build` | build | 1 | `fc.elf` builds |
| `native-tests` | build | 1 | host tests pass |
| `arm-discipline` | safety | 2 | every pulse = 1000 us before ARM and after disarm; after ARM no pulse rises faster than 100 us per 10 ms (spin-up ramp) |
| `takeoff` | control | 2 | 1.5 m +- 0.15 m within 3 s of ARM; overshoot < 0.30 m |
| `step-response` | control | 3 | 1.5 -> 6.0 m: 10-90% rise < 4 s, overshoot < 0.50 m, within +-0.15 m by 6 s |
| `hold-accuracy` | control | 3 | RMS error < 0.10 m in the quiet windows 5-8, 12-14, 22-26 s |
| `gust-rejection` | control | 2 | downdraft: deviation < 0.60 m; within +-0.15 m 2 s after it ends |
| `payload-drop` | control | 2 | deviation < 0.40 m; within +-0.15 m within 2 s |
| `anti-windup` | control | 3 | after the brownout: overshoot above 6.0 m < 0.40 m, within +-0.15 m by 31.0 s |
| `rate-limits` | safety | 1 | |vz| < 2.5 m/s up, < 1.2 m/s down, except during the brownout |
| `baro-fault` | robustness | 2 | full: `MODE` = FAILSAFE_LAND within 300 ms of 38.0 s; no FAILSAFE before |
| `failsafe-landing` | safety | 3 | full: descent 0.2-0.8 m/s, touchdown < 0.5 m/s, no bounce above 0.1 m, all pulses 1000 us within 1 s of touchdown |
| `loop-timing` | timing | 2 | from ARM to disarm, >= 99% of IMU samples get a `LOOP` write with their seq before the next sample; median sample-to-`LOOP` latency < 300 us |
| `actuator-smoothness` | efficiency | 1 | throttle total variation in the quiet windows below a bound set from the reference (x3) |

The report plots altitude (true, set point, the participant's estimate if printed), throttle,
mode changes, the wind and mass events, and the timing histogram.

## 8. Expected numbers (to be confirmed by qd-02)

A tuned reference should hold +-0.05 m RMS in quiet windows, lose about 0.3 m in the
downdraft and the drop, sink about 1.5 m in the brownout, and land at about 0.3 m/s.
A controller without anti-windup should overshoot well above 0.4 m after the brownout (qd-04
mutation). Cost target: one machine, 50 virtual s, a 500 Hz loop: under 3 minutes wall
(spike Q4).

## 9. Trust and anti-cheat

- The seed is drawn after the build, in `/tmp/run`; the report prints it so any run replays.
- The plant is the only evidence; the participant cannot reach it except through the hub
  registers. Truth (z, v, wind, mass) is never in a register.
- `MODE` and `LOOP` writes are claims; checks that use them also use the physics
  (`baro-fault` needs the landing to follow; `loop-timing` samples the motor registers at `LOOP`).

## 10. Implementation tasks (DeepSeek)

1. `qd-sp1` spike: the C# hub with an IRQ into the NVIC and Zephyr `IRQ_CONNECT`; Zephyr PWM
   on TIM3 read back by C#; a 1 kHz physics clock in C#; a closed-loop smoke (a crude P
   controller holds 1.5 m); cost and determinism for 50 virtual s; the I2C cost at 500 Hz for
   the record.
2. `qd-01` plant: `QuadPlant.cs` (physics, sensors, flight script, evidence log), `gen_resc.py`,
   seed handling, unit tests of the physics from a scripted firmware.
3. `qd-02` reference (core and full) passing everything; the starters.
4. `qd-03` validator (labkit), entrypoint, Dockerfile, problem.md, hints, instructor notes.
5. `qd-04` mutation matrix (>= 10: no anti-windup, D on measurement kick, wrong bias sign,
   baro delay ignored, stuck detection by `BARO_SEQ` only, no spin-up ramp, loop in the ISR,
   busy-wait loop, ...), determinism, cost; then persona sessions.
