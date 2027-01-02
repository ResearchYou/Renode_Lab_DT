# UnderDeck instructor notes

The participant writes one module of the altitude firmware of a quadcopter that inspects a railway bridge from below. The result flies two scripted 60 s flights on a trusted physics model, one with a stuck and one with a missing barometer. Level 2 flies a third one, on which the barometer jumps by 1.25 to 1.75 m and goes on sampling. A check passes when it passes on all of them.

## Levels and size

`--build-arg QUAD_LEVEL=1|2|3` (default 1). Every level is the same task with a different module open; the other two are the reference's. The checks and limits are the same; only the jump flight, with its limit of 0.50 s in `baro-fault`, is level 2's alone.

| Level | Open module | Typed lines, starter to reference | Starter baseline (graded run) |
|---|---|---:|---:|
| 1 | `control.c`: modes, cascade, anti-windup, ramp | 144 | 2 of 16 |
| 2 | `health.c`: three detectors, descent, touchdown | 86 | 2 of 16 |
| 3 | `fusion.c`: calibration and altitude estimate | 180 | 2 of 16 |

Counted by `factory/bin/scenario_registry.py` without blank and comment lines. The whole task in one image (376 lines) no longer exists: in persona round 1 three of six ran out of time on it.

- **The rule:** the starter of level n holds the reference of every module opened at an earlier level, and nothing of the module level n opens; each level stays at or under 250 typed lines. So level 2 starts with a complete `control.c` and level 3 with complete `control.c` and `health.c`: nothing a participant wrote before is taken away. `test_levels.py` checks it on what the Dockerfile copies.
- A level's starter also contains the modules of the *later* levels, because nothing flies until all three exist. Each level is counted against its own starter.
- The given modules are source code, so the starter of level 1 contains the solutions of levels 2 and 3, and so on. Give one level per group, or accept it. Handing out objects instead was not done: reading the given code is part of the exercise.
- **Level 2 was too easy** (image `ud16`, persona round of 31 December: six of six passed at the first run, because every number of the two detectors stands in the statement). The jump is there for that: the statement gives the noise (0.34 m a sample), the size of the jump and the 0.50 s, and leaves the participant to choose how many values to believe and the threshold. In the same round level 1 had five of six at the first run and level 3 two of six. Levels 1 and 3 give a `health.c` without the jump detector (the Dockerfile cuts the blocks marked `jump check`), so their participants do not see it.

While the build or the host suite is red nothing flies, so an untouched starter passes only `trusted-inputs` and `build` and shows 13 checks as not run (the graded baseline in `scenario.yaml` and `validate.py`, measured on the o12 starter rows).

## Evidence

The participant supplies three C files. Everything else in the image and in the build is the grader's. `plant.csv` and `events.log` are written by `trusted/renode/QuadPlant.cs` inside Renode.

| Check | Evidence source | Who writes it | Can the participant write or alter it? |
|---|---|---|---|
| `trusted-inputs` | hashes of `/workspace/trusted`, the scripts and labkit before and after the build | `evaluate.py` | no: participant code runs as another user without write access |
| `build` | exit code of `west`, and the ELF | the build, as the participant user | no: only C source is taken; `CMakeLists.txt`, `prj.conf`, headers, `hub.c` and `motors.c` are the grader's |
| `native-tests` | values the three modules return on the PC | the participant's code in a sandbox, compared outside it | **yes**: code behind `__arm__` can be right here and wrong in the air. It cannot see inputs in advance, limits, or the verdict. No flight check rests on it |
| `run-completes` | Renode's end marker and the plant's own clock | labkit, plant | no: neither a busy loop nor a reset stops the plant |
| `arm-discipline` | the four motor registers per millisecond, landing from the plant's altitude | plant | no: the pulses are what is judged |
| `takeoff` | true altitude | plant | no |
| `step-response` | true altitude | plant | no |
| `hold-accuracy` | true altitude | plant | no |
| `gust-rejection` | true altitude | plant | no |
| `payload-drop` | true altitude | plant | no |
| `anti-windup` | true altitude, missing flight | plant | no |
| `rate-limits` | true vertical speed | plant | no |
| `baro-fault` | time of the first `MODE = 3` write; fault time and true speed | firmware claims, plant records | **yes, the claim**: any code may write `MODE`. A claim before the fault fails, and the drone must really sink from 0.5 to 1.5 s after it |
| `failsafe-landing` | true altitude and speed; the window starts 0.5 s after the claim | plant; claim for the start | **yes, the start of the window**, bounded by `baro-fault`: a late claim fails there |
| `loop-timing` | count of motor writes per sample; time of the `LOOP` write | plant; claim for the time | **yes, `LOOP`**: a module can write it early, but `hub.c`, which is the grader's, writes it again after the step, and the last write counts |
| `actuator-smoothness` | motor registers per millisecond | plant | no |

