# UnderDeck: altitude hold for a bridge-inspection quadcopter
## Level 2: barometer health and the landing

The Anghel Saligny bridge carries the railway over the Danube at Cernavodă. A small quadcopter inspects its steel deck from below, where there is no GPS, and drops a floating water-quality sensor (the buoy) into the river on the way. It holds its height with a barometer, an accelerometer and a rangefinder that looks down at the water. The altitude firmware was rewritten in a hurry and put the last drone into the river. It has three modules: `fusion.c` estimates altitude and vertical speed, `control.c` turns them into motor commands, `health.c` watches the barometer and the landing.

**You write `firmware/src/health.c`** (about 110 lines): it notices when the barometer has failed, says how fast to come down, and says when the drone has landed. `control.c` and `fusion.c` are given and work.

Your firmware flies three scripted 60-second flights on a physics model of the drone. The barometer fails on each of them in its own way: once its value gets stuck, once its samples stop, and once its reading jumps and stays wrong. A check passes when it passes on all three flights.

## What the bridge asks for

The numbers behind the checks:

- The camera is focused at 1.0 m and sharp from 0.8 to 1.2 m. Once settled, the drone must stay within **±0.20 m** of its set point on average.
- The deck is 7.0 m above the take-off platform and the inspection height is 6.0 m. The top of the airframe is 0.30 m above the point whose altitude is measured. 7.0 − 6.0 − 0.20 − 0.30 leaves **0.50 m** for an overshoot before the drone hits the steel.
- A drone whose barometer has failed must be on the platform before the battery reserve is used up: **by 60 s**.

The other limits are the airframe's specification: climb and sink speed, spin-up ramp, touchdown speed.

## The flight

| Time (s) (one moment in each range is drawn for every run) | What happens |
|---|---|
| 0 to 1 | On the platform, disarmed. The sensors are calibrated. |
| 1 | `RC_ARM` becomes 1, set point 1.5 m |
| 8 | Set point 6.0 m |
| 14 to 17 | A train passes: a downdraft of 3.0 m/s, ±20 % |
| 20 | The buoy drops: the mass goes from 1.40 kg to 1.15 kg |
| 26 to 27.5 | Brownout: the motors give at most 30 % of their full thrust, less than hovering takes. The drone sinks, and from 31 s the ±0.20 m count again: these 3.5 s set how stiff the altitude loop has to be. |
| 30.5 to 52 | *Stuck flight:* from here `BARO_P` repeats one value, 1.5 to 3 m away from the true altitude, while `BARO_SEQ` keeps counting |
| 30 to the fault | The barometer is slow: it pauses for 0.46 s, then delivers each value four times, with another such pause after every 4 to 16 samples. **This is not a fault.** |
| 36 | Set point 2.0 m |
| 32 to 52 | *Missing flight:* from here `BARO_SEQ` stands still and no new sample comes |
| 30.5 to 52 | *Jump flight:* from here the barometer shows 1.25 to 1.75 m too much or too little and stays like that. It delivers a new value with fresh noise 50 times a second, without pauses and repeats. |
| to 60 | Descend without the barometer, land on the platform, motors off |

Before that the barometer has two harmless hiccups per flight: once it returns the same value for three more samples, and once 22 samples do not come, 0.46 s from one sample to the next. **Neither is a fault.**

Each flight draws its own sensor noise, accelerometer bias (up to ±0.30 m/s²), air pressure at the platform (99,000 to 103,000 Pa), downdraft, masses (±8 %), battery voltage (14.4 to 14.8 V, falling by 0.012 V/s) and fault time. The throttle that hovers is therefore different on every flight and changes during it. From 32 s on the barometer also drifts slowly, by up to 0.4 m at 60 s.

## The hardware

An STM32F4 (Cortex-M4F, board `stm32f4_disco`) runs Zephyr 4.4.1. Sensors and motors are registers of a *sensor hub* at `0x50000000`; the given `hub.c` reads and writes them, so you do not have to.

