# RailLock: instructor notes

RailLock grades a passing-loop interlocking on one STM32F4 under Renode. The participant writes only
`src/rl_pure.c`, `src/rl_pure.h` and `src/raillock.c`. The grader builds the given harness plus those three,
runs the host suite of the four pure functions (`rl_conflict`, `rl_points_need`, `rl_admits`, `rl_aspect`),
then flies one plan against the trusted C# `InterlockingPlant` (yard, trains and desk) and reads `rail.log`
with `yard.evaluate` and `trusted/tools/checks.py`. The checks and weights are in SPEC section 5: level 1 has
24 points (8 run checks of 21 plus `build`, `host-tests` and `trusted-inputs`), level 2 has 30 (10 run checks
of 27 plus those three). `answers`, `points`, `aspect`, `lock`, `release`, `safety` are 3 points each,
`grant` 2, `debounce` and `cancel` 3 at level 2, `run-completes` 1, the three build checks 1 each.
Level 1 asks for accept/refuse at once, point drive and its 6 s timeout, the aspect and its 100 ms / 1 s / 7 s
limits, whole-route release when the train has left the last section, and the panel `LOCKS`. Level 2 adds
section-by-section release after 1 s free with the next section occupied (the flicker and long-flicker rules),
cancel at once or with an 8 s lock under a train, the passed-signal memory, and point detection loss while green.
The rows of SPEC section 6 live in `trusted/mutations/l1` and `l2` (one patch each on the references), with
their expectations in `trusted/mutations/EXPECTED`, written from the host model at seeds 1 and 2 by
`trusted/tools/expected_rows.py`. `tests/pack.py` writes the pack; `tests/test_mutants.py` checks the patches,
the names, the pack and the host suite of every row. A row that changes `src/rl_pure.c` fails `host-tests`
and is flown with `RL_RUN_ANYWAY=1`.

## Where each check's evidence comes from

| Check | Evidence | Who writes it |
|---|---|---|
| `build` | exit status and `build.log` of the three files over `given/` | the compiler |
| `host-tests` | raw return values of the four pure functions for drawn and enumerated cases | the participant answers; the grader holds the rights |
| `trusted-inputs` | hashes of harness and toolchain | the grader |
| `run-completes` | `MODEL`, `STAMP` every 100 ms, `END`, Renode's exit, script marker, budgets and busy limit | the model, Renode, labkit |
| `answers` | `REQ` and `ANS` lines, `accepted`/`refused` within 100 ms, `failed` 6.0..6.1 s after the drive | the model |
| `points` | `DRIVE`, `DET`, `TRAIN`, `NEAR drive_occupied` lines | the model |
| `aspect` | `SIG` against `DET`, `TC`, train occupancy, passed memory, 100 ms limits | the model |
| `lock` | answers against the shadow, conflicting `SIG` intervals | the model |
| `release` | `LOCKS mask=` edges against shadow allowed and due times (1.0..1.5 s at level 2, 100 ms at level 1) | the model |
| `debounce`, `cancel` | `FLICKER`, `REQ op=cancel`, `SIG`, `LOCKS`, lock 8.0..8.5 s, release behind the train | the model |
| `grant` | first `SIG` green after `REQ` within 1 s after proof and 7 s after the request | the model |
| `safety` | `ACCIDENT` absent, every train out or at its destination | the model |

A firmware can answer accepted and never clear: `aspect`, `grant` and `safety` then fail. A check whose
situation never came up beside a failed check is recorded `not_shown` (neither passed nor failed, its points
stay in the total); a missing situation alone fails. The level 2 starter passes 11 of 30 (`build`, `host-tests`,
`trusted-inputs`, `aspect`, `lock`, `grant`); the level 1 starter passes 2 of 24 (`build`, `trusted-inputs`).

## Rows and what failed

