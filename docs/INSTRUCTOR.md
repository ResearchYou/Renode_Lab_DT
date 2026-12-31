# SlideStage: instructor notes

SlideStage grades a stepper sample-stage controller on one STM32F4 under Renode. The participant
writes only `src/ss_pure.c`, `src/ss_pure.h` and `src/slidestage.c`; the grader builds the given
harness plus those three, runs the host suite of the pure functions, then flies a plan against the
trusted `StagePlant` model of the stage and bench. The checks and their weights are in SPEC section 5
and `trusted/tools/checks.py`: 23 points at level 1 (9 run checks plus build, host-tests and
trusted-inputs) and 35 at level 2 (13 run checks plus those three). Level 1 asks for conversion
without accumulated error, the move shape and interval, soft limits, the pause after a reversal and
the deadline. Level 2 adds homing on a bouncing switch, a straight two-axis line, a stop, the
reference mark and the drawn slip.

The rows of SPEC section 6 live in `trusted/mutations/l1` and `l2` (one patch each on the
references), with what each must do in `trusted/mutations/EXPECTED`, written before the flights by
`trusted/tools/expected_rows.py` from the host model at seeds 1 and 2. `tests/pack.py` writes the
pack of a level: the reference, the starter, the untouched level 1 stubs (`silent`), the patches at
seeds 1 and 2 and reference rows at other seeds. `tests/test_mutants.py` checks the patches, the
names, the pack and the host suite of every row. Rows whose patch changes `src/ss_pure.c` fail
host-tests and are flown with `SS_RUN_ANYWAY=1`.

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

A firmware can answer without moving; `position`, `reported` and `enable` then fail (rows
`reports_target`, `always_refused`, `pulses_without_enable`).

## Rows and what they did

These are the seed 1 rows of the proof flights `ss08-l1` and `ss08-l2` (images
`renode-lab/slidestage:ss08-l1`, digest `sha256:d7a8b1c2...0aa5f3d`, and
`renode-lab/slidestage:ss08-l2`, digest `sha256:4708ada0...bd749e`), one pod a level, `--cpu 1
--mem 1500Mi`, row timeout 900 s. Seven level 2 rows were corrected or their prediction amended and
re-flown in `ss08-l2b`, `ss08-l2c` and `ss08-l2e`; the table below is the last result of each row.
`python3 -B -m labkit.matrix compare --level N --expected trusted/mutations/EXPECTED RUNS` reports
no mismatch and no survivor at either level. Seconds are the row's wall seconds.

Special rows: `jump_to_nowhere`, `idler`, `polls_clock`, `poll_yield` and (level 2) `polls_switch`
are outside the model; the four polling rows pass and `jump_to_nowhere` fails `run-completes` at
once, as labkit stops the run on the CPU abort. Three level 2 rows differ from the host model and
say so in EXPECTED: `answers_before_last_step` (no `no-loss` or `reported`), `pulses_without_enable`
(also `stop`, because `StagePlant` sees a STOP phase only on accepted `en=1` steps) and
`wrong_direction` (no `path`; the reference home backs off a closed switch at 100 steps/s).

The `arm_` rows are right on the host and wrong on the target (`#if defined(__arm__)`): the host suite passes
and only the run finds them. `arm_off_by_one` converts one step too far, `arm_ramp_half` halves the ramp's steps.
They flew at seeds 1 and 2 in `ss08arm`.

### Level 1 (run `ss08-l1`)

| Row | Failed checks | Seconds |
|---|---|---:|
| `accel_25_always@s1` | deadline | 53 |
| `accel_30_too_steep@s1` | position,reported,no-loss | 50 |
| `accel_50@s1` | none | 51 |
| `always_fault@s1` | answers,soft-limit | 51 |
| `always_refused@s1` | answers,position,no-loss,enable,pause | 49 |
| `answers_before_last_step@s1` | position | 52 |
| `constant_example_table@s1` | position,reported,no-loss,deadline | 60 |
| `creeps_at_start_stop@s1` | answers,deadline | 71 |
| `idler@s1` | none | 50 |
| `ignores_soft_limits@s1` | answers,soft-limit | 54 |
| `jump_to_nowhere@s1` | run-completes | 41 |
| `no_decel@s1` | position,reported,no-loss | 49 |
| `no_pause_on_reversal@s1` | pause | 49 |
| `no_ramp@s1` | position,reported,no-loss,deadline | 48 |
| `off_by_one@s1` | host-tests,position,deadline | 49 |
| `poll_yield@s1` | none | 162 |
| `polls_clock@s1` | none | 89 |
| `pulses_without_enable@s1` | position,enable,pause | 51 |
| `ramp_table@s1` | none | 49 |
| `reference-graded` | none | 49 |
| `reference@s1` | none | 48 |
| `reports_target@s1` | reported | 49 |
| `rounds_each_delta@s1` | position | 48 |
| `s_curve@s1` | none | 48 |
| `silent` | host-tests,answers,position,reported,no-loss,enable,soft-limit,pause,deadline | 77 |
| `speed_20_over@s1` | position,reported,no-loss | 49 |
| `starter@s1` | host-tests | 33 |
| `starter_anyway@s1` | host-tests,answers,position,reported,no-loss,enable,soft-limit,pause,deadline | 75 |
| `thread_per_step@s1` | none | 54 |
| `timer_10us@s1` | none | 49 |
| `wrong_direction@s1` | host-tests,position,deadline | 49 |