| Offset | Name | R/W | Meaning |
|---|---|---|---|
| `0x00` | `ID` | R | `0x51484231` |
| `0x04` | `STATUS` | R | New data: bit 0 accelerometer, bit 1 barometer, bit 2 rangefinder, bit 3 pilot. Reading clears the bits and the interrupt. |
| `0x08`, `0x0C` | `IMU_SEQ`, `ACC_Z` | R | Accelerometer: sample counter; acceleration including gravity, signed, mm/s² (about 9810 at rest). 500 Hz. |
| `0x10`, `0x14` | `BARO_SEQ`, `BARO_P` | R | Barometer: sample counter; pressure in 1/16 Pa. 50 Hz, noise 4 Pa (0.34 m) per sample, 20 ms late. |
| `0x18`, `0x1C` | `RANGE_SEQ`, `RANGE_MM` | R | Rangefinder: sample counter; distance to the water in mm, `0xFFFFFFFF` when it is not between 50 and 4000. 25 Hz, noise 10 mm. The water surface and the platform are both z = 0. |
| `0x20`, `0x24`, `0x28` | `RC_SEQ`, `RC_ARM`, `RC_ALT_MM` | R | Pilot: command counter; 1 armed, 0 disarmed; altitude set point in mm |
| `0x30` to `0x3C` | `MOTOR0` to `MOTOR3` | R/W | Pulse in µs, 1000 (off) to 2000 (full) |
| `0x40` | `MODE` | W | 0 DISARMED, 1 TAKEOFF, 2 HOLD, 3 FAILSAFE_LAND, 4 LANDED |
| `0x44` | `LOOP` | W | The `IMU_SEQ` whose control step has just ended |

`include/quad_hub.h` has the names and scales. Altitude is in metres above the platform, up is positive; pressure falls by 11.9 Pa per metre (`QUAD_PA_PER_M`). The `*_SEQ` registers are counters (new sample or new pilot command), not time.

## How the modules are called

`hub.c` wakes up for every accelerometer sample, every 2 ms (`dt`). While disarmed it calls `fusion_calibrate_acc` for each sample and `fusion_calibrate_baro` for each new barometer sample. On ARM it calls `fusion_finish_calibration`, `health_begin_flight` and `control_begin_flight` once. After that, every 2 ms:

1. `fusion_predict`, then `fusion_update_baro` and `fusion_update_range` when they have a new sample;
2. `health_step`; on `new_fault` it calls `fusion_set_baro_enabled(…, 0)`;
3. `control_step`; it writes `MODE` when `mode_changed` is set, then the pulse to all four motors, then `LOOP`.

Once per second it prints `fc t=<ms> z=<cm> vz=<cm/s> mode=<n>` on the UART. The report draws that estimate next to the true altitude.

## Your module

**Only `src/fusion.c`, `src/control.c` and `src/health.c` are taken from your files.** `CMakeLists.txt`, `prj.conf`, `hub.c`, `motors.c` and the headers are the grader's own copies. Keep your state in the struct the header defines, or in `static` variables that the init function resets.

### `firmware/src/health.c`

- `health_init` clears the state.
- `health_begin_flight` starts a flight; `baro_seq` is the counter at ARM.
- `health_step` is called every 2 ms while armed. Inputs: `in_failsafe` (1 once the controller is in FAILSAFE_LAND), `baro_seq`, `baro_p`, `baro_alt` (the altitude in m that the pressure `baro_p` stands for), estimated altitude `z_est` (m) and vertical speed `vz_est` (m/s), `dt` (s). Fill every field of `out` on every call.

What `health_step` must do:

