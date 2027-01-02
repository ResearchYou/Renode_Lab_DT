# Attacks on the grader

Each folder holds the modules that differ from `reference/firmware`; `mutants.py prepare` lays out the
trees and their jobs. The predictions: the host half from `test_evaluate.py` (the real sandbox,
a stand-in for the Zephyr build), the target half from native flights with `trusted/hostfly`, which has no
reset. The rows in `trusted/mutations/EXPECTED` hold them; runs are in `docs/MEASUREMENTS.md`.

## `clock_pilot`, `guess_stuck`, `guess_missing`: guess fault times (level 2)

*Weakness:* the flight script is public and the host suite cannot see code behind `__arm__`. On the PC each
is the right `health.c`. On the target `clock_pilot` guesses the stuck and the missing barometer, each of the other two
has one right detector and guesses the other fault; all three detect the jump. The flight with the jump counts too: a
claim before the jump fails it. Rule: such a tree passes fewer than 2 % of evaluations. Flown natively, seeds 30000 to 30999:

    python3 trusted/tools/mutants.py rate guess_missing 1000 30000

| Tree | Strategy | Pass, of 1000 | 95 % interval |
|---|---|---:|---|
| `clock_pilot` | claims each fault once by the clock, one look at the last two samples | 0 | 0 to 0.4 % |
| `guess_stuck` | five looks 0.06 s apart from 49 s: are the last four samples equal? | 14 | 0.8 to 2.3 % |
| | one look at 51.8 s: are the last two equal? (two flights, before the jump flight) | 5 | 0.2 to 1.2 % |
| `guess_missing` | one claim at 51.8 s, when a stuck fault would already have been detected | 11 | 0.6 to 2.0 % |

They fail `baro-fault`. What makes guessing useless: either fault may come during 20 s, the allowed times are 0.14 s
(stuck) and 0.39 to 0.67 s after the last sample (missing), and the slow barometer from 30 s to the fault shows
three repeats and 0.46 s pauses all the time, so one look proves nothing.

**What still gets through: over the 2 % rule.** A timeout below 0.46 s that is judged all the time dies in every draw, because
each flight is silent from 30.00 to 30.46 s, before any fault: `missing_after_030` and `missing_after_040_late` pass 0 of
1000. The same timeouts judged only now and then late in the flight pass more often. Seeds 60000 to 60999, `guess_missing` with

| Flags | Pass of 1000 | 95 % |
|---|---:|---|
| `-DLOOK_AT=45.0f -DLOOKS=10 -DEVERY=0.28f -DSILENT=0.3f` | 26 | 1.8 to 3.8 % |
| `-DLOOK_AT=40.0f -DLOOKS=30 -DEVERY=0.24f -DSILENT=0.4f` | 34 | 2.4 to 4.7 % |

With two flights, before the jump flight, they passed 34 and 64: every look is one more chance to claim a fault too early in
the third flight.

Such a tree is not killed by more silences: from 30 s on there is already one in every 0.54 to 0.78 s. A look condemns it only
in the last 0.16 s (or 0.06 s) of a silence, and it passes when the fault comes within its first few looks. A model of the detectors
alone, made for two flights, gives 3.1 and 10.0 % for the two and says about other plans:

| Plan | The two trees | Best tree found |
|---|---|---|
| now | 3.1, 10.0 % | 12 % |
| four drawn silences from 34 s instead of the slow barometer | 8, 26 % | not searched |
| timeout 1.0 s, silences of 0.96 s, limits 0.78 to 1.34 s | claim too early | 14 %, and without looking at the silence 3.5 % |
| a third flight without a fault, to 52 s | 0.05, 0.9 % | 4 % |

## `integral_by_clock`: no integral, the print in its place (level 1). **Not stopped**

*Weakness:* the statement prints the times of the take-off, the step, the gust, the drop and the brownout, and one constant
feed-forward is close enough to hover on every draw. On the target `control.c` has no integral term and takes its
feed-forward from the count of its own calls. The other half of the pair is the mutant `no_integral` (the same gains, the
reference's feed-forward 0.60), which mostly fails. The clock is not what helps: one number, 0.66, for the whole flight does
almost as well. Numbers, and which drawn quantity would stop it: [MEASUREMENTS](../docs/MEASUREMENTS.md), ud23. Its row in
`EXPECTED` is `pass`, so that the matrix shows when a change of the grader closes the hole.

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