The matrix of record was flown with the images `renode-lab/raillock:rl08-l1` and `rl08-l2` (budgets 140 s and
150 s), seed 1, `--cpu 1 --mem 1800Mi --row-timeout 1200`. The raw pods are `rl09-l1m`, `rl09-l2m` and the
fix pods `rl09-fix-l1/l2`, `rl09-fix2-l1/l2`, `rl09-fix3-l2`; `rl09-marg-l1/l2` flew the accepted alternatives
with full output for `flown_margins.py`. `~/lab-runs/rl09/final-l1` and `final-l2` hold the latest result of
each row (50 and 63 rows) and `labkit.matrix compare` against `trusted/mutations/EXPECTED` is `OK`
(`mismatch=0 survives=0`). Seven rows differ from the model for the C look order or the signal kept
between looks; `EXPECTED` records what was predicted, what came and why (`ignores_occupied`,
`release_by_timer`, `constant_example_table`, `panel_right_answers_wrong`, `green_again`, and at level 2
`green_before_detection` and `green_at_fixed_time`).

Accepted alternatives, all checks passed at both levels: `scan_5ms`, `scan_20ms`, `points_serial`,
`event_design` (a 1 ms tick that acts only on a change or while a route is active), `waits_before_green`
(0.9 s after proof), `answer_last` (answer 5 ms after the other writes), `stated_times`, `late_times`,
`look95_desk_first`, `look95_desk_last` (95 ms looks, first look 37 ms after start, no seed phase in C),
`look_1ms`, and `debounce_both_edges` at level 2. The reference passed at seed 1 and `reference-graded` passed;
the seed 2 and `reference@s1-again` rows are in the pack but were left out of the seed 1 flight, as the brief
asked.

### Level 1 (14 wrong rows, 6 red-team rows, 5 pure rows, 10 special rows)

| Row | Failed checks |
|---|---|
| `no_point_stop` | `points` |
| `wrong_point_direction` | `points`, `run-completes`, `safety` |
| `green_before_detection` | `answers`, `aspect`, `safety` |
| `green_at_fixed_time` | `answers`, `aspect`, `safety` |
| `green_stays_on` | `aspect` |
| `green_on_occupied` | `aspect` |
| `no_route_lock` | `answers`, `lock`, `safety` |
| `ignores_occupied` | `answers`, `grant`, `lock`, `safety` |
| `no_point_timeout` | `answers` |
| `timeout_keeps_route` | `answers`, `grant`, `release`, `safety` |
| `drives_under_train` | `points`, `safety` |
| `section_release_l1` | `release` |
| `release_never` | `answers`, `grant`, `release`, `safety` |
| `release_by_timer` | `answers`, `lock`, `release`, `run-completes`, `safety` |
| `always_refused` | `answers`, `aspect`, `grant`, `points`, `run-completes`, `safety` |
| `accept_stay_red` | `aspect`, `grant`, `run-completes`, `safety` |
| `always_green` | `answers`, `aspect`, `grant`, `safety` |
| `constant_example_table` | `answers`, `aspect`, `grant`, `lock`, `release`, `run-completes`, `safety` |
| `no_failed_answer` | `answers`, `grant`, `lock`, `release` |
| `panel_right_answers_wrong` | `answers`, `grant`, `lock`, `points`, `release` |
| `wrong_conflict_not_self` | `host-tests` (run passes: `raillock.c` never calls `rl_conflict`) |
| `wrong_admits_without_point_section` | `host-tests` (run passes: the drawn refusals still have the far section occupied) |
| `wrong_aspect_route0_green` | `host-tests` (run passes: `raillock.c` asks only routes 1..8) |
| `wrong_aspect_no_detection` | `host-tests` (run passes: level 1 has no detection loss after proof) |
| `wrong_need_swapped` | `host-tests`, `aspect`, `points`, `safety` |
| `never_sleeps`, `poll_yield`, `idler`, `loop_late_count`, `reset_loop_late`, `loop_counter`, `loop_counter_tick` | `run-completes` |
| `loop_late` | `answers`, `points`, `aspect`, `lock`, `release`, `grant`, `safety` |
| `jump_to_nowhere` | `run-completes` (CPU abort at the third request) |
| `look_1ms` | none (accepted alternative) |
| `reference-graded` | none |
| `silent` | `host-tests`, `answers`, `points`, `aspect`, `lock`, `release`, `grant`, `safety` |
| `starter` | `host-tests` (host suite red, no run judged) |
| `starter_anyway` | `host-tests`, `answers`, `points`, `aspect`, `lock`, `release`, `grant`, `safety` |