- **New sample.** `new_baro_sample` is 1 on the step `baro_seq` has changed.
- **Stuck barometer.** The value repeats while `BARO_SEQ` keeps counting. A, A, A, A is harmless, A, A, A, A, A is a fault: when a value has come `HEALTH_STUCK_SAMPLES` (4) more times after it was first read, the barometer is faulty.
- **Missing barometer.** `BARO_SEQ` has not changed for more than `HEALTH_MISSING_TIMEOUT_S` (0.50 s).
- **Jumped barometer.** The samples keep coming and keep changing, but all of them are 1.25 to 1.75 m off, up or down. Find it within 0.50 s of the jump, and never see one where there is none. A single sample says little: its noise has a standard deviation of 0.34 m. `z_est` is the altitude to compare with; the barometer pulls it along, slowly, until you report the fault.
- **Fault flags.** `new_fault` is 1 only on the step the fault is found; `baro_fault` stays 1 for the rest of the flight, even if samples come again.
- **Descent command.** While there is a fault, `descent_vz` is the speed to come down with, negative, in m/s. `control.c` limits it to −0.8 to −0.2; the drone must come down at 0.2 to 0.8 m/s, touch the platform at 0.5 m/s at most and be there by 60 s. The real speed overshoots the command by about 0.1 m/s. From 6 m at 36 s, a steady 0.26 m/s only just arrives; from 2 m at 52 s it is the same. The command may depend on the altitude.
- **Touchdown.** Only while `in_failsafe` is 1: when `z_est` is at or below `HEALTH_TOUCHDOWN_Z_M` (−0.015 m), set `touchdown` and `disarm`. `touchdown` stays 1.

## The checks

16 checks, 30 points. The run passes when all of them pass. The checks on the flights use the log of the physics model, not what your firmware prints. "At most" and "within" include the limit.

Times in brackets in the table are windows of the flight, in seconds from the start. The *settled altitude* is the mean true altitude over the window named beside it (for example [7–8 s]). The *mean altitude error* is the mean of true altitude minus set point.

| Check | Points | Passes when |
|---|---:|---|
| `trusted-inputs` | 1 | Building and testing your modules has changed none of the grader's files. |
| `build` | 1 | The firmware builds with the grader's `CMakeLists.txt`, headers, `hub.c` and `motors.c`. |
| `native-tests` | 1 | Your modules pass the host suite (next section). |
| `run-completes` | 1 | All three simulated flights reach 60 s within 120 s of processor time each. |
| `arm-discipline` | 2 | Every pulse is 1000 µs before ARM and from 1.0 s after the landing on; no pulse rises by more than 100 µs in 10 ms. |
| `takeoff` | 2 | The altitude is within 1.5 m ±0.35 m at most 3.0 s after ARM and overshoots the settled altitude [7–8 s] by at most 0.30 m. |
| `step-response` | 3 | After the step at 8 s: 10 to 90 % of the way between the settled altitudes [7–8 s, 13–14 s] in at most 4.0 s, overshoot above the second at most 0.50 m, within 6.0 m ±0.35 m from 14 s at the latest. |
| `hold-accuracy` | 3 | In 5–8 s, 12–14 s and 22–26 s the altitude's RMS deviation from its own mean is at most 0.10 m, and the mean altitude error over the last second of each is within ±0.20 m. |
| `gust-rejection` | 2 | In 14–18 s the altitude deviates from the settled altitude [13–14 s] by at most 0.60 m; the mean altitude error in 18–20 s is within ±0.20 m. |
| `payload-drop` | 2 | In 20–22 s the altitude deviates from the settled altitude [18–20 s] by at most 0.40 m; the mean altitude error in 22–24 s is within ±0.20 m. |
| `anti-windup` | 3 | After the brownout, from 27.5 to 32 s, the altitude overshoots the settled altitude [31–32 s] by at most 0.50 m, and the mean altitude error in 31–32 s is within ±0.20 m. Judged on the missing flight; on the other two the drone may already be landing. |
| `rate-limits` | 1 | From ARM on the drone climbs at 2.5 m/s at most. Until the fault it sinks at 1.2 m/s at most, 26–28.5 s (the brownout and the second after it) excepted. |
| `baro-fault` | 2 | FAILSAFE_LAND is written at most 0.140 s after a stuck fault, 0.390 to 0.670 s after the last sample of a missing one, or at most 0.500 s after a jump, never before the fault, and between 0.5 and 1.5 s after it the drone sinks at 0.2 m/s or more on average. |
| `failsafe-landing` | 3 | The drone lands by 60 s. From 0.5 s after FAILSAFE_LAND until 0.2 s before the landing it sinks at 0.2 to 0.8 m/s; it touches down at 0.5 m/s at most and bounces by at most 0.1 m. |
| `loop-timing` | 2 | From ARM to the landing at least 99 % of the accelerometer samples get a motor command (a pulse above 1000 µs) before the next sample (code that never returns fails here), and the median time from a sample to its `LOOP` write is at most 300 µs. |
| `actuator-smoothness` | 1 | The *total variation* of the throttle, the sum of all its changes from one millisecond to the next, is at most 3.5 over 5–8 s, 12–14 s and 22–26 s together. |