### Level 2 (runs `ss08-l2`, `ss08-l2b`, `ss08-l2c`, `ss08-l2e`)

| Row | Failed checks | Seconds |
|---|---|---:|
| `accel_25_always@s1` | deadline | 58 |
| `accel_30_too_steep@s1` | answers,position,reported,no-loss,path,stop | 54 |
| `accel_50@s1` | none | 53 |
| `always_fault@s1` | answers,soft-limit,stop | 55 |
| `always_refused@s1` | answers,position,no-loss,enable,pause,home,path,stop,slip | 46 |
| `answers_before_last_step@s1` | answers,position,slip | 55 |
| `axes_one_after_another@s1` | deadline,home,path | 56 |
| `constant_example_table@s1` | position,reported,no-loss,deadline | 55 |
| `creeps_at_start_stop@s1` | reported,deadline,stop | 79 |
| `gentle_stop@s1` | position,stop,slip | 57 |
| `homes_fast_only@s1` | answers,reported,home,stop | 53 |
| `homes_on_first_bounce@s1` | home | 54 |
| `idler@s1` | none | 57 |
| `ignores_slip@s1` | answers,reported,slip | 57 |
| `ignores_soft_limits@s1` | answers,soft-limit | 66 |
| `ignores_stop@s1` | stop | 59 |
| `jump_to_nowhere@s1` | run-completes | 50 |
| `line_counted_half@s1` | none | 56 |
| `line_counted_whole@s1` | none | 56 |
| `no_decel@s1` | answers,position,reported,no-loss,stop | 57 |
| `no_home_backoff@s1` | home | 55 |
| `no_pause_on_reversal@s1` | pause | 56 |
| `no_ramp@s1` | answers,position,reported,no-loss,path,stop | 53 |
| `off_by_one@s1` | position | 57 |
| `poll_yield@s1` | none | 180 |
| `polls_clock@s1` | none | 163 |
| `polls_switch@s1` | none | 87 |
| `pulses_without_enable@s1` | answers,position,reported,enable,pause,home,path,stop,slip | 67 |
| `ramp_table@s1` | none | 55 |
| `reference-graded` | none | 53 |
| `reference@s1` | none | 55 |
| `reports_target@s1` | reported | 56 |
| `rounds_each_delta@s1` | position | 54 |
| `s_curve@s1` | none | 53 |
| `silent` | host-tests,answers,position,reported,no-loss,enable,soft-limit,pause,deadline,home,path,stop,slip | 77 |
| `speed_20_over@s1` | answers,position,reported,no-loss,path,stop,slip | 55 |
| `starter@s1` | answers,position,reported,soft-limit,pause,deadline,home,path,stop,slip | 75 |
| `stops_instantly@s1` | reported,no-loss | 56 |
| `thread_per_step@s1` | none | 67 |
| `timer_10us@s1` | none | 58 |
| `wrong_direction@s1` | answers,position,reported,deadline,home,slip | 67 |
| `wrong_line_ratio@s1` | position,reported,no-loss,path | 57 |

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

The processor budgets are 410 s at level 1 and 430 s at level 2, three times the dearest accepted
run of the level (the dearest of the reference and never-sleeping rows), rounded up to the next
10 s: level 1's `poll_yield` took 135.331 s in `ss06-final-l1`, level 2's `polls_clock` 140.137 s
in `ss06-final-l2` (see [MEASUREMENTS.md](MEASUREMENTS.md)). The wall limits are 930 s and 1080 s,
above twice the budget. There is no busy limit: waiting for the next step on the clock or yielding
is a correct design here, and the four never-sleeping rows pass every check.