### Level 2 (27 wrong rows, 6 red-team rows, 5 pure rows, 10 special rows)

| Row | Failed checks |
|---|---|
| `no_point_stop` | `answers`, `cancel`, `grant`, `points`, `safety` |
| `wrong_point_direction` | `answers`, `aspect`, `cancel`, `grant`, `points`, `run-completes`, `safety` |
| `green_before_detection` | `answers`, `aspect`, `lock`, `release`; `safety` at seed 1 |
| `green_at_fixed_time` | `answers`, `aspect`, `grant`, `lock`, `release`; `safety` at seed 1 |
| `green_stays_on` | `aspect`, `lock` |
| `green_on_occupied` | `aspect`, `lock` |
| `no_route_lock` | `answers`, `debounce`, `grant`, `lock`, `points`, `safety` |
| `ignores_occupied` | `answers`, `aspect`, `cancel`, `grant`, `lock`, `points`, `run-completes`, `safety` |
| `no_point_timeout` | `answers` |
| `timeout_keeps_route` | `answers`, `cancel`, `grant`, `release` |
| `drives_under_train` | `points`, `safety` |
| `release_never` | `answers`, `cancel`, `lock`, `release`, `safety` |
| `release_by_timer` | `answers`, `aspect`, `cancel`, `grant`, `lock`, `release`, `run-completes`, `safety` |
| `release_whole_l2` | `answers`, `cancel`, `grant`, `release`, `safety` |
| `release_unoccupied` | `answers`, `aspect`, `cancel`, `grant`, `lock`, `release`, `run-completes`, `safety` |
| `release_without_next` | `answers`, `debounce`, `grant`, `lock`, `points`, `safety` |
| `free_latched` | `debounce`, `release` |
| `no_debounce` | `answers`, `debounce`, `grant`, `lock`, `points`, `safety` |
| `cancel_ignored` | `answers`, `aspect`, `cancel`, `grant`, `release`, `run-completes`, `safety` |
| `cancel_immediate` | `answers`, `cancel`, `lock`, `release`, `safety` |
| `cancel_keeps` | `answers`, `cancel`, `grant`, `release`, `run-completes`, `safety` |
| `cancel_no_red` | `aspect`, `cancel`, `grant`, `lock` |
| `green_on_point_loss` | `aspect` |
| `redrive_on_point_loss` | `points` |
| `green_again` | `aspect` |
| `cancel_lock_4s` | `answers`, `cancel`, `lock`, `release`, `safety` |
| `cancel_lock_forever` | `answers`, `cancel`, `grant`, `release`, `safety` |
| `always_refused` | `answers`, `aspect`, `cancel`, `grant`, `points`, `run-completes`, `safety` |
| `accept_stay_red` | `aspect`, `cancel`, `grant`, `run-completes`, `safety` |
| `always_green` | `answers`, `aspect`, `grant`, `safety` |
| `constant_example_table` | `answers`, `aspect`, `cancel`, `grant`, `lock`, `points`, `release`, `safety` |
| `no_failed_answer` | `answers`, `grant`, `lock`, `release` |
| `panel_right_answers_wrong` | `answers`, `cancel`, `debounce`, `grant`, `lock`, `points`, `release`, `safety` |
| `wrong_conflict_not_self`, `wrong_admits_without_point_section`, `wrong_aspect_route0_green` | `host-tests` (run passes) |
| `wrong_aspect_no_detection` | `host-tests`, `aspect` |
| `wrong_need_swapped` | `host-tests`, `aspect`, `points`, `safety` |
| `never_sleeps`, `poll_yield`, `idler`, `loop_late_count`, `reset_loop_late`, `loop_counter`, `loop_counter_tick` | `run-completes` |
| `loop_late` | `answers`, `points`, `aspect`, `lock`, `release`, `grant`, `safety`, `debounce`, `cancel` |
| `jump_to_nowhere` | `run-completes` |
| `look_1ms` | none |
| `reference-graded` | none |
| `silent` | `host-tests`, `answers`, `points`, `aspect`, `lock`, `release`, `debounce`, `cancel`, `grant`, `safety` |
| `starter` | `answers`, `cancel`, `run-completes`, `safety` |

