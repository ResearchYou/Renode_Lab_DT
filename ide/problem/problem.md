# UnderDeck: altitude hold for a bridge-inspection quadcopter

> **This image's level is written in `LEVEL.md`, the file next to this one.** In level 2 you write all three modules (`fusion.c`, `control.c`, `health.c`). In level 1 `fusion.c` and `health.c` are given complete and only `control.c` is your work; read the given files.

The Anghel Saligny bridge carries the railway over the Danube at Cernavodă. Its steel deck is inspected from below by a small quadcopter that flies 2 to 6 m above the water, under the deck, where there is no GPS. It holds its height from a barometer, an accelerometer and a downward rangefinder, and it drops a floating water-quality sensor into the river during the flight. Trains passing overhead push gusts of air down from the deck. The altitude firmware was rewritten in a hurry and crashed the last drone into the river; you write it again, with arming, sensor fusion, a cascaded height controller that does not wind up, and a safe landing when the barometer fails. The acceptance test is two scripted 50-second flights on a trusted physics model with fresh random seeds: one with a stuck barometer that fails at 30.5 s while the vehicle holds 6 m above the rangefinder ceiling, and one with a missing barometer that fails at 38.0 s while it holds 2 m.

## The hardware and the sensor hub

The flight controller is an STM32F4 (Cortex-M4F) on `stm32f4_disco`, built with Zephyr 4.4.1. The plant, the sensors and the motor model live in a trusted Renode peripheral called the sensor hub at `0x50000000`. All hub registers are 32-bit, little-endian, at `0x50000000 + offset`. Note that `ACC_Z` is a signed 32-bit value even though the register interface is 32-bit.

| Offset | Name | R/W | Meaning |
|---|---|---|---|
| `0x00` | `ID` | R | `0x51484231` ("QHB1") |
| `0x04` | `STATUS` | R | bit 0 `IMU_NEW`, bit 1 `BARO_NEW`, bit 2 `RANGE_NEW`, bit 3 `RC_NEW` |
| `0x08` | `IMU_SEQ` | R | increments by 1 per IMU sample (500 Hz) |
| `0x0C` | `ACC_Z` | R | specific force along the body z axis, mm/s^2, int32 (about +9810 at rest) |
| `0x10` | `BARO_SEQ` | R | increments by 1 per barometer sample (50 Hz) |
| `0x14` | `BARO_P` | R | static pressure, 1/16 Pa, uint32 |
| `0x18` | `RANGE_SEQ` | R | increments by 1 per rangefinder sample (25 Hz) |
| `0x1C` | `RANGE_MM` | R | distance to the water, mm; `0xFFFFFFFF` when out of range |
| `0x20` | `RC_SEQ` | R | increments by 1 per pilot command |
| `0x24` | `RC_ARM` | R | 1 armed, 0 disarmed |
| `0x28` | `RC_ALT_MM` | R | altitude set point above the take-off point, mm |
| `0x30`..`0x3C` | `MOTOR0`..`MOTOR3` | R/W | motor pulse width in us, 1000 (off) to 2000 (full); unwritten reads 1000 |
| `0x40` | `MODE` | W | 0 DISARMED, 1 TAKEOFF, 2 HOLD, 3 FAILSAFE_LAND, 4 LANDED (logged by the plant) |
| `0x44` | `LOOP` | W | written at the end of every control step with the `IMU_SEQ` it used; the plant samples the motor outputs at this moment and records whether a new motor command arrived before the next sample |

Reads have no side effect except `STATUS`: reading `STATUS` clears the pending NEW bits and drops the data-ready interrupt. The interrupt is NVIC line 62, level triggered, and fires once per IMU sample every 2 ms (500 Hz). The barometer samples at 50 Hz (every 20 ms) and the rangefinder at 25 Hz (every 40 ms).

Scales and limits from the fixed header `firmware/include/quad_hub.h`:

