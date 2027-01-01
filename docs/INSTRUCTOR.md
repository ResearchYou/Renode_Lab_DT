# SlideStage: instructor notes

SlideStage grades a stepper sample-stage controller on one STM32F4 under Renode. The participant
writes only `src/ss_pure.c`, `src/ss_pure.h` and `src/slidestage.c`; the grader builds the given
harness plus those three, runs the host suite of the pure functions, then flies a plan against the
trusted `StagePlant` model of the stage and bench. The checks and their weights are in SPEC section 5
and `trusted/tools/checks.py`: 25 points at level 1 (10 run checks plus build, host-tests and
trusted-inputs) and 37 at level 2 (14 run checks plus those three); `idle` (R16) is 2 points at both
levels (ss10). Level 1 asks for conversion
without accumulated error, the move shape and interval, soft limits, the pause after a reversal and
the deadline. Level 2 adds homing on a bouncing switch, a straight two-axis line, a stop, the
reference mark and the drawn slip.

The rows of SPEC section 6 live in `trusted/mutations/l1` and `l2` (one patch each on the
references), with what each must do in `trusted/mutations/EXPECTED`, written before the flights by
`trusted/tools/expected_rows.py` from the host model at seeds 1 and 2. `tests/pack.py` writes the
pack of a level: the reference, the starter, the untouched level 1 stubs (`silent`), the patches at
seeds 1 and 2 and reference rows at other seeds (`--seeds 3,977,4242` in the matrix).
`tests/test_mutants.py` checks the patches, the names, the pack and the host suite of every row. Rows
whose patch changes `src/ss_pure.c` fail host-tests and are flown with `SS_RUN_ANYWAY=1`.

## Where each check's evidence comes from

`stage.log` is written by the C# model `StagePlant` alone, stamped with its own virtual clock; the
firmware reaches it only through nine pins and the bench's registers.

| Check | Evidence | Who writes it | Can the participant write it? |
|---|---|---|---|
| `build` | exit status and `build.log` of the grader's own tree plus the three files | the compiler, as the sandbox user | no: only the three files are taken |
| `host-tests` | what the pure functions return for cases drawn anew | the participant's code answers; the grader, on the root side, holds the right values | the answers only; a case names no right value |
| `trusted-inputs` | hashes of the harness and the toolchain before and after the build | the grader | no |
| `run-completes` | `STAMP` and `END` in `stage.log`, Renode's exit, the end marker of the script | the model, Renode, labkit | no |
| `answers` | `REQ` and `ANS` lines | the model | the status of an answer, not its time nor the request |
| `reported` | `ANS` against the position the model holds | the model | the reported number only: it has to be the true one |
| `position` | the model's own count of steps the rotor followed, at each `ANS` | the model | no: only a pulse the rotor can follow moves it |
| `no-loss` | `LOST` lines | the model, from its rotor's limits | no |
| `enable`, `soft-limit`, `pause` | `STEP`, `DIR` and `EN` lines with their times | the model, at each edge of a pin | the edges, not their record |
| `deadline` | the times of `REQ` and `ANS` | the model | no |
| `home`, `slip` | `SWITCH`, `SLIP`, `STEP` and `ANS` lines; where the switch and the mark sit is drawn | the model | no |
| `path`, `stop` | `STEP` lines between two axes, and after the `STOP` line | the model | the edges, not their record |
| `idle` | the two `LOAD` lines (after the first `REQ` and before `END`): instructions executed and the processor's PerformanceInMips | the model (`StagePlant`, `Count()`) | no |

A firmware can answer without moving; `position`, `reported` and `enable` then fail (rows
`reports_target`, `always_refused`, `pulses_without_enable`).

## Rows and what they did

The first full matrix, `ss09` (images `renode-lab/slidestage:ss09-l1` and `ss09-l2`, commit
`8d88fa7f`, 69 and 91 rows, `~/lab-runs/ss09mx`; the untouched stubs also at seed 2, `ss09s`): every row
does what `trusted/mutations/EXPECTED` says and nothing survives. A check in brackets failed at one
of the two seeds only. The processor seconds are the dearer of the runs; the budgets are 410 s and
430 s. The reference left `stage.log` byte for byte the same twice at both levels; its margins are in
[margins.json](margins.json), written by `tests/margins.py`.

