# UnderDeck instructor notes

The participant writes one module of the altitude firmware of a quadcopter that inspects a railway bridge from below. The result flies two scripted 60 s flights on a trusted physics model, one with a stuck and one with a missing barometer. A check passes when it passes on both.

## Levels and size

`--build-arg QUAD_LEVEL=1|2|3` (default 1). Every level is the same task with a different module open; the other two are the reference's. The checks and limits are the same.

| Level | Open module | Typed lines, starter to reference | Starter passes, when flown (predicted) |
|---|---|---:|---|
| 1 | `control.c`: modes, cascade, anti-windup, ramp | 137 | 6 of 16 |
| 2 | `health.c`: two detectors, descent, touchdown | 59 | 13 of 16 |
| 3 | `fusion.c`: calibration and altitude estimate | 180 | 6 of 16 |

Counted by `factory/bin/scenario_registry.py` without blank and comment lines. The whole task in one image (376 lines) no longer exists: in persona round 1 three of six ran out of time on it.

- **The rule:** the starter of level n holds the reference of every module opened at an earlier level, and nothing of the module level n opens; each level stays at or under 250 typed lines. So level 2 starts with a complete `control.c` and level 3 with complete `control.c` and `health.c`: nothing a participant wrote before is taken away. `test_levels.py` checks it on what the Dockerfile copies.
- A level's starter also contains the modules of the *later* levels, because nothing flies until all three exist. Each level is counted against its own starter.
- The given modules are source code, so the starter of level 1 contains the solutions of levels 2 and 3, and so on. Give one level per group, or accept it. Handing out objects instead was not done: reading the given code is part of the exercise.
- Level 2 is small. Expect it to be at the ceiling (everybody passes at once). Use it as a warm-up or for one hour. No persona has tried any of the three levels yet. If level 1 also proves too easy, open `control.c` and `health.c` together (196 lines), which needs only one more line in the Dockerfile's `case` and a statement block.

While the build or the host suite is red nothing flies, so an untouched starter shows 13 checks as not run.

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
| `clock_pilot` | both faults | 0 | 0 to 0.4 % |
| `guess_stuck` | the stuck fault, detects the other | 11 | 0.6 to 2.0 % |
| `guess_missing` | the missing fault, detects the other | 9 | 0.5 to 1.7 % |

## Where the limits come from

The mission: the camera is sharp from 0.8 to 1.2 m, the deck leaves 0.50 m, the battery ends the flight at 60 s. The worst value is the reference's in random evaluations flown natively ([margins.json](margins.json), `margins.py native 300`): 300 with the present schedule and, for the checks up to `payload-drop`, 300 more from before the last change, which touched nothing before 30 s; margin = distance from the limit divided by the limit. The last column is the same quantity in 120 evaluations on the emulator (seeds 1 to 60 and 2001 to 2060, image qd09-l1), flown before the fault times were drawn and the reference descended faster.

| Check | Limit | From | Worst | Margin | Emulator, old image |
|---|---|---|---:|---:|---:|
| `arm-discipline` | pulses exactly 1000 µs, off | motors off | met | exact | met |
| | rise ≤ 100 µs in 10 ms | airframe | 30 | 70 % | 30 |
| `takeoff` | within ±0.35 m in ≤ 3.0 s | ±0.20 m plus 0.15 m still moving; time: airframe | 1.44 s | 52 % | 1.42 |
| | overshoot ≤ 0.30 m | airframe | 0.011 | 96 % | 0.010 |
| `step-response` | rise ≤ 4.0 s | 6 s until the train, minus settling | 2.28 | 43 % | 2.26 |
| | settled ≤ 6.0 s | the train comes 6 s after the step | 2.84 | 53 % | 2.84 |
| | overshoot ≤ 0.50 m | 7.0 − 6.0 − 0.20 − 0.30 m to the steel | 0.046 | 91 % | 0.031 |
| `hold-accuracy` | mean ±0.20 m | focus depth | 0.144 | 28 % | 0.140 (30 %) |
| | RMS ≤ 0.10 m | half of the focus depth | 0.068 | 32 % | 0.053 |
| `gust-rejection` | mean ±0.20 m, 18 to 20 s | focus depth | 0.158 | **21 %** | 0.136 |
| | deviation ≤ 0.60 m | airframe | 0.20 | 66 % | 0.131 |
| `payload-drop` | mean ±0.20 m | focus depth | 0.155 | **23 %** | 0.146 (27 %) |
| | deviation ≤ 0.40 m | airframe | 0.17 | 58 % | 0.131 |
| `anti-windup` | overshoot ≤ 0.50 m | distance to the steel | 0.060 | 88 % | 0.031 |
| | mean ±0.20 m | focus depth | 0.137 | 31 % | 0.093 |
| `rate-limits` | climb ≤ 2.5 m/s | airframe | 1.74 | 30 % | 1.73 |
| | sink ≤ 1.2 m/s | airframe (below its own downwash) | 0.86 | 29 % | 0.905 (25 %) |
| `baro-fault` | stuck ≤ 0.140 s | 5 samples are 0.08 to 0.10 s; the rest is reserve | 0.099 | 29 % | 0.080 |
| | missing 0.390 to 0.670 s after the last sample | 0.50 s timeout, 25 % either way | 0.500 | 25 %, 28 % | – |
| | mean sink ≥ 0.2 m/s | the claim must be followed by the descent | 0.307 | 54 % | – |
| `failsafe-landing` | down by 60 s | battery reserve | 68 % of the time after the fault | 32 % | 48.0 s of 50 |
| | 0.2 to 0.8 m/s | airframe | 0.30, 0.55 | 48 %, 31 % | 0.28, 0.47 |
| | touchdown ≤ 0.5 m/s | landing gear | 0.372 | 26 % | 0.368 |
| | bounce ≤ 0.1 m | landing gear | 0 | 100 % | 0 |
| `loop-timing` | ≥ 99 % of samples served | one late command in 100 | 99.995 | 100 % of the 1 % | 99.995 |
| | median ≤ 300 µs | 15 % of the 2 ms period | 33 | 89 % | 33 (image o8-l1) |
| `actuator-smoothness` | variation ≤ 3.5 | motor wear | 1.32 | 62 % | 1.28 |