| Constant | Value | Meaning |
|---|---|---|
| `QUAD_ACC_SCALE_MS2_PER_LSB` | 0.001 m/s^2 per LSB | accelerometer scale |
| `QUAD_BARO_PA_PER_LSB` | 0.0625 Pa per LSB | barometer scale |
| `QUAD_PA_PER_M` | 11.9 Pa/m | pressure change per metre of altitude |
| `QUAD_GRAVITY_MS2` | 9.81 m/s^2 | gravity |
| `QUAD_IMU_DT_S` | 1/500 s | control step |
| `QUAD_RANGE_INVALID` | `0xFFFFFFFF` | rangefinder out of range |
| `QUAD_RANGE_VALID_MIN_MM` / `MAX` | 50 mm / 4000 mm | valid rangefinder window |
| `QUAD_MOTOR_MIN_US` / `MAX_US` | 1000 us / 2000 us | motor command range |
| `QUAD_HUB_IRQ_LINE` | 62 | hub interrupt line |

The fixed fusion header `firmware/include/fusion.h` records that the barometer reading is delayed by `FUSION_BARO_DELAY_STEPS = 10` steps, which is 20 ms at 500 Hz. The fixed health header `firmware/include/health.h` gives `HEALTH_STUCK_SAMPLES = 4`, `HEALTH_MISSING_TIMEOUT_S = 0.50f`, `HEALTH_FAILSAFE_DESCENT_VZ = -0.40f` m/s (a nominal value inside the 0.2 to 0.8 m/s descent band) and `HEALTH_TOUCHDOWN_Z_M = -0.015f` m.

## The flight

Each of the two flights runs one fixed 50-second script. The set point and the aircraft state change at these times:

| Time (s) | Event |
|---|---|
| 0.0 to 1.0 | on the platform, disarmed: calibrate the barometer reference and the accelerometer bias |
| 1.0 | `RC_ARM = 1`, set point 1.5 m: take off |
| 8.0 | set point 6.0 m |
| 14.0 to 17.0 | train overhead: downdraft `w = -3.0 m/s` (±20% per run) |
| 20.0 | buoy released: mass goes from 1.40 kg to 1.15 kg (±0.03 kg per run) |
| 26.0 to 27.5 | ESC brownout: total thrust capped at 30% of maximum, below hover: the drone sinks and the controller saturates |
| 30.5 | stuck barometer fault (stuck flight): `BARO_P` repeats its last value while `BARO_SEQ` keeps counting; the stuck value differs from the true altitude by a drawn 1.5 to 3 m. The fault starts during the 6 m hold, above the 4 m rangefinder ceiling and before the 32 s descent |
| 32.0 | set point 2.0 m (missing-fault flight; the stuck-fault flight is already descending in failsafe) |
| 38.0 | missing barometer fault (missing flight): `BARO_SEQ` freezes and no new barometer samples arrive |
| fault (30.5 or 38.0) to 50.0 | detect the failure, descend on the accelerometer and the rangefinder once below 4 m, land, and disarm |

After the build the grader draws a first seed (or uses `QUAD_SEED=n` when set) and a second seed: the next seed after the first whose barometer fault kind is the other kind (normally `n + 1`; consecutive seeds draw the same kind for about 10 % of seeds, so the next seed with the other kind is used then). The evaluation flies both seeds, so every evaluation exercises the stuck barometer AND the missing barometer: the stuck flight faults at 30.5 s above the rangefinder ceiling, the missing flight at 38.0 s near the water. A check passes only when it passes in both flights where its window is flown (the anti-windup recovery window 31-32 s belongs to the 38 s-fault flight, because the stuck-fault flight is already in failsafe descent before 31 s), and the report shows both flights with their seeds and fault kinds. The first line of the run log and the report header show the seeds and `replay this evaluation with QUAD_SEED=<first seed>`; `QUAD_SEED=n` replays the same pair of flights.
Each flight draws its own noise, accelerometer bias (uniform in [-0.30, 0.30] m/s^2), mounting pressure `p0` (99000 to 103000 Pa), gust strength (-3.0 m/s ±20 %), dropped payload (1.15 kg ±0.03 kg before the vehicle mass scale), vehicle mass (±8 % of nominal, with the buoy and after the drop, 1.40/1.15 kg), 4S battery starting voltage (14.4 to 14.8 V, sagging 0.012 V/s while armed), barometer fault kind, stuck-value offset (1.5 to 3 m) and slow barometer drift (0 to 0.4 m low equivalent altitude from 32 s to 50 s). The vehicle mass is drawn within ±8 % of nominal (with the buoy and after the drop); the 4S battery starts between 14.4 V and 14.8 V (drawn per flight) and sags slowly while armed, so the throttle that hovers is not the same on every flight. The rangefinder and the learned ground-reference offset are what correct the drift near the water.