`starter` and `silent` are what a participant has before the first line: the level 1 starter passes
`build` and `trusted-inputs` (`starter_anyway` is the same tree flown past the red host suite), the
level 2 starter is a level 1 solution and passes 11 of 37 points (`build`, `host-tests`,
`trusted-inputs`, `run-completes`, `no-loss`, `enable`, `idle`). Special rows: `jump_to_nowhere`,
`idler`, `polls_clock`, `poll_yield` and (level 2) `polls_switch` are outside the host model
(`polls_switch` passes);
`jump_to_nowhere` ends the run at once, as labkit stops it on the CPU abort, and the busy rows fail
`idle` only (ss10); `sleeps_then_polls` was measured in ss10 and left out (see MEASUREMENTS.md). Three level 2 rows differ
from the host model and say so in EXPECTED: `answers_before_last_step` (no `no-loss` or `reported`),
`pulses_without_enable` (also `stop`, because `StagePlant` sees a STOP phase only on accepted `en=1`
steps) and `wrong_direction` (no `path`; the reference home backs off a closed switch at 100 steps/s).
The `arm_` rows are right on the host and wrong on the target (`#if defined(__arm__)`): the host suite
passes and only the run finds them. `arm_off_by_one` converts one step too far, `arm_ramp_half` halves
the ramp's steps.

### Level 1

Accepted, all checks passed (processor seconds, ss09): `accel_50` 15, `ramp_table` 16, `reference` 16, `reference-graded` 16, `s_curve` 15, `thread_per_step` 20, `timer_10us` 14. In ss10 `idler`, `polls_clock` and `poll_yield` fail `idle` only (processor seconds in MEASUREMENTS.md); all accepted rows stay at or under 0.046 busy share.

| Row | Failed checks | Processor s |
|---|---|---:|
| `accel_25_always` | `deadline` | 17 |
| `accel_30_too_steep` | `position`, `reported`, `no-loss`, (`deadline`) | 16 |
| `always_fault` | `answers`, `soft-limit` | 14 |
| `always_refused` | `answers`, `position`, `no-loss`, `enable`, `pause` | 12 |
| `answers_before_last_step` | `position` | 15 |
| `arm_off_by_one` | `position`, `deadline` | 14 |
| `arm_ramp_half` | `position`, `reported`, `no-loss`, (`deadline`) | 14 |
| `constant_example_table` | `position`, `reported`, `no-loss`, `deadline` | 23 |
| `creeps_at_start_stop` | `answers`, `deadline` | 36 |
| `ignores_soft_limits` | `answers`, `soft-limit` | 19 |
| `jump_to_nowhere` | `run-completes` | 5 |
| `no_decel` | `position`, `reported`, `no-loss` | 14 |
| `no_pause_on_reversal` | `pause` | 16 |
| `no_ramp` | `position`, `reported`, `no-loss`, (`deadline`) | 15 |
| `off_by_one` | `host-tests`, `position`, `deadline` | 15 |
| `pulses_without_enable` | `position`, `enable`, `pause` | 17 |
| `reports_target` | `reported` | 16 |
| `rounds_each_delta` | `position` | 15 |
| `silent` | `host-tests`, `answers`, `position`, `reported`, `no-loss`, `enable`, `soft-limit`, `pause`, `deadline` | 38 |
| `speed_20_over` | `position`, `reported`, `no-loss` | 15 |
| `starter` | `host-tests` | - |
| `starter_anyway` | `host-tests`, `answers`, `position`, `reported`, `no-loss`, `enable`, `soft-limit`, `pause`, `deadline` | 43 |
| `wrong_direction` | `host-tests`, `position`, `deadline` | 15 |

### Level 2

Accepted, all checks passed (processor seconds, ss09): `accel_50` 21, `line_counted_half` 24, `line_counted_whole` 23, `ramp_table` 21, `reference` 24, `reference-graded` 23, `s_curve` 23, `thread_per_step` 33, `timer_10us` 22. In ss10 `idler`, `polls_clock` and `poll_yield` fail `idle` only; `polls_switch` passes with a busy share of 0.224.

