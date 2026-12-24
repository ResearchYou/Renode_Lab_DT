# UnderDeck: altitude hold for a bridge-inspection quadcopter (scenario design)

Branch: `stm32f4/quad-altitude-hold`. Image tag: `stm32f4-quad-altitude-hold` (this image
is the full variant; the build tag is `renode-lab/underdeck:qd04` during development).
Design source: `factory/plans/quad/SPEC.md`.

## 1. Story and teaching goals

The Anghel Saligny bridge carries the railway over the Danube at Cernavodă. Its steel deck
is inspected from below by a small quadcopter that flies 2 to 6 m above the water, under the
deck, where there is no GPS. It holds its height from a barometer, an accelerometer and a
downward rangefinder, and drops a floating water-quality sensor into the river during the
flight. Trains passing overhead push gusts of air down from the deck. The participant
rewrites the altitude firmware: arming, sensor fusion, a cascaded height controller that
does not wind up, and a safe landing when the barometer fails. The acceptance test is one
scripted 50-second flight on a trusted physics model with a fresh random seed.

The scenario teaches: the memory-mapped sensor hub and its 500 Hz data-ready interrupt;
calibration of accelerometer bias and barometer reference; altitude and vertical-speed
fusion from accelerometer, delayed barometer and rangefinder with a range-window offset;
a cascaded altitude to vertical-speed to throttle controller with saturation, anti-windup,
climb and sink limits and a spin-up slew limit; a mode state machine with a latched
failsafe; stuck and missing barometer detection; touchdown detection on the fused estimate;
and diagnosis from the plant log, report plots and timeline.

## 2. Topology