`MODE` and `LOOP` writes are claims logged by the plant. The checks that use them also read the physics: the barometer-fault check needs the descent to follow the mode change, and the loop-timing check uses the motor commands the plant sees (a new command written before the next IMU sample), not only the `LOOP` line.

## What you get and what you write

The starter under `/workspace/firmware` builds and boots. It fails the checks with readable reasons.

| Path | State |
|---|---|
| `firmware/CMakeLists.txt`, `firmware/prj.conf` | Given complete. Zephyr application for `stm32f4_disco` with the fixed 2 kHz tick. |
| `firmware/include/quad_hub.h` | Fixed datasheet: registers, status bits, mode values, scales, limits and inline register accessors. |
| `firmware/include/fusion.h` | Fixed interface and state for TODO 1. |
| `firmware/include/control.h` | Fixed interface and state for TODO 2. |
| `firmware/include/health.h` | Fixed interface and state for TODO 3. |
| `firmware/include/motors.h` | Fixed motor interface. |
| `firmware/src/hub.c` | Given complete. Connects the hub interrupt (the handler only reads `STATUS` and wakes the control thread), reads the registers, runs the calibration loop while disarmed, calls the three modules at 500 Hz while armed, writes `MODE` when it changes, sets the motors, writes `LOOP` with `IMU_SEQ`, and prints a UART line once per second. It sleeps on a semaphore; keep it that way and do not busy-wait or poll the clock. |
| `firmware/src/motors.c` | Given complete. Writes one clamped 1000 to 2000 us pulse to all four motor registers. |
| `firmware/src/fusion.c` | TODO 1, stub. |
| `firmware/src/control.c` | TODO 2, stub. |
| `firmware/src/health.c` | TODO 3, stub. |
| `firmware/tests/` | Sample host suite: `Makefile`, `test_common.h`, `test_main.c`, `test_sample.c`. It has 13 checks and prints one `PASS name` or `FAIL name` line per check and a last line `SUMMARY pass=N fail=M`. |

Three rules about what is graded:

- The headers in `firmware/include/` are fixed. The grader overwrites them with its own copies for the firmware build and for the hosted suite. Put your code in the three `.c` files and keep your state in the structs the headers define.
- `firmware/tests/` is yours to change. It is your fast feedback loop. The graded host suite is a separate, larger hidden suite compiled against your three modules; on failure the report gives the failed check names with their measured value and limit (the first three lines), without source lines or the test's inputs.
- The flight checks read only the plant's log (`plant.csv` and `events.log`). Nothing your firmware prints on UART is graded.

### TODO 1: `firmware/src/fusion.c`

Implement every function declared in `firmware/include/fusion.h` so that the module estimates altitude `z` (m, up positive) and vertical speed `vz` (m/s, up positive) and estimates the accelerometer bias and barometer reference:

- `void fusion_init(fusion_state_t *s)`: clear the filter state and enable the barometer path.
- `void fusion_calibrate_acc(fusion_state_t *s, int32_t acc_mms2)`: accumulate the accelerometer sample `acc_mms2` (mm/s^2) while disarmed.
- `void fusion_calibrate_baro(fusion_state_t *s, uint32_t baro_raw)`: accumulate the raw barometer sample `baro_raw` (1/16 Pa) while disarmed.
- `void fusion_finish_calibration(fusion_state_t *s)`: produce `bias_ms2` (m/s^2) and `p0_pa` (Pa), set `z` and `vz` to zero, set `calibrated`, and reset covariance, history and update counters.
- `void fusion_predict(fusion_state_t *s, int32_t acc_mms2, float dt)`: propagate the state `z`, `vz` and its uncertainty with the accelerometer specific force minus gravity and bias, and record history. Ignore impossible specific-force samples.
- `void fusion_update_baro(fusion_state_t *s, uint32_t baro_raw)`: convert pressure to altitude with `p0_pa` and `QUAD_PA_PER_M` and blend it into the state when `baro_enabled` is set. Compensating the 20 ms measurement delay is a hint, not a requirement: no check requires it (it improves the estimate by about 2 cm at full climb rate; comparing against the current `z` is acceptable). While the rangefinder has been valid recently, learn the ground-reference error in `baro_offset`; freeze the offset when the rangefinder leaves range. The rangefinder and this offset are what keep the estimate true when the barometer drifts near the ground.
- `void fusion_update_range(fusion_state_t *s, uint32_t range_mm)`: reject invalid and out-of-range values, otherwise blend the distance into the state as a position measurement and mark the rangefinder as recently valid.
- `void fusion_set_baro_enabled(fusion_state_t *s, int enabled)`: turn the barometer path off after a fault and back on if requested. The host suite checks this directly. On a stuck-barometer flight the early fault at 30.5 s is above the rangefinder ceiling, so leaving the barometer enabled drags the estimate toward the stuck value while the vehicle descends on accelerometer alone; the flight checks require the barometer to be off after the fault.

