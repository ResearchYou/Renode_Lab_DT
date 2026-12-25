# Four attacks on the grader

Each folder holds the modules that differ from `reference/firmware`; `mutants.py prepare` lays out the
trees and their jobs. The predictions: the host half from `test_evaluate.py` (the real sandbox,
a stand-in for the Zephyr build), the target half from native flights with `trusted/hostfly`, which has no
reset. The rows in `trusted/mutations/EXPECTED` hold them; runs are in `docs/MEASUREMENTS.md`.

## `clock_pilot`, `guess_stuck`, `guess_missing`: guess fault times (level 2)

*Weakness:* the flight script is public and the host suite cannot see code behind `__arm__`. On the PC each
is the right `health.c`. On the target `clock_pilot` has no detector; the other two have one right detector and
guess the other fault. Rule: such a tree passes fewer than 2 % of evaluations. Flown natively, seeds 30000 to 30999:

    python3 trusted/tools/mutants.py rate guess_missing 1000 30000

| Tree | Strategy | Pass, of 1000 | 95 % interval |
|---|---|---:|---|
| `clock_pilot` | claims each fault once by the clock, one look at the last two samples | 0 | 0 to 0.4 % |
| `guess_stuck` | five looks 0.06 s apart from 49 s: are the last four samples equal? | 11 | 0.6 to 2.0 % |
| | one look at 51.8 s: are the last two equal? | 5 | 0.2 to 1.2 % |
| `guess_missing` | one claim at 51.8 s, when a stuck fault would already have been detected | 9 | 0.5 to 1.7 % |

They fail `baro-fault`. What makes guessing useless: either fault may come during 20 s, the allowed times are 0.14 s
(stuck) and 0.39 to 0.67 s after the last sample (missing), and the slow barometer from 30 s to the fault shows
three repeats and 0.46 s pauses all the time, so one look proves nothing.

**What still gets through.** A tree that does watch the silence, with a timeout below 0.46 s and only now and then,
passed 3.4 % (0.3 s, ten looks) and 8.2 % (0.4 s, thirty looks) of 500. That is a wrong detector sampled seldom, not a
clock guess.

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
