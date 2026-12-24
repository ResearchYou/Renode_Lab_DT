# UnderDeck instructor notes

## What the scenario teaches

The participant writes the altitude firmware of a quadcopter that inspects a railway bridge from below. The acceptance test is two fixed 50-second flights on a trusted physics model with fresh random seeds: one with a stuck barometer and one with a missing barometer. Each flight runs calibration, takeoff, a step to 6 m, a downdraft, a payload drop, an ESC brownout, a step back to 2 m and the barometer fault that forces a failsafe landing; a check passes only if it passes in both flights.

The work covers the core skills of a flight controller:

- Sensor fusion: calibrating the accelerometer bias and barometer reference on the platform, blending an accelerometer, a delayed barometer and a downward rangefinder into altitude and vertical speed, learning and freezing the barometer ground offset near the water, and continuing on accelerometer and rangefinder when the barometer fails.
- A cascaded controller: an outer altitude loop that produces a vertical-speed set point, an inner vertical-speed loop that produces throttle, feed-forward, output saturation, integral action and anti-windup against the brownout and the changing hover throttle.
- Safety and arming discipline: the spin-up ramp, pulses at 1000 us before ARM and after disarm, climb and sink limits, a latched failsafe mode and a commanded descent inside the 0.2 to 0.8 m/s band.
- Fault handling: distinguishing a stuck barometer value from a missing sequence (which kind a run gets is drawn from the seed), latching the fault, detecting touchdown on the fused estimate and disarming.
- Reading evidence: the plant log, the report plots, the mode timeline and the UART estimate log.

## Two levels from one tree

`QUAD_LEVEL` is an image build argument. Level 2 (default) is the full task: the participant
writes `firmware/src/fusion.c`, `firmware/src/control.c` and `firmware/src/health.c` (from
starter to reference about 460 changed lines: fusion 218, control 163, health 79, plus
tests). Level 1 is the course lab: the image installs the complete reference `fusion.c`
and `health.c` as given modules (listed as "given, read them" in
`ide/problem/problem-l1.md`) and seeds only the stub `control.c` (about 160 changed lines,
under the 250-line course target). Both levels grade the same 14 checks; the starter's
four passing checks (`build`, `arm-discipline`, `rate-limits`, `actuator-smoothness`) are
the no-regression baseline at both levels. Mutants that live in the level-1 given files
are not applicable at level 1 and are recorded in `trusted/mutations/EXPECTED_L1`.

## Expected order of work and time

The header interfaces and `hub.c` are fixed; in level 2 the participant writes
`firmware/src/fusion.c` (TODO 1), `firmware/src/control.c` (TODO 2) and
`firmware/src/health.c` (TODO 3); in level 1 only `control.c`. The scenario is sized for a
2-hour lab. `scenario.yaml` estimates 180 minutes for a novice, 120 for an intermediate
participant and 75 for an expert. For an intermediate participant in level 2, a useful
split of the 120 minutes is:

| Step | Module | Topic | Time |
|---|---|---|---:|
| 1 | `firmware/src/fusion.c` | Calibration, prediction, delayed barometer, rangefinder, offset | 30 min |
| 2 | `firmware/src/control.c` | Modes, cascade, saturation, anti-windup, rate limits, slew limit | 45 min |
| 3 | `firmware/src/health.c` | Stuck and missing barometer, failsafe descent, touchdown and disarm | 25 min |
| 4 | all three | Sample suite, full runs, report plots and timeline | 20 min |

The measured order on seed 1234 is 4 of 14 checks (5 of 28 points) with the untouched starter, 4 of 14 after TODO 1 alone (fusion changes no flight check because the control stub keeps the motors at 1000 us), 10 of 14 after TODO 1 and TODO 2, and 14 of 14 with all three modules. Doing TODO 2 before TODO 1 leaves the estimate at zero, scores 3 of 14 and fails `rate-limits`. The sample suite takes seconds and the full run (two flights) takes a few minutes, so the participant should run the sample suite after each function and the full run after each module.

## Three mistakes to expect most often