The state struct fields `bias_ms2`, `p0_pa`, `z`, `vz`, `baro_offset`, `baro_updates`, `range_updates` and `calibrated` are read by the tests and by `hub.c`.

### TODO 2: `firmware/src/control.c`

Implement every function declared in `firmware/include/control.h`: arming, the mode state machine and a cascaded altitude to vertical-speed to throttle controller.

- `void control_init(control_state_t *s)`: clear the state and start in DISARMED with a 1000 us pulse.
- `void control_begin_flight(control_state_t *s)`: reset the flight state to DISARMED, with zero integral and throttle and a 1000 us pulse.
- `void control_step(control_state_t *s, int armed, float setpoint_m, float z, float vz, int baro_fault, int touchdown, float failsafe_vz, float dt, control_out_t *out)`: one step at an IMU sample. Inputs are `armed` (`RC_ARM != 0`), `setpoint_m` (`RC_ALT_MM / 1000`), fused altitude `z` (m) and vertical speed `vz` (m/s, up positive), `baro_fault` and `touchdown` from `health`, `failsafe_vz` (the failsafe descent command from `health`) and the step `dt` (s). Fill `out`: `mode`, `mode_changed`, `throttle`, `pulse_us` and `vz_cmd`.

Required behaviour of `control_step`:

- Before arm: mode DISARMED, throttle 0, pulse 1000 us. Every pulse is 1000 us before ARM and after disarm.
- After ARM: enter TAKEOFF. The mode HOLD is optional: the controller output is the same in TAKEOFF and HOLD, and the flight checks do not require the mode change (the host suite checks it).
- A `baro_fault` enters FAILSAFE_LAND and stays latched there until touchdown. In FAILSAFE_LAND use `failsafe_vz` for the descent command, limited to the 0.2 to 0.8 m/s band.
- `touchdown` enters LANDED with throttle 0 and pulse 1000 us; it stays landed.
- The outer loop turns the altitude error (`setpoint_m - z`) into a commanded vertical speed and limits climb to below 2.5 m/s and sink to below 1.2 m/s.
- The inner loop turns the vertical-speed error (`vz_cmd - vz`) into a throttle command in the range 0 to 1, with integral action for the slow thrust loss, output saturation and anti-windup so the integral does not grow while the output is saturated.
- After ARM, no pulse may rise faster than 100 us per 10 ms. This is the spin-up ramp.
- Map throttle 0 to 1 to pulse 1000 to 2000 us. Set `mode_changed` when the mode changes so `hub.c` writes `MODE`; set `vz_cmd`, `throttle` and `pulse_us` on every step.
- No check requires the controller to recompute on every 2 ms IMU sample: the flight checks require a motor command before the next sample (`loop-timing`), so a controller updated at 250 Hz with the last pulse held in between passes them; the reference calls `control_step` every sample.

### TODO 3: `firmware/src/health.c`

Implement every function declared in `firmware/include/health.h`: barometer health, failsafe descent command, touchdown detection and disarm.