One Renode machine (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`.

| Part | What | Trusted |
|---|---|---|
| `fc` | participant `fc.elf` (the participant's `firmware/`) | no |
| `sysbus.hub` | `QuadPlant.cs` at `0x50000000`: sensor hub registers, data-ready IRQ, 1 kHz vertical physics, the 50 s flight script, `plant.csv` and `events.log` | yes |
| `MOTOR0..3` | motor commands in hub registers `0x30..0x3C`, 1000 to 2000 us; TIM3 PWM is not used | yes |
| USART2 | participant debug log (`uart.txt`), shown in the report, never graded | no |

The data-ready IRQ is NVIC line 62, level triggered, fires once per IMU sample at 500 Hz
and is dropped by reading `STATUS`. The host suite runs on the worker in a separate process
from the Renode plant.

## 3. Trust boundary and what can change

- **Trusted, not participant-editable in the image**: `/workspace/trusted/` (the Renode
  plant `trusted/renode/QuadPlant.cs`, the trusted host suite `trusted/native/`, the flight
  runner and validator `trusted/tools/`), `/workspace/scripts/entrypoint.sh`,
  `/workspace/renode/` and the image copies of the interface headers.
- **Participant-editable**: `/workspace/firmware/` and everything under it, in particular
  `firmware/src/fusion.c`, `firmware/src/control.c`, `firmware/src/health.c` and
  `firmware/tests/`. The participant can also edit the fixed headers and given files in
  their copy, but the entrypoint overwrites `firmware/include/*.h` with the trusted copies
  before the host suite, the build and the flight.
- **Seeds**: after the build the first seed is drawn in `/tmp/run` unless `QUAD_SEED` is set;
  the second seed is the next seed after the first whose barometer fault kind is the other kind
  (normally `seed + 1`; consecutive seeds draw the same kind for about 10 % of seeds). One
  evaluation flies both seeds (50 s each) and every check passes only if it passes in both
  flights; the report shows both flights. Each seed drives the accelerometer bias, weather
  pressure `p0`, gust scale, dropped mass, battery starting voltage, vehicle mass scale (±8 %),
  barometer fault kind (stuck value or missing `BARO_SEQ`), stuck-value offset (1.5 to 3 m) and
  slow barometer drift (0 to 0.4 m low from 32 s); the noise stream starts after those nine
  draws. The report header and the first line of the run log show both seeds and
  `replay this evaluation with QUAD_SEED=<first seed>`.
- **Image layout**: `/workspace/firmware_seed` and `/workspace/firmware` hold the starter,
  `/workspace/problem_seed` holds `problem.md`, `/workspace/trusted` the harness, and
  `/workspace/output` is the only writable directory during a run. The image contains no
  `reference/` tree and runs as root with root-owned files and no group or other write bit.

## 4. Plant and sensor model (trusted)

Vertical axis only; the attitude loop is a black box that keeps the drone level. Integrated
at 1 kHz virtual time:

- Mass 1.40 kg with the buoy, 1.15 kg after the drop, both scaled by a per-run vehicle
  mass factor drawn ±8 % (`mass_kg` logged, and `drop_mass_kg` varies ±0.03 kg before the
  scale); g = 9.81 m/s^2.
- Motor throttle `u = (pulse - 1000) / 1000` clamped to [0, 1], first-order lag with 40 ms
  time constant; static thrust `T = 8.0 N * (0.3 u + 0.7 u^2) * (V / 16.8)^2`.
- Battery `V = V0 - 0.012 V/s * t_armed`, with `V0` drawn uniformly from 14.4 to 14.8 V
  per run (4S pack not always full; thrust scales as `(V / 16.8)^2`).
- Air drag `-0.25 * v_rel * |v_rel|` N with `v_rel = v - w`.
- Ground at z = 0: no penetration; touchdown speed recorded.
- Hover throttle is about 0.60 with the buoy and 0.53 without at 16.8 V, and higher from
  a lower starting voltage (about 0.72 and 0.64 at 14.4 V).
- `ACC_Z` = `(F_thrust + F_drag + F_ground) / m` + bias + noise (sigma 0.15 m/s^2), bias
  uniform in [-0.30, 0.30] m/s^2 per run.
- `BARO_P` = `p0 - 11.9 Pa/m * (z(t - 20 ms) + drift(t))` + noise (sigma 4 Pa, about
  0.34 m); `p0` uniform in [99000, 103000] Pa per run; 50 Hz. `drift(t)` ramps linearly
  from 0 at 32 s to a drawn value in [-0.4, 0] m at 50 s (slow low drift near the ground).
- `RANGE_MM` = z + noise (sigma 10 mm), 25 Hz, valid 50 to 4000 mm, `0xFFFFFFFF`
  otherwise.

Flight script (fixed): 0-1 s calibrate disarmed; 1.0 s ARM and set point 1.5 m; 8.0 s set
point 6.0 m; 14.0-17.0 s downdraft w = -3.0 m/s (±20% per run); 20.0 s buoy release
(1.40 to 1.15 kg, ±0.03 kg); 26.0-27.5 s brownout with total thrust capped at 30% of
maximum; 30.5 s stuck barometer fault on the stuck-fault flight (value repeats,
`BARO_SEQ` keeps counting; the vehicle is in the 6 m hold above the 4 m rangefinder
ceiling); 32.0 s set point 2.0 m on the missing-fault flight; 38.0 s missing barometer
fault on the missing-fault flight (frozen `BARO_SEQ`); from the fault (30.5 or 38.0 s)
to 50.0 s detect and land on accelerometer and rangefinder and disarm. Every evaluation
flies one stuck seed and the next seed with the opposite (missing) kind, so both fault
kinds and both fault times are always exercised. Above 4 m the stuck flight has no
absolute altitude sensor: accelerometer dead reckoning over 6 s at 0.35 m/s drifts about
0.13 m (1 sigma; residual 0.0067 m/s2 bias calibration error gives 0.11 m and 0.15 m/s2
noise 0.05 m), so the stated accuracy limit for the blind segment is 0.5 m (4 sigma)
and the checked requirement is the 0.2-0.8 m/s descent band and reaching below 4.0 m
within 11 s of the claim.

## 5. Evidence sources

- `plant.csv`: one row per 1 ms tick with `t_us, z_mm, v_mms, wind_mms, mass_g, thrust_mN,
  m0..m3, mode, armed, acc_z, baro_p, baro_seq, range_mm, imu_seq, loop_seq, loop_lat_us,
  range_seq, motor_seq`, preceded by the seed and plant parameters (`mass_kg`,
  `baro_fault_missing`, `baro_stuck_offset_m`, `baro_drift_m` among them). `motor_seq`
  counts motor-command writes (pulses above 1000 us) so the check sees per-sample commands.
- `events.log`: script events (`arm`, `setpoint`, `gust_start`, `gust_end`, `drop`,
  `brownout`, `brownout_end`, `baro_stuck` or `baro_missing`) and every `MODE` write, with
  microsecond time.
- The trusted host suite result (`native_suite.log`) for `native-tests`.
- The west build return code and log for `build`.
- The participant UART log (`uart.txt`) is shown in the report and parsed only to draw an
  optional estimate series; it is never graded.
- `MODE` and `LOOP` writes are claims from the participant. The checks that use them also
  read the physics: `baro-fault` requires the landing to follow the mode write, and
  `loop-timing` uses the plant's per-sample motor-command counter (`motor_seq`) plus the
  `LOOP` latency, not the `LOOP` claim alone.

## 6. Checks

Weights add up to 28; all 14 checks are required for exit code 0. Evidence is `plant.csv`
and `events.log` except for `build` and `native-tests`.

The one steady-state accuracy requirement is **±0.20 m**: every check that judges a
steady-state mean altitude error uses ±0.20 m around the set point. With the rangefinder
out of range above 4 m the barometer is the only absolute altitude sensor; its 4 Pa noise
is 0.336 m per 50 Hz sample. Over 2000 offline seeds the reference steady-window error has
0.033 m pooled centered standard deviation (worst window 0.042 m) and a simple fixed-gain
complementary filter 0.041 m; ±0.20 m is the smallest 0.05 m step with fewer than 1
window in 100,000 for the reference and fewer than 1 in 1,000 for the simple estimator
(extrapolated from the fitted normal spread). Transient checks (takeoff band, step rise,
overshoot, settle time, gust and drop deviations) are measured relative to the altitude
where the vehicle settles, or use a dynamic part: 0.15 m around the set point for takeoff
reach and step settle (0.20 steady + 0.15 dynamic = ±0.35 m), 0.30 m takeoff overshoot,
0.50 m step overshoot, 0.40 m anti-windup overshoot, 0.60 m gust deviation and 0.40 m
drop deviation. These dynamic parts are distances from the requirement, independent of
how the reference happens to fly.

| Check id | Weight | Threshold and reason |
|---|---:|---|
| `build` | 1 | `fc.elf` builds with west for `stm32f4_disco` after the headers are replaced; a build failure still produces a report with the compiler errors. |
| `native-tests` | 1 | trusted host suite (31 checks) exits 0 with all checks passed and the correct nonce; on failure the detail shows the first three failed checks with measured value and limit; catches unit-level errors such as bias symmetry, saturation, anti-windup and the HOLD transition before flight. |
| `arm-discipline` | 2 | every pulse 1000 us before ARM and after disarm, and after ARM no pulse rises more than 100 us per 10 ms; safe arming and a motor spin-up ramp. |
| `takeoff` | 2 | reaches 1.5 m ±0.35 m (the 0.20 m steady allowance plus a 0.15 m dynamic part) within 3 s of ARM with overshoot above the settled altitude (mean 7.0-8.0 s) below 0.30 m; confirms the takeoff mode and outer loop start cleanly without counting the allowed steady error as takeoff error. |
| `step-response` | 3 | 1.5 to 6.0 m step at 8.0 s: 10-90% rise between the settled altitudes before (7.0-8.0 s) and after (13.0-14.0 s) below 4 s, overshoot above the settled altitude below 0.50 m, within 6.0 m ±0.35 m (0.20 m steady allowance plus 0.15 m dynamic part) by 6 s (14.0 s); the main altitude tracking and stability check. |
| `hold-accuracy` | 3 | RMS deviation of the altitude error from its window mean below 0.10 m in the quiet windows 5.0-8.0 s, 12.0-14.0 s and 22.0-26.0 s (oscillation around the mean), and the mean altitude error over the last second of each quiet window (7.0-8.0 s, 13.0-14.0 s, 25.0-26.0 s) within ±0.20 m; fusion noise, controller steady accuracy and integral action against the unknown hover throttle. |
| `gust-rejection` | 2 | downdraft 14.0-17.0 s: deviation from the settled altitude (mean 13.0-14.0 s) below 0.60 m; mean error over 18.0-20.0 s (around 2 s after the end) within ±0.20 m; disturbance rejection. |
| `payload-drop` | 2 | drop 20.0-22.0 s: deviation from the settled altitude (mean 18.0-20.0 s) below 0.40 m; mean error over 22.0-24.0 s (from 2 s after the drop) within ±0.20 m; integral action and mass-change recovery. |
| `anti-windup` | 3 | on the 38 s-fault flight (the stuck flight is in failsafe descent by 31 s) after the 26.0-27.5 s brownout: overshoot above the settled altitude (mean 31.0-32.0 s) below 0.40 m and mean error over 31.0-32.0 s within ±0.20 m; checks the integrator did not wind up during saturation. |
| `rate-limits` | 1 | climb below 2.5 m/s and sink below 1.2 m/s outside 26.0-28.5 s and the failsafe descent; keeps the flight inside its speed envelope. |
| `baro-fault` | 2 | `MODE = FAILSAFE_LAND` within 300 ms of 30.5 s for a stuck barometer (800 ms of 38.0 s for a missing one: 0.50 s timeout plus 300 ms), no earlier failsafe, and the descent follows: on the early stuck flight (above the 4 m rangefinder ceiling) altitude below 4.0 m within 11.0 s of the claim (2 m at the slowest allowed 0.2 m/s is 10 s plus 1 s margin), on the late missing flight below 1.7 m within 2.0 s; checked on both flights. |
| `failsafe-landing` | 3 | touchdown by 50 s; descent 0.2-0.8 m/s from 0.5 s after the failsafe write to 0.2 s before touchdown; touchdown speed below 0.5 m/s; no bounce above 0.1 m; all pulses 1000 us within 1 s of touchdown; safe landing and disarm. |
| `loop-timing` | 2 | from ARM to disarm at least 99% of IMU samples have a new motor command (pulse above 1000 us) written before the next sample as recorded by the plant, and median sample-to-`LOOP` latency below 300 us; keeps the 500 Hz loop inside the 2 ms sample period. |
| `actuator-smoothness` | 1 | throttle total variation in the quiet windows 5.0-8.0 s, 12.0-14.0 s and 22.0-26.0 s below 3.50; discourages chattering commands to the motors. |

The untouched starter passes `build`, `arm-discipline`, `rate-limits` and
`actuator-smoothness` (measured baseline; its control stub writes only 1000 us pulses, so
the plant-observed `loop-timing` now fails it), so the report shows progress on the remaining
ten checks "beyond the starter".

## 7. Report and baseline

The validator writes `/workspace/output/results.json` (labkit schema `labkit.results/1`)
and `/workspace/output/report.html`. The report shows the score, the check table with detail
lines (both flights), task progress beyond the starter, both flights' altitude and set point
plots, the optional UART estimate plots, the throttle plots, the loop-latency histograms,
the event and mode timelines and the tails of the build, UART and events logs. The report
header and the first line of the run log show both seeds and
`replay this evaluation with QUAD_SEED=<first seed>`. `validate.py` calls
`results.baseline(LEVEL_BASELINE[level])` with the same per-level ids as `scenario.yaml`'s
`baseline:` map, measured from the untouched starter runs per level.

## 7a. Two levels from one tree

`QUAD_LEVEL` is an image build argument (default 2: the participant writes all three of
`fusion.c`, `control.c`, `health.c`). Level 1 is the course lab: the image installs the
complete reference `fusion.c` and `health.c` as the given modules and seeds only a stub
`control.c` (~160 changed lines; level 2 is ~460 lines across the three files), and uses
`ide/problem/problem-l1.md`. Both levels grade the same 14 checks; level 1's no-regression
baseline is the starter's four passing checks (`build`, `arm-discipline`, `rate-limits`,
`actuator-smoothness`). Mutation patches that live only in the level-1 given files
(`fusion.c`, `health.c`, `hub.c`) are `not applicable` at level 1 and `EXPECTED_L1`
records that.

## 8. Known limits

- The host suite links participant modules into its own process; the nonce stops simple
  forged summaries but not a program that inspects its process. Flight checks read only the
  plant logs and are the anti-cheat evidence.
- Two flights per evaluation; each seeded flight draws its own bias, weather, gust, dropped
  mass, vehicle mass (±8 %), battery voltage, barometer fault kind, stuck offset and slow
  drift. An evaluation always has one stuck and one missing barometer flight; a firmware
  special-cased to one seed or one fault kind does not generalise.
- The plant is one vertical axis with a black-box attitude loop; horizontal flight and
  yaw are outside the scenario.