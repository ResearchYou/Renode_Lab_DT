# UndaVerde: instructor notes

Three levels, each its own image (`--build-arg LAB_LEVEL=1|2|3`, tags `uv13-l1..3`). A level's
starter is the solution of the level below, so hand a level out after the one below is solved.

| level | the student writes | seeds, virtual s | points | evaluation wall | typed lines | hints |
|---|---|---|---:|---:|---:|---|
| 1 | `seq.c`, `plan.c`, `control.c` | 2 x 60 | 18 | 200 s | 157 | [hints-l1](hints-l1.md) |
| 2 | and `frame.c` | 2 x 65 | 34 | 220 s | 172 | [hints-l2](hints-l2.md) |
| 3 | the same, and `plan_decode` | 1 x 90 | 39 | 168 s | 86 | [hints-l3](hints-l3.md) |

The same grader serves all three; the first run that does not complete ends the evaluation and
the other seed is not flown. A firmware that never sleeps is stopped by the processor budget
(150, 160, 210 s): the evaluation takes 160, 170 and 219 s.

## Levels 2 and 3 (images `uv13-l2`, `uv13-l3`, seeds 1 and 2)

The untouched starter, graded, scores 2 of 34 and 2 of 39: its host suite is red, on the CRC and
the parser (72 of 80 cases) at level 2 and on `plan_decode` (84 of 85) at level 3. That is the
declared baseline. Run anyway (matrix use), it scores 21 of 34, failing `host-tests`,
`corridor-offset`, `green-wave`, `holdover-silence` and `fail-safe-flash`; and 20 of 39 at level
3, failing `host-tests`, `cycle-split`, `corridor-offset`, `slew-limit`, `green-wave`,
`holdover-silence`, `plan-change` and `preemption`. A level 1 solution passes `bus-filter` and
`slew-limit` at level 2 (it ignores the bus and keeps a steady cycle); `cycle-split` fails a level
2 solution at level 3 because it is judged against the new plan.

| level | mutant (on the reference) | failing checks, seed 1 | seed 2 |
|---|---|---|---|
| 2 | `bad_crc_accepted` | `host-tests`, `bus-filter`, `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `slew-limit`, `green-wave`, `holdover-silence` | without the last three |
| 2 | `drift_not_corrected` | `corridor-offset`, `holdover-silence` | and `green-wave` |
| 2 | `fault_yellow_steady` | `fail-safe-flash` | the same |
| 3 | `plan_offsets_rotated` | `host-tests`, `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `plan-change` | the same |
| 3 | `plan_change_mid_green` | `corridor-offset`, `slew-limit`, `holdover-silence`, `plan-change` | and `green-wave` |
| 3 | `preempt_cuts_ped` | `min-green`, `pedestrian`, `preemption` | `min-green`, `pedestrian` |

The other level 2 and 3 mutants of the model are not flown through an image yet, and there is no
`margins.json` for these levels.

# Level 1

## Run it
The participant writes `src/seq.c`, `src/plan.c` and `src/control.c`. `tests/run.sh` checks the
pure functions on the host. Run builds the three files into the harness's firmware and flies two
random seeds. `UV_SEED=N` flies one seed; `UV_RUN_ANYWAY=1` keeps going after a red host suite
(matrix use only). The grader is [trusted/tools/grade.py](../trusted/tools/grade.py); what it
trusts is in [TRUSTED.md](TRUSTED.md), cost in [MEASUREMENTS.md](MEASUREMENTS.md).

## Reading a result
- Every failed check names the seed, the controller, the measured value and the limit.
- A red host suite ends the run before Renode: the run checks read "not run".
- A firmware event that never happened fails its check. A missing trusted log voids the run.
- `SysTick ... written` in run-completes means student code wrote a SysTick register.

## Scoring and baseline
18 points in 11 checks. The untouched starter, graded, scores 2: `build` and `trusted-inputs`,
which is the declared baseline. With `UV_RUN_ANYWAY=1` it also passes `run-completes`, and every
other run check fails.

## Proven mutants (image `uv10-l1`, seeds 1 and 2)
20 patches on the reference ([EXPECTED](../trusted/mutations/EXPECTED)); each fails a run check at
both seeds. The flown table is in [MEASUREMENTS.md](MEASUREMENTS.md). Five change only the control
loop (`overlap_one_tick`, `bounce_counted`, `request_in_clearance_lost`, `startup_skipped`,
`startup_no_allred`), as do the tick, spin and configuration block ones: their host suite is green.

`tick_changed` costs more than run-completes: doubling the tick period doubles every time the
firmware measures. `tick_restored` changes the tick for one millisecond and only the watch sees it.

## Where participants get stuck
The ordered hints are in [hints-l1.md](hints-l1.md). Frequent ones to expect: not debouncing the
button, a clearance computed from the wrong width, and a loop that never re-reads the clock.
These are guesses: no persona or learner round has been run.

## Margins of the reference
[margins.json](margins.json), written by `tests/margins.py` from the image's reference runs.
20 seeds, 1..10 and 50001..50010 (`uv10-rows`, `uv10-refseeds`; two seed bases as in the host
study; 20 runs are 20 minutes on two pods). Smallest margin: the start-up all red, 37.5 %.

| Check | Quantity | Limit | Reference worst | Draw | Margin |
|---|---|---|---|---|---|
| `startup-sequence` | flashing begins after boot | <= 500 ms | 0.448 | seed 7 | 99.9% |
| `startup-sequence` | shortest start-up flashing | >= 1000 ms | 1499.096 | seed 7 | 49.9% |
| `startup-sequence` | longest start-up flashing | <= 2500 ms | 1500.4 | seed 3 | 40.0% |
| `startup-sequence` | shortest start-up all red | >= 300 ms | 499.6 | seed 1 | 66.5% |
| `startup-sequence` | longest start-up all red | <= 800 ms | 500.4 | seed 5 | 37.5% |
| `phase-order` | yellow off 300 ms | <= 15 ms | 0.4 | seed 1 | 97.3% |
| `phase-order` | all red off 100 ms | <= 10 ms | 0.4 | seed 1 | 96.0% |
| `min-green` | shortest vehicle green | >= 1000 ms | 1593.2 | seed 7 | 59.3% |
| `cycle-split` | MAIN green off the plan | <= 30 ms | 1.0 | seed 50010 | 96.7% |
| `cycle-split` | cycle off the plan | <= 20 ms | 3.0 | seed 5 | 85.0% |
| `pedestrian` | walk after its press, in plan cycles | <= 1 cycles | 0.57 | seed 50010 | 43.0% |
| `pedestrian` | steady walk off 300 ms | <= 15 ms | 0.4 | seed 1 | 97.3% |
| `pedestrian` | clearance off ceil(width/12) | <= 10 ms | 0.6 | seed 5 | 94.0% |

## Open before release
- No attack firmware was flown.
- No persona round.
- The IDE image was not built, so its Run button and quick check are untried.
- Levels 2 and 3 have three mutants each through their image, no full matrix and no margins.