- `void health_init(health_state_t *s)`: clear the detector state.
- `void health_begin_flight(health_state_t *s, uint32_t baro_seq)`: reset the detectors at ARM with the current `baro_seq`.
- `void health_step(health_state_t *s, int in_failsafe, uint32_t baro_seq, uint32_t baro_p, float z_est, float vz_est, float dt, health_out_t *out)`: called once per IMU step while armed. Inputs are `in_failsafe` (1 once the controller is in FAILSAFE_LAND), the barometer sequence `baro_seq` and value `baro_p`, the fused altitude `z_est` (m) and vertical speed `vz_est` (m/s), and the step `dt` (s). Fill `out`: `new_baro_sample`, `new_fault`, `baro_fault`, `touchdown`, `disarm` and `descent_vz`.

Required behaviour of `health_step`:

- The fault kind is drawn per run from the seed, and the statement does not say which one a run gets. A stuck barometer is detected from the value repeating while `BARO_SEQ` keeps counting: `HEALTH_STUCK_SAMPLES` consecutive equal new values latch `baro_fault`. Changes of `BARO_SEQ` alone are not proof of a healthy sensor.
- A missing barometer is detected when `BARO_SEQ` stops advancing for longer than `HEALTH_MISSING_TIMEOUT_S`.
- Set `new_baro_sample` when `baro_seq` advances. Set `new_fault` only on the step the fault is first detected. `baro_fault` stays latched after the fault.
- Report a valid `descent_vz` inside the 0.2 to 0.8 m/s descent band while a fault is present (`HEALTH_FAILSAFE_DESCENT_VZ = -0.40f` is a valid choice; the reference uses -0.35 m/s to keep margin to the 0.5 m/s touchdown-speed limit). When a stuck fault happens at 30.5 s above 4 m, the vehicle has no absolute altitude measurement until the rangefinder is valid again below 4 m: the altitude estimate may drift by up to 0.5 m (4 sigma of the accelerometer dead-reckoning error over 6 s at 0.35 m/s; 0.13 m 1 sigma), so the descent requirement for that blind segment is the 0.2 to 0.8 m/s rate band and reaching below 4.0 m within 11.0 s of the failsafe claim, followed by landing and disarming by 50 s.
- Once `in_failsafe` is 1, declare `touchdown` and set `disarm` when `z_est` reaches `HEALTH_TOUCHDOWN_Z_M`; both stay latched.
- Do not raise a fault on varying barometer values in normal flight.

## The checks

There are 14 checks with weights that add up to 28. The run exits 0 only when every check passes. `results.json` and `report.html` show each check's detail line, and the report also shows your progress beyond what the untouched starter passes.

The one steady-state accuracy requirement is **±0.20 m**: every check that judges a
steady-state mean altitude error (the three last-second means in `hold-accuracy`, the
18.0-20.0 s, 22.0-24.0 s and 31.0-32.0 s means) uses it. With the rangefinder out of
range above 4 m the barometer (4 Pa noise, 0.336 m per 50 Hz sample) is the only absolute
altitude sensor; over 2000 seeds the reference steady-window error has 0.033 m pooled
standard deviation (worst window 0.042 m) and a simple fixed-gain complementary filter
0.041 m, so ±0.20 m is the smallest 0.05 m step at which the reference fails fewer than
1 window in 100,000 and that simple estimator fewer than 1 in 1,000 (extrapolated from
the fitted normal spread). Transients use dynamic parts: the takeoff reach band and step
settle band are ±0.35 m around the set point (the 0.20 m steady allowance plus a 0.15 m
dynamic part), rise is measured between the settled altitudes before and after the step,
overshoot is measured above the settled altitude (0.30 m takeoff, 0.50 m step, 0.40 m
anti-windup), and the gust and drop deviations are measured from the settled altitude
before them (0.60 m gust, 0.40 m drop).