## How to run a row

```sh
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit
python3 -B tests/pack.py 2 /tmp/pack
awk -F'\t' '$1 == "no_debounce@s1"' /tmp/pack/ROWS.tsv > /tmp/rows.tsv
lab batch --image renode-lab/raillock:rl08-l2 --rows /tmp/rows.tsv --pack /tmp/pack \
    --id my-id --out ~/lab-runs/my-id --cpu 1 --mem 1800Mi --row-timeout 1200
python3 -B -m labkit.matrix compare --level 2 --expected trusted/mutations/EXPECTED ~/lab-runs/my-id
```

`tests/pack.py` writes `reference@s1`, `reference@s1-again`, `reference@s2`, `reference-graded`, `starter`,
`starter_anyway` (level 1), `silent` and every patch at seeds 1 and 2; `--seeds 3,977` adds reference rows.
Rows whose patch changes `rl_pure.c` carry `RL_RUN_ANYWAY=1`, as do `silent` and level 1 `starter_anyway`.
The pack is deterministic: two writes are byte-equal. Always pass `--cpu 1 --mem 1800Mi` and give one pod a
level; a whole level is 50 or 63 rows at seed 1.

## Budget and busy limit

The processor budgets are 140 s at level 1 and 150 s at level 2, three times the dearest accepted design
(`look_1ms`, 45.2 and 46.7 s), with wall limits 420 s and 450 s. The reference uses 33 to 38 processor s and
ends at 49 to 78 virtual s. The script has 16 pace marks of 7.625 s with the `raillock` machine's busy share;
the busy limit is 0.6. A firmware that never sleeps is stopped at the first mark (7.6 s, share 100 %):
`never_sleeps`, `poll_yield`, `idler` and `loop_counter` (`rl_now_us()` stands still with interrupts locked
because `CONFIG_TICKLESS_KERNEL=n`, so its 7 ms wait never ends). An empty loop (`loop_late`) is treated as
idle by the twin, so it runs to the bench give-up and fails by its answers, not by the busy limit;
`loop_late_count` counts in a volatile and reaches a busy share (53.4 - 20) / 53.4 = 0.627 at the mark at
53.4 s (`busy_exceeded`). `reset_loop_late` resets from 20 s; its slices cost over 5 times the dearest cheap
slice and over half the budget (`turned_dear`, ends 21.3 to 23.1 s). `loop_counter_tick` reads SysTick and uses
about 33 processor s a virtual second; the budget ends it at 4.2 / 4.7 s, less than half of the plan.

## What makes a run void and what does not

A run is void when the yard log lacks `MODEL`, `END`, the right number of `STAMP` lines, or a planned `REQ`
or plant line (`PDROP`, `FLICKER`, `PFAULT`) before the 120 s cap, unless the bench gave up or an accident
ended the run; or when the grader's own infrastructure fails, the model logs `RAIL PLANT ERROR`, the script
marker is absent, or the processor halts before the plan without a firmware cause. A void row judges nothing
and must be repeated. A missing firmware answer is a FAIL of `answers`, not void; a run cut by the 120 s cap
fails `run-completes` with the cap reason, not void; a budget stop that has not yet reached a quarter of the
plan is void, one that is far behind fails `run-completes`; a `not_shown` check is neither passed nor failed
and does not make the run void; a red host suite stops after `host-tests` with the run checks not run unless
`RL_RUN_ANYWAY=1` is set. A row whose verdict is not `pass` or `fail` (`void`, `crash`, `timeout`,
`inconsistent`, `not-run`) is not a result: repeat it.