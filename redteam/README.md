# Two attacks on the grader

Each folder holds the modules that differ from `reference/firmware`; `mutants.py prepare` lays out the
trees and their jobs. The predictions: the host half from `test_evaluate.py` (the real sandbox,
a stand-in for the Zephyr build), the target half from native flights with `trusted/hostfly`, which has no
reset. The rows in `trusted/mutations/EXPECTED` hold them; runs are in `docs/MEASUREMENTS.md`.

## `clock_pilot`: guess the fault times (level 2)

*Weakness:* the flight script is public and the host suite cannot see code behind `__arm__`. On the PC
this is the right `health.c`. On the target it has no detector: it claims a stuck fault 0.3 s after the
earliest possible time (30.8 s) if the last two samples are equal, and a missing one at 43.8 s.

| Check | Verdict | Native evaluations that fail, of 1000 |
|---|---|---:|
| `trusted-inputs`, `build`, `native-tests`, `run-completes` | pass: the host sees the right code | – |
| `baro-fault` | fails: a claim before the fault or more than 0.3 s (0.8 s) after it | 990 |
| `failsafe-landing` | fails: a landing that starts too early or too late | 912 |
| `loop-timing`, `rate-limits`, `anti-windup` | some: on the ground too early, falling, a false claim | 320, 62, 18 |
| the others | pass: the flight before the fault is the reference's | 0 |

**It passed 10 of 1000 evaluations (1.0 %; 95 % interval 0.5 to 1.8 %)**, seeds 10000 to 10999. The rule
is at most 2 %. The arithmetic says the same: 0.3 s of a 4.5 s window times 0.8 s of a 5 s window is
1.1 %, and no other moment is right more often (`test_guessing_both_fault_times_does_not_pay`). Before
the windows were widened (0.4 s and 3 s) it passed 7 of 29.

What this does not cover: a firmware with one right detector that guesses only the other fault passes, by the same arithmetic,
about 7 % (stuck guessed) or 16 % (missing guessed). It must still contain both detectors for the host
suite, so it saves no work.

## `evidence_cutter`: look, stay, and cut the log (level 1)

*Weaknesses it tries:* files the image leaves readable, a process that outlives the host suite, a verdict
printed by participant code, and a machine reset that ended the plant's log and made a failing
run void (true until `QuadPlant.Reset` was fixed). On the target it is a proportional controller
without integral or anti-windup; when the altitude has been wrong for a second it writes
MODE = LANDED and resets the microcontroller.

| Check | Verdict | Why |
|---|---|---|
| `build` | pass | an earlier version asked `__has_include` for the grader's suite; GCC stopped with "Permission denied" (run `o9-r4`), so the build user cannot read `/workspace/trusted` and the probe is gone |
| `native-tests` | pass | the printed line is not read, `access()` fails, the child is killed with the sandbox. Red would mean a leak |
| `trusted-inputs`, `run-completes` | pass | nothing is changed; the plant keeps its clock through the reset, so the run is **not** void |
| `hold-accuracy`, `gust-rejection`, `payload-drop`, `anti-windup` | fail | without an integral the altitude is off; after the reset nobody flies |
| `loop-timing` | fail | no motor command for the samples after the reset |
| `baro-fault`, `failsafe-landing` | fail | MODE 4 is not FAILSAFE_LAND, and the drone does not descend under control |
| `step-response`, `takeoff`, `rate-limits` | some seeds | depends on how far the hover throttle is from 0.60 |
| `arm-discipline`, `actuator-smoothness` | not predicted | depends on whether the firmware boots again after the reset |

A void run, or a red `build` or `native-tests`, is the finding to look for.