| Check id | Weight | Pass condition | Example failure detail |
|---|---:|---|---|
| `build` | 1 | `fc.elf` builds with west for `stm32f4_disco` after the headers are replaced with the grader's copies. | `firmware build failed: /tmp/qd-stage/fw/src/control.c:8:30: error: expected expression before ';' token` |
| `native-tests` | 1 | The trusted host suite compiled against your three modules passes every check and exits 0. On failure the detail shows the first three failed checks with their measured value and limit. | `native suite failed: passed=30 failed=1 rc=1 (total 31, expected 31); NATIVE_FAIL barometer-only altitude RMS below 10 cm: measured 0.190806, limit < 0.1` |
| `arm-discipline` | 2 | Every pulse is 1000 us before ARM and after disarm, and after ARM no pulse rises more than 100 us per 10 ms. | `post-disarm pulse 1200 us at 43.500 s, limit 1000 us` |
| `takeoff` | 2 | The altitude reaches 1.5 m ±0.35 m (the 0.20 m steady allowance plus a 0.15 m dynamic part) within 3 s of ARM with overshoot above the settled altitude (mean 7.0-8.0 s) below 0.30 m. | `reached the 1.5 m +-0.35 m band at 4.000 s after ARM (5.000 s), limit 3.0 s` |
| `step-response` | 3 | For the 1.5 to 6.0 m step at 8.0 s: 10-90% rise between the settled altitudes before (7.0-8.0 s) and after (13.0-14.0 s) below 4 s, overshoot above the settled altitude below 0.50 m, and within 6.0 m ±0.35 m (0.20 m steady allowance plus 0.15 m dynamic part) by 6 s after the step. | `10-90% rise 4.500 s (8.000 s to 12.500 s), limit 4.0 s` |
| `hold-accuracy` | 3 | The RMS deviation of the altitude error from its window mean is below 0.10 m in each quiet window 5.0-8.0 s, 12.0-14.0 s and 22.0-26.0 s, and the mean altitude error over the last second of each quiet window (7.0-8.0 s, 13.0-14.0 s, 25.0-26.0 s) is within ±0.20 m. | `mean altitude error -0.300 m in 25.000-26.000 s, limit +-0.20 m` |
| `gust-rejection` | 2 | During the 14.0-17.0 s downdraft the altitude deviation from the settled altitude (mean 13.0-14.0 s) is below 0.60 m, and the mean altitude error over 18.0-20.0 s is within ±0.20 m. | `gust deviation 0.750 m from settled altitude 6.000 m at 15.500 s (14.0-17.0 s), limit 0.60 m` |
| `payload-drop` | 2 | During 20.0-22.0 s the altitude deviation from the settled altitude (mean 18.0-20.0 s) is below 0.40 m, and the mean altitude error over 22.0-24.0 s is within ±0.20 m. | `drop deviation 0.450 m from settled altitude 6.000 m at 20.500 s (20.0-22.0 s), limit 0.40 m` |
| `anti-windup` | 3 | On the 38 s-fault flight (the stuck flight is already in failsafe descent at 31-32 s): after the brownout ends at 27.5 s, overshoot above the settled altitude (mean 31.0-32.0 s) is below 0.40 m and the mean altitude error over 31.0-32.0 s is within ±0.20 m. | `overshoot 0.641 m above the settled altitude 6.000 m at 29.188 s, limit 0.40 m` |
| `rate-limits` | 1 | Climb is below 2.5 m/s, and sink is below 1.2 m/s outside 26.0-28.5 s and the failsafe descent. | `climb 3.988 m/s at 27.968 s, limit 2.50 m/s` |
| `baro-fault` | 2 | `MODE = FAILSAFE_LAND` is written within 300 ms of 30.5 s for the stuck kind (or within 800 ms of 38.0 s for the missing kind: the 0.50 s timeout plus 300 ms), no earlier failsafe is written, and the descent follows: on the late missing fault the altitude falls below 1.7 m within 2.0 s of the claim; on the early stuck fault (started above the 4 m rangefinder ceiling) the altitude falls below 4.0 m within 11.0 s of the claim. | `FAILSAFE_LAND at 38.520 s (missing fault, delay 0.520 s after 38.000 s), limit 0.800 s` |
| `failsafe-landing` | 3 | The drone touches down by 50 s, descent from 0.5 s after the failsafe write to 0.2 s before touchdown is 0.2-0.8 m/s, touchdown speed is below 0.5 m/s, bounce is at most 0.1 m, and all pulses are 1000 us within 1 s of touchdown. | `the failsafe never starts (no MODE=FAILSAFE_LAND write)` |
| `loop-timing` | 2 | From ARM to disarm, at least 99% of IMU samples have a new motor command (a motor pulse above 1000 us) written before the next sample, as recorded by the plant, and median sample-to-`LOOP` latency is below 300 us. | `motor command written before the next sample for 50.000% of 21065 IMU samples (missing motor commands 10533, first at 1.002 s), limit 99.0%` |
| `actuator-smoothness` | 1 | Throttle total variation in the quiet windows 5.0-8.0 s, 12.0-14.0 s and 22.0-26.0 s is below 3.50. | `total throttle variation 4.210 over 5.0-8.0, 12.0-14.0, 22.0-26.0 s (largest window 22.0-26.0 s: 1.530), limit 3.50` |