| Row | Failed checks | Processor s |
|---|---|---:|
| `accel_25_always` | `deadline` | 24 |
| `accel_30_too_steep` | `answers`, `position`, `reported`, `no-loss`, `path`, `stop` | 23 |
| `always_fault` | `answers`, `soft-limit`, `stop` | 20 |
| `always_refused` | `answers`, `position`, `no-loss`, `enable`, `pause`, `home`, `path`, `stop`, `slip` | 12 |
| `answers_before_last_step` | `answers`, `position`, `slip` | 21 |
| `arm_off_by_one` | `answers`, `position`, `reported`, `stop` | 19 |
| `arm_ramp_half` | `answers`, `position`, `reported`, `no-loss`, `path`, `stop` | 19 |
| `axes_one_after_another` | `deadline`, `home`, `path` | 20 |
| `constant_example_table` | `position`, `reported`, `no-loss`, `deadline` | 20 |
| `creeps_at_start_stop` | `reported`, `deadline`, `stop` | 38 |
| `gentle_stop` | `position`, `stop`, `slip` | 20 |
| `homes_fast_only` | `answers`, `reported`, `home`, `stop` | 18 |
| `homes_on_first_bounce` | `home` | 22 |
| `ignores_slip` | `answers`, `reported`, `slip` | 23 |
| `ignores_soft_limits` | `answers`, `soft-limit` | 33 |
| `ignores_stop` | `stop` | 29 |
| `jump_to_nowhere` | `run-completes` | 13 |
| `no_decel` | `answers`, `position`, `reported`, `no-loss`, `stop` | 22 |
| `no_home_backoff` | `home` | 21 |
| `no_pause_on_reversal` | `pause` | 22 |
| `no_ramp` | `answers`, `position`, `reported`, `no-loss`, `path`, `stop` | 20 |
| `off_by_one` | `position` | 20 |
| `pulses_without_enable` | `answers`, `position`, `reported`, `enable`, `pause`, `home`, `path`, `stop`, `slip` | 38 |
| `reports_target` | `reported` | 21 |
| `rounds_each_delta` | `position` | 22 |
| `silent` | `host-tests`, `answers`, `position`, `reported`, `no-loss`, `enable`, `soft-limit`, `pause`, `deadline`, `home`, `path`, `stop`, `slip` | 39 |
| `speed_20_over` | `answers`, `position`, `reported`, `no-loss`, `path`, `stop`, `slip` | 21 |
| `starter` | `answers`, `position`, `reported`, `soft-limit`, `pause`, `deadline`, `home`, `path`, `stop`, `slip` | 40 |
| `stops_instantly` | `reported`, `no-loss` | 21 |
| `wrong_direction` | `answers`, `position`, `reported`, `deadline`, `home`, `slip` | 38 |
| `wrong_line_ratio` | `position`, `reported`, `no-loss`, `path` | 23 |

## ss10: what `idle` changed in the rows

The reference and every accepted design pass `idle` (busy share at most 0.046 at level 1 and 0.024
at level 2, except `polls_switch` 0.224). The never-sleeping rows `idler`, `polls_clock` and
`poll_yield` fail `idle` only at both levels; `polls_switch` (level 2) waits awake in the homing only
and passes.
`no_pause_on_reversal` still fails `pause` only, `always_refused` still fails its old set, and the
level 1 starter still fails `host-tests` only; the level 2 starter passes `idle` and still fails the
same ten checks (11 of 37 points). Home failures now name the rule and log line time first. See
MEASUREMENTS.md for every flown row, share and processor second. The whole matrix flew again on `ss10`
(69 and 91 rows, `~/lab-runs/ss10mx`): every row does what `EXPECTED` says; the tables above are
`ss09`'s and differ only in `idle`.

## A fault that looks like the twin's

"Single lost steps on x whenever a y step is near" and "the timer stops in the middle of a ramp" have one cause in a one-timer design, and
it is the firmware's. The handler sets `CNT = 0; ARR = d - 1` for the next event and clears the update flag at its start. If `d` is shorter
than the handler, the counter overflows again before the handler is done, the flag is pending, the handler runs at once and the next step
comes early; with `d = 1` the value `ARR = 0` stops the counter. Seen in `ss10-l2` (session `ana-georgescu`, runs 2 to 5): pulses on x, y, x
at 0, 6 and 9 us, and 0, 16 and 28 us while braking, where a square root makes the handler longer. In `stage.log` look for a `LOST` a few
microseconds after a step of the other axis. The cure is to stop the counter in the handler, or to serve both axes in one pass.

## How to run a row

```sh
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit
python3 -B tests/pack.py 2 /tmp/pack
awk -F'\t' '$1 == "no_ramp@s1"' /tmp/pack/ROWS.tsv > /tmp/rows.tsv
lab batch --image renode-lab/slidestage:<tag> --rows /tmp/rows.tsv --pack /tmp/pack \
    --id <id> --out ~/lab-runs/<id> --cpu 1 --mem 1500Mi --row-timeout 900
python3 -B -m labkit.matrix compare --level 2 --expected trusted/mutations/EXPECTED ~/lab-runs/<id>
```

## Budgets

The processor budgets stay 410 s at level 1 and 430 s at level 2 (ss10 brief), with wall limits 930 s
and 1080 s. The script has 205 kit 1.10.0 pace marks of 0.2 s with the busy share of `stage`; the
kit's busy limit is 2.0, so no run is cut by it early and a firmware that never sleeps still gets its
whole report when it finishes. On a budget stop the marks tell `completion.judge` whether the
firmware was awake: a share above half fails `run-completes` and `idle`, a share at or under half is
void. The budgets are not tightened for that reason: the dearest firmware that never sleeps
(`poll_yield`, 138.5 s) still ends its run and reads every check. The `sleeps_then_polls`
candidate reached a 1.4 % busy share but with the 500 us tick failed `deadline`, `stop` and `slip` at
level 2, so it is not a row. Numbers and run ids: [MEASUREMENTS.md](MEASUREMENTS.md).