Flags:

- **Two margins are under 25 %:** the mean after the train (21 %) and after the drop (23 %), both the tail of the reference's altitude error. The latest 300 evaluations alone gave 28 % and 25 %; that is a luckier draw of the same firmware, not a better reference.
- **Why the integral gain is not higher.** `KI_V` 0.50 instead of 0.25 removes the mean error of 0.03 m and brings the two to 33 % and 31 %, but the fastest descent falls to 18 %, the sink speed to 24 % and the mean at 25 to 26 s to 23 % (300 evaluations). The gain that helps the hold overshoots in the descent.
- **The descent at 0.42 m/s stays:** 31 % for the fastest descent (24 % at 0.45 m/s), and the landing still keeps 32 %.
- **Derived from the airframe's specification, not from the mission:** the limits marked "airframe". The statement says so. They are round numbers at 1.3 to 18 times what the reference needs.
- **The loop latency** was measured on two flights only (o8-l1, seed 17): median 33 µs, largest 67 µs. The limit is a requirement, not a statistic.
- **Checks on one instant:** overshoot, speeds, touchdown speed and `takeoff`'s time are extremes of a 1 kHz log with no measurement noise in it, and fault times are drawn per flight. No check hangs on one drawn number. `anti-windup` is judged on one of the two flights.

### Is ±0.20 m fair?

The number comes from the camera. Statistics only say that a correct solution meets it. In 80,103 native flights with random seeds the reference never left it (largest mean error 0.195 m); a normal fit gives 1.4 · 10⁻⁵ per window in the worst window (18 to 20 s, mean +0.027 m, standard deviation 0.041 m), and the distribution is normal (kurtosis 3). A filter with fixed gains, the simplest correct answer, left it in 1.5 · 10⁻⁴ of 20,248 flights, about 3 in 10,000 evaluations. A student can live with that. The earlier claim of 1.6 · 10⁻⁷ was too good by a factor of about 100: it left out the mean error and pooled all windows. Those flights used the reference before its descent was made faster, which does not touch these windows.

What the limit does not demand: without integral action the error is often below 0.20 m, because the hover throttle is only 0.12 from the feed-forward. `no_integral` fails `gust-rejection` on both predicted evaluations and the host suite; `integral_slow` passes every flight.

### Does a slower design pass?

[`accepted/slow_but_right.patch`](../accepted/slow_but_right.patch) judges the barometer every 20 ms, waits 0.57 s for a sample, descends at one speed of 0.35 m/s and climbs at 1.4 m/s. It passes 100 of 100 native evaluations and the host suite, which until then asked for the stuck fault on the very step of the fourth repeat and now allows until the next sample. The boundary is near: with the altitude gain also lowered from 2.0 to 1.5 it failed 2 of 10, both on the same flight, because it was still 0.201 m low at 31 to 32 s, after the brownout.

## Mutants

56 mutants, four attacks and one accepted solution, all with predictions; the matrix has not run ([README](../trusted/mutations/README.md)). Every flight check has one that only it catches. Behaviour that flights cannot see (HOLD, latched flags, a second flight, 4001 mm) is asked for by the statement and checked by the host suite. The barometer's 20 ms delay and learning the offset are optional and the statement says so; they are not learning goals.

## Void runs

Exit code 3 and "void" mean the platform failed: Renode crashed or hit the wall clock limit, a log is missing or cut, the two flights have the same fault, or the grader itself raised an error. Nothing is judged then. A step that never returns is no void run: the flight goes on to 56 s without it (67 s of processor time, run `o10-busy`) and fails `loop-timing` and the flight checks. Should firmware ever use 300 s of processor time per flight, it fails `run-completes`. That budget (`RENODE_CPU_S` in `evaluate.py`) is three times what the reference needed when held back to real time, and five times what it needs now.

## Mistakes to expect

1. **Integrating during saturation.** `no_antiwindup` overshoots after the brownout and breaks the climb limit.
2. **Trusting `BARO_SEQ`.** The counter keeps running while the value is stuck. `stuck_never` fails `baro-fault` and `failsafe-landing`.
3. **Too eager detectors.** Three equal values and a gap of 0.46 s happen on every flight and are harmless; `stuck_after_3` and `missing_after_045` land in the middle of the mission.
4. **Wrong sign or missing bias.** The error grows where the rangefinder cannot see the water and fails five or more checks at once.

## Order of work

30 minutes to read, then the module in the order the statement gives, with the sample suite after every function (seconds) and a full run (about a minute and a half) from the first green host suite on. `scenario.yaml` has the estimates; they are not measured.