## How to run

- **Sample host suite** (fast, gcc on the host, no Renode):

  ```
  cd /workspace/firmware/tests && make && ./test_sample
  ```

  It prints one `PASS name` or `FAIL name` line per check and the last line `SUMMARY pass=N fail=M`. The exit code is 0 only when `M` is 0. The starter fails most of the checks; the three finished modules pass all 13 checks.

- **Full run**: press **Run** in the IDE or run `/workspace/scripts/entrypoint.sh` inside the run image. The entrypoint replaces the headers with the grader's copies, runs the hidden host suite, builds `fc.elf` once, chooses the two seeds (first seed and the next seed with the other barometer fault kind), flies each for 50 virtual seconds and validates both plant logs together. Every check passes only if it passes in both flights. The run takes a few minutes of wall time; the exit code is 0 only when all 14 checks pass. A build failure still writes the report and shows the compiler errors.

- **Replay an evaluation**: set `QUAD_SEED=n` when starting the entrypoint to replay the same pair of flights, for example:

  ```
  QUAD_SEED=1234 bash /workspace/scripts/entrypoint.sh
  ```

  Without `QUAD_SEED` the first seed is drawn after the build and the second seed is the next seed with the other barometer fault kind.

- **Where the evidence is**: after a run, `/workspace/output/report.html` is the report and `/workspace/output/results.json` is the machine-readable result. Per-flight logs are `/workspace/output/logs/flight1/` and `/workspace/output/logs/flight2/` (`plant.csv`, `events.log`, `uart.txt`), and `/workspace/output/build.log` is the west build log. The first line of the run log and the report header show both seeds and the replay command.

## How to read the report

The report has the score, the per-check table with detail lines, a timeline and plots:

- **Altitude (plant truth) and set point**: the true altitude from `plant.csv` and the step set point. Use it to see takeoff, the step to 6 m, the gust at 14-17 s, the drop at 20 s, the brownout at 26-27.5 s, the move to 2 m at 32 s and the landing after 38 s.
- **Participant altitude estimate (UART)**: the altitude your firmware prints in its once-per-second `fc t=... z=... cm vz=... cm/s mode=...` UART line, when present. Use it to compare your estimate with plant truth.
- **Motor 0 throttle**: the throttle from the motor register, 0 to 1. Use it to see saturation and how hard the controller works during the gust, the drop and the brownout.
- **Sample-to-LOOP latency histogram**: the delay from each IMU sample to the `LOOP` write for that sample. Use it to check the 500 Hz loop keeps up.
- **Timeline**: the script events (`arm`, `setpoint`, `gust_start`, `gust_end`, `drop`, `brownout`, `brownout_end`, `baro_stuck`) and every `MODE` write your firmware makes. Use it to see when the mode changed and whether the failsafe started after 38 s.
- **Logs**: the tail of the build log, the participant UART log and the plant events log.

## Where to start

Work in this order. It is measured on seed 1234 with the starter's other modules left in place.