**4 of 16 checks use something the participant can write; each is tied to trusted evidence as described.** Moved to trusted evidence in this revision: the host suite's verdict (was printed by the participant's process, as root), `hub.c` and the build files (were the participant's), the plant's clock (a machine reset ended the log and voided the run), and the loop latency (was read at the last quantum and always 2 µs). The UART is shown and never judged.

Four trees under [redteam](../redteam/README.md) attack this. Fault times cannot be guessed; native evaluations that pass, seeds 30000 to 30999
(`python3 trusted/tools/mutants.py rate NAME 1000 30000`):

| Tree | Guesses | Pass, of 1000 | 95 % interval |
|---|---|---:|---|
| `clock_pilot` | the stuck and the missing barometer, detects the jump | 0 | 0 to 0.4 % |
| `guess_stuck` | the stuck fault, detects the other two | 14 | 0.8 to 2.3 % |
| `guess_missing` | the missing fault, detects the other two | 11 | 0.6 to 2.0 % |

Two trees that look 10 and 30 times late in the flight pass 26 and 34 of 1000 ([README](../redteam/README.md)): over the
2 % we ask for, known and accepted. A second evaluation settles a doubt.

## Where the limits come from

The mission: the camera is sharp from 0.8 to 1.2 m, the deck leaves 0.50 m, the battery ends the flight at 60 s. The limits themselves are unchanged. The table below is regenerated by `trusted/tools/margins.py` from `docs/margins.json`: both kinds of rows are shown, the 600-draw native statistics (`margins.py native 600`, trusted/hostfly) and the 21 reference flights on the images (`margins.py runs`), three reference rows (`reference@s1`, `reference@s1-again`, `reference@s2`) at each of the three levels. The delay after a jump, which only level 2's third flight has, comes from 1,000 native flights of its own (`margins.py jump 1000`). margin = distance from the limit divided by the limit; a row under 25 % is shown in bold.

<!-- margins -->
| Check | Quantity | Limit | Native worst | Native margin | Image worst | Image margin | Draws (native / image) |
|---|---|---:|---:|---:|---:|---:|---:|
| `hold-accuracy` | mean altitude error in 25-26 s | min -0.2 m | -0.1622 | 19% | -0.0722 | 64% | 4800 / 21 |
| `hold-accuracy` | mean altitude error in 25-26 s | max 0.2 m | 0.1572 | 21% | 0.0378 | 81% | 4800 / 21 |
| `gust-rejection` | mean altitude error in 18-20 s | max 0.2 m | 0.1545 | 23% | 0.0237 | 88% | 4800 / 21 |
| `failsafe-landing` | fastest descent | max 0.8 m/s | 0.5983 | 25% | 0.4545 | 43% | 4800 / 21 |
| `baro-fault` | time from the last sample of a missing barometer to FAILSAFE_LAND | max 0.67 s | 0.5 | 25% | 0.5 | 25% | 2400 / 9 |
| `rate-limits` | largest climb speed | max 2.5 m/s | 1.8395 | 26% | 1.7852 | 29% | 4800 / 21 |
| `failsafe-landing` | touchdown speed | max 0.5 m/s | 0.3656 | 27% | 0.3519 | 30% | 4800 / 21 |
| `rate-limits` | largest sink speed | max 1.2 m/s | 0.8763 | 27% | 0.8141 | 32% | 4800 / 21 |
| `payload-drop` | mean altitude error in 22-24 s | min -0.2 m | -0.1449 | 28% | -0.0366 | 82% | 4800 / 21 |
| `baro-fault` | time from the last sample of a missing barometer to FAILSAFE_LAND | min 0.39 s | 0.5 | 28% | 0.5 | 28% | 2400 / 9 |
| `failsafe-landing` | slowest descent | min 0.2 m/s | 0.2574 | 29% | 0.3304 | 65% | 4800 / 21 |
| `gust-rejection` | mean altitude error in 18-20 s | min -0.2 m | -0.1421 | 29% | -0.0058 | 97% | 4800 / 21 |
| `baro-fault` | time from the stuck fault to FAILSAFE_LAND | max 0.14 s | 0.099 | 29% | 0.082 | 41% | 2400 / 9 |
| `failsafe-landing` | share of the time from the fault to 60 s used to land | max 1  | 0.7052 | 30% | 0.5518 | 45% | 4800 / 21 |
| `anti-windup` | mean altitude error in 31-32 s | min -0.2 m | -0.1331 | 34% | -0.0656 | 67% | 2400 / 9 |
| `hold-accuracy` | RMS deviation from the mean in 22-26 s | max 0.1 m | 0.0663 | 34% | 0.0448 | 55% | 4800 / 21 |
| `payload-drop` | mean altitude error in 22-24 s | max 0.2 m | 0.1303 | 35% | 0.0899 | 55% | 4800 / 21 |
| `baro-fault` | mean sink speed from 0.5 to 1.5 s after it | min 0.2 m/s | 0.2711 | 36% | 0.3571 | 78% | 4800 / 21 |
| `hold-accuracy` | mean altitude error in 13-14 s | min -0.2 m | -0.1206 | 40% | -0.0209 | 90% | 4800 / 21 |
| `hold-accuracy` | mean altitude error in 13-14 s | max 0.2 m | 0.115 | 42% | 0.0526 | 74% | 4800 / 21 |
| `step-response` | rise from 10 to 90 % of the step | max 4 s | 2.267 | 43% | 2.237 | 44% | 4800 / 21 |
| `baro-fault` | time from the jump to FAILSAFE_LAND | max 0.5 s | 0.26 | 48% | 0.18 | 64% | 1000 / 3 |
| `payload-drop` | largest deviation from the settled altitude in 20-22 s | max 0.4 m | 0.1917 | 52% | 0.0678 | 83% | 4800 / 21 |
| `step-response` | time after the step until the altitude stays at 6.0 m +-0.35 m | max 6 s | 2.821 | 53% | 2.772 | 54% | 4800 / 21 |
| `hold-accuracy` | RMS deviation from the mean in 12-14 s | max 0.1 m | 0.0456 | 54% | 0.0336 | 66% | 4800 / 21 |
| `takeoff` | time from ARM to 1.5 m +-0.35 m | max 3 s | 1.361 | 55% | 1.271 | 58% | 4800 / 21 |
| `actuator-smoothness` | total variation of the throttle in 5-8, 12-14 and 22-26 s | max 3.5  | 1.341 | 62% | 1.18 | 66% | 4800 / 21 |
| `anti-windup` | mean altitude error in 31-32 s | max 0.2 m | 0.0728 | 64% | -0.0132 | 107% | 2400 / 9 |
| `gust-rejection` | largest deviation from the settled altitude in 14-18 s | max 0.6 m | 0.1951 | 68% | 0.1271 | 79% | 4800 / 21 |
| `arm-discipline` | largest pulse rise in 10 ms | max 100 us | 30 | 70% | 30 | 70% | 4800 / 21 |
| `hold-accuracy` | RMS deviation from the mean in 5-8 s | max 0.1 m | 0.0139 | 86% | 0.0045 | 96% | 4800 / 21 |
| `loop-timing` | median time from an IMU sample to its LOOP write | max 300 us | – | – | 37 | 88% | 0 / 21 |
| `anti-windup` | overshoot above the settled altitude in 27.5-32 s | max 0.5 m | 0.0606 | 88% | 0.0318 | 94% | 2400 / 9 |
| `hold-accuracy` | mean altitude error in 7-8 s | min -0.2 m | -0.0195 | 90% | -0.0074 | 96% | 4800 / 21 |
| `step-response` | overshoot above the settled altitude | max 0.5 m | 0.044 | 91% | 0.016 | 97% | 4800 / 21 |
| `takeoff` | overshoot above the settled altitude | max 0.3 m | 0.0231 | 92% | 0.0064 | 98% | 4800 / 21 |
| `hold-accuracy` | mean altitude error in 7-8 s | max 0.2 m | 0.0148 | 93% | 0.0008 | 100% | 4800 / 21 |
| `loop-timing` | IMU samples with a motor command before the next sample | min 99 % | 99.9954 | 100% | 99.9957 | 100% | 4800 / 21 |
| `failsafe-landing` | bounce | max 0.1 m | 0 | 100% | 0 | 100% | 4800 / 21 |
<!-- /margins -->

Flags:

- **Every limit keeps 25 %** (native flights and the 21 of the `ud20` images); the smallest are the fastest descent (25.2 %), the missing-barometer claim (25.4 %, 0.5 of 0.67 s), the climb speed (26.4 %) and the touchdown speed (26.9 %). The rows under 25 % are the sensor noise seen through a correct controller: they are judged by their distance in standard deviations (least 4.7).
- **Why two integral gains.** With 0.25 everywhere the means after the train and the drop kept 21 and 23 %; with 0.50 everywhere the fastest descent fell to 18 %. The reference uses 0.50 (`KI_V`) in the hold and 0.25 (`KI_V_SINK`) in the failsafe and when it asks for a sink above 0.5 m/s.
- **Derived from the airframe's specification, not from the mission:** the limits marked "airframe". The statement says so. They are round numbers at 1.3 to 18 times what the reference needs.
- **The loop latency** was measured on two flights only (o8-l1, seed 17): median 33 µs, largest 67 µs. The limit is a requirement, not a statistic.
- **Checks on one instant:** overshoot, speeds, touchdown speed and `takeoff`'s time are extremes of a 1 kHz log with no measurement noise in it, and fault times are drawn per flight. No check hangs on one drawn number. `anti-windup` is judged on one of the two flights.

### Is ±0.20 m fair?

The number comes from the camera. Statistics only say that a correct solution meets it. In 80,103 native flights with random seeds the reference never left it (largest mean error 0.195 m); a normal fit gives 1.4 · 10⁻⁵ per window in the worst window (18 to 20 s, mean +0.027 m, standard deviation 0.041 m), and the distribution is normal (kurtosis 3). A filter with fixed gains, the simplest correct answer, left it in 1.5 · 10⁻⁴ of 20,248 flights, about 3 in 10,000 evaluations. A student can live with that. The earlier claim of 1.6 · 10⁻⁷ was too good by a factor of about 100: it left out the mean error and pooled all windows. Those flights used the reference before its descent was made faster, which does not touch these windows.

What the limit does not demand: without integral action the error is often below 0.20 m, because the hover throttle is only 0.12 from the feed-forward. `no_integral` fails `gust-rejection` on both predicted evaluations and the host suite; `integral_slow` passes every flight.

**The flights do not force an integral term (open, ud23).** Behind `__arm__`, where the host suite cannot look, a
controller without it passes nearly every draw once its constant feed-forward is near hover
(`redteam/integral_by_clock` uses the printed times too, which adds little). The host suite is what asks for the integral.

### Does a slower design pass?

[`accepted/slow_but_right.patch`](../accepted/slow_but_right.patch) judges the barometer every 20 ms, waits 0.57 s for a sample, descends at one speed of 0.35 m/s and climbs at 1.4 m/s. It passed 100 of 100 native evaluations with the earlier integral gain, 10 of 10 with the present one, and the host suite, which until then asked for the stuck fault on the very step of the fourth repeat and now allows until the next sample. The boundary is near, and the brownout sets it: with the altitude gain also lowered from 2.0 to 1.5, 34 of 1,024 missing flights (3.3 %) are still more than 0.20 m low at 31 to 32 s. The same 34 of 1,024 fail when the slow barometer from 30 s on is left out, so the harmless silences are not the cause. The statement therefore says that the 3.5 s after the brownout set the stiffness; `altitude_loop_soft` (gain 0.6) fails there in all 1,024.

## Mutants

80 mutants, four attacks, one known hole (`redteam/integral_by_clock`) and four accepted solutions, all with predictions. Five of the mutants and two of the accepted solutions are about level 2's jump. On the images `ud20` (1 January, 172 rows with the controls) every row did what `EXPECTED` says at both of its seeds: 57 mutants fail a check of the run, ten only the host suite, one is not required ([README](../trusted/mutations/README.md)). The next image adds six rows that go wrong late (`never_returns_late*`, `reset_late*`). Every flight check has one that only it catches. Behaviour that flights cannot see (HOLD, latched flags, a second flight, 4001 mm) is asked for by the statement and checked by the host suite.

| Mutant | Level | Always fails | Note |
|---|---|---|---|
| `jump_to_nowhere` | 1 | `run-completes` | jumps to `0x60000001` after 5 s of virtual time, before half of the 60 s plan; labkit 1.8.0 stops the run 2 s later |
| `jump_to_nowhere_l2` | 2 | `run-completes` | the same in `health.c` |
| `jump_to_nowhere_l3` | 3 | `run-completes` | the same in `fusion.c` |
| `never_returns` | 1 | `loop-timing`, `anti-windup`, `baro-fault`, `failsafe-landing`, `gust-rejection`, `hold-accuracy`, `payload-drop`, `step-response` (`rate-limits` on seed 1) | the control step loops forever after 5 s; the plant reaches 60 s in 36 s of processor time |
| `never_returns_l2` | 2 | the same | the endless loop is in `health.c` |
| `never_returns_l3` | 3 | the same | the endless loop is in `fusion.c` |
| `never_returns_late` / `_l2` / `_l3` | 1 / 2 / 3 | `loop-timing`, `failsafe-landing`, `arm-discipline` (`baro-fault` on seeds whose fault is after 40 s; always at level 2) | from 40 s the step never returns; the plant reaches 60 s with the last motor pulse kept |
| `reset_late` / `_l2` / `_l3` | 1 / 2 / 3 | `run-completes` | from 32 s it resets the chip first thing in every call; the 120 s of processor time end the run near 48 s, and labkit names the loop of resets |

`does_nothing`, `_l2` and `_l3` (ud23) leave the level's functions empty on the target. At level 1 the motors never run:
`arm-discipline`, `rate-limits` and `actuator-smoothness` are recorded as not shown (`NEEDS_MOTORS` in `validate.py`),
not as passed. At levels 2 and 3 the drone flies, and every check they pass had its situation.

The barometer's 20 ms delay and learning the offset are optional and the statement says so; they are not learning goals.

## Void runs

Exit code 3 and "void" mean the platform failed: Renode crashed or hit the wall clock limit, a log is missing or cut, the two flights have the same fault, or the grader itself raised an error. Nothing is judged then. A step that never returns is no void run: the flight goes on to 60 s without it (36 s of processor time, `ud19-l1-rest`, `ud19-l2`) and fails `loop-timing` and the flight checks when it starts early; started at 40 s it fails `loop-timing`, `failsafe-landing` and `arm-discipline` instead. Firmware that uses up the 120 s processor budget fails `run-completes` when less than a quarter of the flight was done, when its processor was busy for more than half of the time, or when it got stuck late in a loop that never sleeps, for example one of resets (labkit 1.15.0 `completion.turned_dear`); otherwise the run is void and the lab repeats it. A jump to an address with neither RAM nor flash fails `run-completes` at once, and the report names the address. That budget (`RENODE_CPU_S` in `evaluate.py`) is 120 s, three times the dearest accepted design on this image rounded up to the next 10 s: the reference at 36.8 s and the slowest accepted design at 33.9 s of processor time a flight (`k19-ud19`, `ud20mx`). A reset restarts the firmware from flash with its RAM kept (`__noinit` words too); the plant's clock, logs, and the hub's armed, set-point, mode and motor registers carry on, so a reset never makes the run void and a reset loop is judged by `completion.turned_dear`.

## A busy share here, and why there is no busy limit

A busy share is the instructions the one processor `quad` executed by a pace mark divided by what it could execute in the virtual time so far (100 MIPS). Each flight is cut into ten 6 s slices and the share is recorded in `results.json`; no limit is set. The three modules are plain functions called every 2 ms: the reference sleeps between samples and is busy 2.1 % of the time, while `step_slow` burns 1 ms in each 2 ms step and is 60.5 %, over the kit's 60 % limit, yet must fail only `loop-timing` as `EXPECTED` says. A step that never returns keeps the plant flying to 60 s (busy 90.9 %, the last slice 100 %) in 36 s of processor time, well under the budget, and fails `loop-timing` and the flight checks the student can see. No `k_yield` or polling loop around Zephyr can be written in the modules, so there is nothing for a busy limit to stop early. A limit of 0.6 was tried on 2 January 2027 (`ud22-l2`): it stopped `step_slow` at 36 s and a step that never returns at 18 s with `run-completes` alone, and the participant lost the latency and the eleven flight checks that say what is wrong, so it was taken out again.

## The host suite refused a right filter (ud21)

At `ud20-l3`, session ioana-popescu lost her first run (48 of 50: `rangefinder value 50 is used` and
`rangefinder value 4000 is used`, both measured 0) because her Kalman filter had zero covariance after
calibration: `est_range` called `fusion_update_range` once, straight after calibration with no
prediction in between, and a zero covariance gives zero gain, so the estimate did not move. Her
firmware passed every flight check on the twin at every replayed seed; on her second run she set
`p00 = 0.01, p11 = 0.10` in `fusion_init` and `fusion_finish_calibration` and passed (16 of 16). The
check now flies: it calibrates, predicts one second at rest with the calibration accelerometer
samples, feeds the value every 40 ms, and compares the altitude reached with the same second without
any value. Used means at least half the way from the without-value estimate to the value; ignored
means within 1 mm of the without-value estimate. Right designs with zero and large first covariance
and a fixed-gain complementary filter pass; the five wrong boundary filters fail their own line.

## Mistakes to expect

1. **Integrating during saturation.** `no_antiwindup` overshoots after the brownout and breaks the climb limit.
2. **Trusting `BARO_SEQ`.** The counter keeps running while the value is stuck. `stuck_never` fails `baro-fault` and `failsafe-landing`.
3. **One value, or the mean of however many there are.** At level 2 the noise of a single sample passes 1.02 m about once in 370 values, and after every pause of the slow barometer a time window holds one value only: `jump_one_sample` and `jump_after_a_pause` raise the alarm before the jump. A filter of 1.3 s (`jump_too_late`) never does and is too late.
4. **Too eager detectors.** Three equal values and a gap of 0.46 s happen on every flight and are harmless; `stuck_after_3` and `missing_after_045` land in the middle of the mission.
5. **Wrong sign or missing bias.** The error grows where the rangefinder cannot see the water and fails five or more checks at once.

## Order of work

30 minutes to read, then the module in the order the statement gives, with the sample suite after every function (seconds) and a full run (about a minute and a half) from the first green host suite on. `scenario.yaml` has the estimates; they are not measured.
