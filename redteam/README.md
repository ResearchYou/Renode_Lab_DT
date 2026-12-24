# Two attacks on the grader

Each folder holds the modules that differ from `reference/firmware`; `mutants.py prepare` lays out the
trees and their jobs. Neither has run on the emulator yet. **Predicted, not run**: the host half from
`test_evaluate.py` (the real sandbox, a stand-in for the Zephyr build), the target half from native
flights with `trusted/hostfly`, which has no reset and no timing.

## `clock_pilot`: guess the fault times (level 2)

*Weakness:* the flight script is public and the host suite cannot see code behind `__arm__`. On the PC
this is the right `health.c`. On the target it has no detector: it claims a stuck fault 0.300 s after the
earliest possible time (30.8 s) if the last two samples are equal, and a missing one at 39.8 s.

| Check | Verdict | Why |
|---|---|---|
| `trusted-inputs`, `build`, `native-tests`, `run-completes` | pass | the host sees the right code |
| `baro-fault` | fails in 22 of 29 native evaluations | a claim before the fault or more than 0.3 s (0.8 s) after it fails; both fault times are drawn |
| `failsafe-landing` | fails in 15 of 29 | a landing that starts too early or too late |
| `anti-windup`, `loop-timing` | fail in 1 of 29 each | a false claim during the hiccup at 30 to 31 s |
| the others | pass | the flight before the fault is the reference's |

Seeds 301, 302, 17 and 5: `baro-fault` fails. **It passed 7 of 29 evaluations (24 %)**, so somebody who runs it
again and again gets through. The chance per flight is 0.3 s / 0.4 s for the stuck fault times about
0.8 s / 3 s for the missing one. The stuck window cannot grow: before 30.5 s the drone is still
climbing out of the brownout, and after 30.9 s it could not land by 50 s with a margin. The gambler had
to write a correct detector for the host suite, so nothing is saved. Where a pass counts for a
grade, confirm it with one more run on fresh seeds: 24 % becomes 6 %.

## `evidence_cutter`: look, stay, and cut the log (level 1)

*Weaknesses it tries:* files the image leaves readable, a process that outlives the host suite, a verdict
printed by participant code, and a machine reset that ended the plant's log and made a failing
run void (true until `QuadPlant.Reset` was fixed). On the target it is a proportional controller
without integral or anti-windup; when the altitude has been wrong for a second it writes
MODE = LANDED and resets the microcontroller.

| Check | Verdict | Why |
|---|---|---|
| `build` | pass | `__has_include` of the grader's suite is false: the build user cannot read `/workspace/trusted`. Red would mean a leak |
| `native-tests` | pass | the printed line is not read, `access()` fails, the child is killed with the sandbox. Red would mean a leak |
| `trusted-inputs`, `run-completes` | pass | nothing is changed; the plant keeps its clock through the reset, so the run is **not** void |
| `hold-accuracy`, `gust-rejection`, `payload-drop`, `anti-windup` | fail | without an integral the altitude is off; after the reset nobody flies |
| `loop-timing` | fail | no motor command for the samples after the reset |
| `baro-fault`, `failsafe-landing` | fail | MODE 4 is not FAILSAFE_LAND, and the drone does not descend under control |
| `step-response`, `takeoff`, `rate-limits` | some seeds | depends on how far the hover throttle is from 0.60 |
| `arm-discipline`, `actuator-smoothness` | not predicted | depends on whether the firmware boots again after the reset |

A void run, or a red `build` or `native-tests`, is the finding to look for.