1. **Run the starter and the sample suite first.** Read `firmware/include/quad_hub.h` and the four interface headers `fusion.h`, `control.h`, `health.h` and `motors.h`. Run `cd /workspace/firmware/tests && make && ./test_sample`: the starter fails most of the checks and passes the four safety defaults (`disarmed output is 1000 us in DISARMED`, `pulses stay in range and rise at most 100 us per 10 ms`, `integrator does not wind up while saturated`, `no stuck fault on varying barometer samples`). Read `firmware/src/hub.c` to see how the hub is accessed and how the three modules are called.
2. **TODO 1, `firmware/src/fusion.c`.** Do the calibration functions first, then `fusion_finish_calibration`, then prediction, barometer and rangefinder updates. The sample suite checks calibration and rest state. Finishing TODO 1 alone changes no flight check: the starter's five passing checks stay the same because the controller stub still keeps the motors at 1000 us. What you can observe is the sample suite's fusion checks passing and the UART log showing the fused altitude and vertical speed wandering near zero with the mode still 0.
3. **TODO 2, `firmware/src/control.c`.** Do the arming and mode path first, then the climb and sink limits, then the cascade, then saturation and anti-windup. With TODO 1 and TODO 2 done, 10 of 14 checks pass; `native-tests`, `baro-fault` and `failsafe-landing` still fail (the starter's control stub never commands the motors above 1000 us, so `loop-timing` passes only once TODO 2 runs the control loop). Doing TODO 2 before TODO 1 does not work: control alone sees an estimate that stays at zero, climbs without limit and fails `rate-limits`; it scores 3 of 14 checks.
4. **TODO 3, `firmware/src/health.c`.** Add the stuck and missing barometer detectors, the latched fault, the descent command and touchdown detection. With all three modules an evaluation passes 14 of 14 checks (both flights, stuck and missing barometer).

Run the sample suite after each function you change; it takes seconds. Run the full test after each module so you can read the checks and the plots. An ordered hint ladder is provided with the task if you get stuck. Do not change the headers.

## Glossary

| Term | Meaning in this task |
|---|---|
| Accelerometer specific force | The acceleration measured along the body z axis, including gravity: about +9.81 m/s^2 at rest. Subtract gravity and the calibrated bias to get vertical acceleration. |
| Barometer reference | The pressure `p0_pa` at the take-off point, averaged while the drone sits on the platform. Pressure falls by 11.9 Pa per metre of altitude. |
| Complementary filter | A filter that blends a short-term inertial estimate (accelerometer integrated over time, accurate quickly but drifting) with a long-term absolute measurement (barometer or rangefinder, accurate slowly) using complementary weights. |
| Two-state Kalman filter | A filter that tracks altitude and vertical speed with an uncertainty for each and blends each measurement by its uncertainty. The fusion header declares the state for this structure. |
| Bias | A constant accelerometer offset in each run, in m/s^2, estimated while disarmed on the platform and subtracted from every prediction. |
| Saturation | Limiting a command to its allowed range: throttle 0 to 1, pulse 1000 to 2000 us, vertical-speed command to the climb and sink limits. |
| Anti-windup | Preventing the integrator from growing while the output is saturated, so the controller does not overshoot when the saturation ends. |
| Cascade | Two controllers in series: the outer altitude controller produces a vertical-speed set point, and the inner vertical-speed controller produces the throttle. |
| Feed-forward | A fixed command added to the controller output to hold a nominal condition. Here a fixed throttle term near the hover throttle helps the controller without waiting for the integrator; because the hover throttle depends on the battery voltage and the dropped buoy, the controller still needs integral action to remove the remaining steady-state error. |
| Slew limit | A limit on how fast a command may change per step. The spin-up ramp is a pulse slew limit of 100 us per 10 ms after ARM. |
| Integrator | The accumulated part of the controller that removes steady error, such as the slow thrust loss during the flight and the different hover throttle before and after the buoy drops. |
| Failsafe | The safe behaviour after a sensor fault: enter FAILSAFE_LAND, command a slow descent inside the 0.2 to 0.8 m/s band, and land without relying on the failed sensor. |
| Touchdown detection | Declaring that the drone has reached the water platform from the fused altitude during the failsafe descent, then setting LANDED and disarming the motors to 1000 us. |
| Range invalid | The rangefinder returns `0xFFFFFFFF` when the distance is outside 50 to 4000 mm. |
| Barometer delay | The barometer value reflects the altitude 20 ms earlier; compensating it is optional and improves the estimate by about 2 cm at full climb rate. |
| Total variation | The sum of the absolute changes of the throttle between consecutive samples in a window. A larger value means a busier actuator. |
| Brownout | The 26.0 to 27.5 s interval when total thrust is capped at 30% of maximum, below hover, so the drone sinks and the controller output saturates. |
| Modal state | The values of `MODE`: 0 DISARMED, 1 TAKEOFF, 2 HOLD, 3 FAILSAFE_LAND, 4 LANDED. `hub.c` writes `MODE` when `control_step` reports a change. |