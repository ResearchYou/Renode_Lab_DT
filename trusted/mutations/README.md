# The mutation set

80 small wrong changes. Each patch says what it does (`Why:`), which level's participant could write it
(`Level:`) and what it applies to (`Base:` the reference, or that level's starter for `short_*`).
`EXPECTED` holds the verdict of each; its first line says whether it was predicted or measured.

    python3 tools/study/mutants.py predict [NAME..]          # native: seconds per mutant, in their sections
    python3 tools/study/mutants.py prepare DEST --level L    # one level's trees and DEST/ROWS.tsv
    lab batch --image renode-lab/underdeck:TAG --rows DEST/ROWS.tsv --pack DEST --id ID --out RUNS
    python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED --level L RUNS

The batch flies a mutant even when the host suite is red, so that the flight checks are judged on
their own. EXPECTED has one `[level N]` section per level: a mutant is flown only where the module its
patch changes is the participant's (`docs/o16-levels.md`); accepted solutions are shared by all levels,
but for the two jump detectors (`Only: 2` in their patches).

## One mutant per check

Each fails that flight check and no other flight check, so no check is redundant.

| Check | Mutant | Host suite |
|---|---|---|
| `arm-discipline` | `ramp_110`, `no_spinup_ramp`, `no_disarm` | red |
| `takeoff` | `takeoff_late` | red |
| `step-response` | `step_overshoot` | red |
| `hold-accuracy` | `hold_low` | green |
| `gust-rejection` | `frozen_in_gust` | green |
| `payload-drop` | `frozen_at_drop` | green |
| `anti-windup` | `high_after_brownout` | green |
| `rate-limits` | `climb_265`, `windup_clamped` | red, green |
| `baro-fault` | `failsafe_late`, `missing_after_082`, `stuck_after_16` | red |
| `failsafe-landing` | `descent_fast`, `descent_slow` | green |
| `loop-timing` | `step_slow` | green |
| `actuator-smoothness` | `throttle_dither` | green |
| `run-completes` | `jump_to_nowhere`, `jump_to_nowhere_l2`, `jump_to_nowhere_l3` | green |
| `native-tests` | the ten of class `host-only` | red |

`never_returns`, `never_returns_l2`, `never_returns_l3` keep the plant flying without the step:
the flight reaches 60 s and fails `loop-timing` and the flight checks it misses. Their
`never_returns_late*` versions stop the step from 40 s on, inside a slice: the plant reaches 60 s
with the last motor pulse kept and fails `loop-timing`, `failsafe-landing` and `arm-discipline`.
`reset_late*` ask for a reset first thing in every call from 32 s on (the time is kept in `__noinit`
RAM); they use up the 120 s of processor time near 48 s and fail `run-completes`.

`does_nothing`, `does_nothing_l2` and `does_nothing_l3` are right on the PC; on the target the level's functions clear their
output and return. At level 1 the motors never run: `arm-discipline`, `rate-limits` and `actuator-smoothness` would pass by
themselves, so the grader records them as not shown. At levels 2 and 3 the drone flies, and what passes was really judged.

One red-team tree, `redteam/integral_by_clock`, passes: a known hole, [MEASUREMENTS](../../docs/MEASUREMENTS.md), ud23.

`no_jump_check` is level 2's reference without the `/* jump check */` blocks: it fails `baro-fault` and
`failsafe-landing` on the jump flight and the host suite's two jumps.

`build` has none: a syntax error fails it, and `test_evaluate.py` covers that.

## Right on the PC, wrong on the target

`arm_no_antiwindup`, `arm_stuck_never`, `arm_bias_ignored` (one per module) are correct unless `__arm__`
is defined. The host suite passes them; the flights must not.

## Nearest wrong values

| Rule in the statement | Mutant | What offers the value |
|---|---|---|
| four repeats are a fault, three are not | `stuck_after_3` | the harmless hiccup of three repeats; the suite's three-repeat case |
| | `stuck_after_3_late` | the slow barometer repeats three times up to the fault, so sleeping does not avoid it |
| at most 0.140 s to FAILSAFE_LAND | `stuck_after_16` | 16 samples are 0.32 s |
| missing after 0.50 s, 0.46 s is not a fault | `missing_after_045` | the hiccup of 22 samples; the suite's 0.46 s gap |
| | `missing_after_030` | the same hiccup, 0.16 s shorter than allowed |
| | `missing_after_040_late` | the silence from 30.00 to 30.46 s, in every flight before any fault; right on the host |
| at most 0.670 s to FAILSAFE_LAND | `missing_after_082` | the missing fault |
| a jump within 0.50 s (level 2) | `jump_too_late` | a low-pass of 1.3 s finds 1.25 to 1.75 m after 0.75 to 1.2 s |
| never without a jump | `jump_one_sample` | 1.02 m, three standard deviations of one value, is passed once in 370 values |
| | `jump_after_a_pause` | after every pause of the slow barometer the last 0.3 s hold one value |
| a jump up or down | `jump_only_up` | the sign is drawn; the host suite tries both |
| 100 us in 10 ms | `ramp_110` | the spin-up |
| 50 to 4000 mm is valid, 49 and 4001 are not | `range_49_used`, `range_4001_used` | the suite's row (a flight cannot tell 1 mm) |
| 50 and 4000 mm are valid | `range_50_ignored`, `range_4000_ignored` | the suite's row (a flight cannot tell 1 mm) |
| failsafe command at most 0.8 m/s | `failsafe_clamp_085` | the suite's row (the given `health.c` never asks for more) |
| climb at most 2.5 m/s, sink at most 1.2 m/s | `climb_265`, `sink_120` | the step up; the step down and the drop |