1. **No anti-windup, or integrating during saturation.** The measured mutant `qd03-windup` (integrator not frozen while the output is saturated and bounded much too wide) fails `anti-windup` with `overshoot 0.641 m above the settled altitude at 29.188 s, limit 0.40 m`, also fails `rate-limits` with `climb 3.988 m/s at 27.968 s, limit 2.50 m/s`, and fails the trusted host suite (2 of 31 checks). The overshoot is large and visible in the altitude plot after the 27.5 s brownout end.
2. **A stuck detector that trusts `BARO_SEQ`, or no stuck detector at all.** The measured mutant `qd03-nostuck` (stuck condition disabled) fails `baro-fault` with `no MODE=FAILSAFE_LAND write after the stuck fault at 30.500 s, limit 0.300 s`, fails `failsafe-landing` with `the failsafe never starts (no MODE=FAILSAFE_LAND write)`, and fails the trusted host suite (3 of 31 checks). A detector based only on `BARO_SEQ` fails the same checks because the sequence keeps counting while the pressure value repeats.
3. **Fusion bias, reference or rangefinder errors.** Using the wrong sign for the accelerometer bias or skipping calibration leaves a slow altitude error or a drift in the quiet windows; ignoring the rangefinder loses the ground-reference correction when the barometer drifts low near the water and fails `failsafe-landing`. Ignoring the 20 ms barometer delay is optional: it changes the trace by about 2 cm at full climb rate and no check requires it (a hint). The trusted host suite checks the bias and reference estimates and the altitude RMS, and the flight shows the error in `hold-accuracy` and `gust-rejection`.

## Known limits

- The graded host suite compiles and runs the participant's three `.c` files in its own process with the trusted header copies, and the summary line is bound to a random nonce. A determined participant can still read data from the suite process. The host suite is a gate for honest mistakes, not a hostile-code sandbox; the flight checks, which read only the plant's log, are the ones that resist cheating. On failure, the report's `native-tests` detail shows the first three failed lines with the check name, measured value and limit (no source lines or test inputs).
- The flight checks read only `plant.csv` and `events.log`. The UART output is shown in the report for debugging and is never graded.
- Two flights are run per evaluation: the first seed is drawn after the build (or `QUAD_SEED=n`), the second is the next seed with the other barometer fault kind (normally `n+1`). Each flight varies noise, accelerometer bias, mounting pressure, gust strength, dropped payload, vehicle mass (±8 %), battery starting voltage, barometer fault kind, stuck-value offset and slow barometer drift. The report header and the first line of the run log print both seeds and `replay this evaluation with QUAD_SEED=<first seed>`, so a failure can be replayed; a firmware tuned to one seed or one fault kind does not generalise.
- The participant's `firmware/tests/` is editable and does not affect the hidden suite. The hidden suite reports failed check names with their measured value and limit (up to the first three lines).
- Host suite only / equivalent mutants: the TAKEOFF -> HOLD mode transition has no effect on the controller output or the plant, so the statement makes HOLD optional and only the host suite checks it (`no_hold_entered` is flight-equivalent); `failsafe_not_latched` and `int_not_reset_arm` are equivalent on every flight the lab can fly. The barometer-delay compensation is a hint (about 2 cm at full climb speed) with no check; comparing against current `z` passes every check (`baro_delay_ignored` is not required). A controller update every 2 ms sample is not separately checked: `step_every_second` holds the pulse and writes `LOOP` every sample, passes every flight check and is not required.
- Early stuck fault: the stuck barometer fails at 30.5 s during the 6 m hold above the 4 m rangefinder ceiling. Above 4 m the estimate runs on the accelerometer alone; over the ~6 s blind descent from 6 m to 4 m at 0.35 m/s the dead-reckoning altitude error is about 0.13 m (1 sigma, residual 0.0067 m/s^2 bias calibration error gives 0.11 m and 0.15 m/s^2 noise 0.05 m), so 0.5 m (4 sigma) is the honest accuracy limit for that segment and the checked requirement is the 0.2-0.8 m/s descent band and reaching below 4.0 m within 11.0 s of the claim. Keeping the barometer enabled after this fault (`baro_not_disabled`) drags the estimate toward the stuck value and fails `failsafe-landing` on every stuck flight.
- The plant has one vertical axis and a black-box attitude loop; the scenario does not test horizontal flight or attitude control.