The 120 s are emulator processor time; the reference needs up to 37 s a flight. A flight that uses them up fails when your firmware used them up: less than a quarter of the 60 s was done, the processor was awake for more than half of the time, or the flight got stuck late in a loop that never sleeps, for example one of resets. Otherwise the lab repeats the run and nobody is blamed. A reset of the chip restarts your firmware from flash and keeps its RAM; the flight goes on. A step that never returns does not end the run: the flight goes on without it and fails `loop-timing` and the flight checks. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## The host suite

Before anything flies, your modules are compiled for the PC and called directly. A red line shows what was measured and the limit. **While the build or the host suite is red, nothing flies**, and the flight checks are listed as not run. Some inputs are different in every run.

For `health.c`: three and four repeats of a value, a 0.46 s gap and a lost barometer (the fault comes 0.50 to 0.60 s after the last sample), a jump of 1.5 m up and one down (the fault comes within 0.50 s), no fault in 60 s of a healthy noisy barometer and none in 20 s of a slow one that gives every value four times, the flags' values on every step, `descent_vz` from −0.8 to −0.2 m/s during a fault, and touchdown at −0.016 m but not at 0.05 m or outside the failsafe.

## How to work

1. Look at the sample suite: `cd /workspace/firmware/tests && make && ./test_sample`. It has 28 checks, takes seconds, and prints `PASS` or `FAIL` with the measured number and the limit on each line. It is yours to change and is not graded. Its cases include a noisy 1.5 m barometer jump up and down, and the slow barometer with its 0.46 s pause.
2. Write the new-sample logic first, then the stuck and the missing detector, then the flags, then the descent command and the touchdown, and the jump detector last.
3. Press **Run** in the IDE. The report has a line per check with measured values and limits, the true altitude, your estimate, the throttle and the mode changes.
4. The report shows a seed. `QUAD_SEED=<seed> bash /workspace/scripts/entrypoint.sh` in the run image repeats the same three flights; without it every run draws new ones.

## Words

| Term | Meaning |
|---|---|
| Bias | A constant error of the accelerometer, different on each flight |
| Brownout | The battery voltage breaks down for a moment and the motors lose most of their thrust |
| Downdraft | Air that moves down and takes the drone with it |
| Failsafe | What the drone does when a sensor has failed: here, a slow descent and a landing |
| Integral, integrator | The running sum of an error, used to remove an error that stays |
| RMS | Root mean square: the square root of the mean of the squares |
| Saturation | The throttle is at 0 or 1 and cannot follow the controller any further |
| Windup | An integral that kept growing during saturation and must first be undone afterwards |
| Anti-windup | Keeping the integral from growing while the throttle is saturated |
| Feed-forward | A fixed throttle near hover, added so that the integral only has to find the rest |
| Cascade | Two loops in a row: the outer sets a speed, the inner the throttle |
| RC | The pilot's radio control: arm switch and altitude set point (`RC_*`) |
| Total variation | The sum of the throttle's absolute changes each millisecond |
| Process noise | How much the filter expects acceleration and the estimate to change between samples |
| Kalman gain | How much of a new measurement the filter applies to the estimate |
| Set point | The altitude the pilot asks for |
