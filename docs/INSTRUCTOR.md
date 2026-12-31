# TimeCage: instructor notes (three levels)

## Running and judging

One evaluation builds the two student files, runs the host suite and flies two drawn seeds of 20 virtual s. A check
passes only when it passes in both. Replay one seed with `TC_SEED=<n>` (set outside the participant's files); the
seeds of an evaluation are in `results.json` under `run.seeds`. `TC_RUN_ANYWAY=1` flies after a red host suite and is
for mutant packs only. The report shows the firmware's console; `oven.log` is the evidence.

A **void** and the time budget: below.

## Levels

| level | points | typed lines | reference's worst processor s | budget s | evaluation wall s (reference, graded) |
|---|---:|---:|---:|---:|---:|
| 1 | 18 | 61 | 18.7 | 60 | 62 |
| 2 | 34 | 80 | 15.7 | 50 | 62 |
| 3 | 38 | 73 | 29.3 | 80 | 95 |

Typed lines are `factory/personas/pace.py`'s count from the level's starter to its reference. The three accepted
level 3 alternatives are 74, 112 and 93 lines from level 3's starter.

## The untouched starter

`scenario.yaml` declares per level what a graded, untouched starter passes:

| level | baseline | points | why |
|---|---|---:|---|
| 1, 2 | `build`, `trusted-inputs` | 2 | the red host suite ends the evaluation before the run |
| 3 | `build`, `host-tests`, `trusted-inputs`, `analysis`, `run-completes` | 7 | level 3 adds no pure function, so the suite is green and the run is flown |

## Faults the grader catches

Each is a patch on the level's reference in [`trusted/mutations`](../trusted/mutations/EXPECTED), flown through the
judged image at seeds 1 and 2. The named check fails at both; most faults fail others too (EXPECTED).

| level | named check | faults |
|---|---|---|
| 1 | `release-latency` | `relative_sleep`, `one_tick_late`, `grid_from_boot` |
| 1 | `release-once` | `first_release_skipped`, `status_job_not_started`, `step_after_done` |
| 1 | `priority` | `priority_by_period`, `priority_reversed`, `priority_by_budget`, `one_thread_table_order`, `all_one_priority` |
| 1 | `analysis` | `rta_one_round`, `rta_without_own_cost`, `rta_floor`, `rta_period_order`, `unschedulable_accepted`, `utilisation_test`, `table_hard_coded` |
| 1 | `run-completes` | `job_never_yields`, `report_loop`, `busy_wait`, `analysis_loop`, `poll_yield`, `jump_to_nowhere` |
| 2 | `budget-cut` | `no_budget_enforcement`, `budget_as_wall_time`, `cut_at_deadline`, `cut_one_step_early` |
| 2 | `release-once` | `next_release_lost`, `late_release_skipped`, `late_release_run_twice`, `switch_restarts_threads` |
| 2 | `release-latency` | `next_release_shifted`, `switch_restarts_grid` |
| 2 | `overrun-report` | `overrun_not_reported`, `overrun_wrong_release` |
| 2 | `mode-change` | `window_never_expires`, `window_trips_one_early`, `overruns_never_trip`, `command_ignored`, `emergency_keeps_status`, `emergency_same_period` |
| 2 | `mode-return` | `never_returns` |
| 2 | `critical-deadline` | `emergency_drops_critical` |
| 2 | `miss-report` | `miss_not_reported`, `cut_reported_as_miss` |
| 2 | `run-completes` | `job_never_yields_l2`, `report_loop_l2`, `busy_wait`, `poll_yield`, `jump_to_nowhere` |
| 3 | `stuck-cut` | `counts_steps_only`, `flag_set_never_aborted`, `budget_enforced_on_one_job` |
| 3 | `budget-cut` | `cut_a_tick_early`, `cut_two_ticks_early`, `statistics_read_in_a_handler`, `ticks_without_the_extra_one`, `switch_hooks_without_the_extra_tick`, `cut_by_wall_time` |
| 3 | `release-once` | `aborted_never_created_again`, `created_again_at_the_same_release`, `created_again_one_release_late` |
| 3 | `overrun-report` | `cut_not_reported` |
| 3 | `run-completes` | `busy_wait`, `job_never_yields_l3`, `poll_yield`, `jump_to_nowhere` |

`created_in_the_interrupt_handler` (level 3, the thread created again in a timer handler) is stopped by the lab's
kernel at its first re-creation ([TRUSTED](TRUSTED.md)): the console says `TIMECAGE: thread created in an interrupt
handler, ...`, the first failing check quotes it, and every check of releases, cuts and modes fails.

Two faults of the matrix are right on the host and wrong on the board (`#ifdef __arm__` in `sched_pure.c`): the host
suite passes and a run check fails: `rta_floor_on_target` (level 1, `analysis`) and
`window_trips_one_early_on_target` (level 2, `mode-change`). They are not rows of the host model.

## The two kernel traps

A student who sees a `TIMECAGE:` line used something the lab's kernel forbids: runtime statistics read in an
interrupt handler, or a thread created in one. Both move to a thread. Neither is a platform fault.

## Caught on some plans only

`tick_charge_plus_one_tick` (ticks charged to the interrupted thread, one extra) is not an accepted design and is
caught by `budget-cut` only on some plans: 4 of 10 seeds on the twin (tc08-p5), 8 % of plans in the host model. It
passes at seeds 1 and 2 through the image. The model's share is not a student's odds.

## A void, and what fails by time

A **void** (exit 3) means the platform did not judge: wall limit, a run not started because less than 30 s of the
evaluation's 290 s were left (the node was slow), emulator crash, build stopped at 120 s, a missing trusted event, or
a stop at the processor budget that the kit does not count against the firmware (from half of the run on, or with
every busy share at or under the limit). Evaluate again; do not count it for or against the student.

Firmware fails by time in two ways, both told under `run-completes`:

- **Processor budget**, 60, 50 and 80 s a run: 3 times the reference's dearest run (18.7, 15.7, 29.3 s), up to the
  next 10 s; level 3's 90 s would not fit two runs and the build in 290 s. A `k_yield()` loop (`poll_yield`), level 3's
  `k_busy_wait()` loop (`busy_wait`) and an endless stream of reports (`report_loop`) end here before the first of the
  ten pace marks.
- **Busy limit**, 90 % at levels 1 and 2 (labkit 1.9.0): at each pace mark the simulated processor's busy share since
  the start is read. The reference is busy 54 and 56 % at its highest mark. A loop that reads the clock (`busy_wait`),
  an analysis that never ends (`analysis_loop`) and a job that never returns (`job_never_yields`) end at the first
  mark, 2.0 s, with the share in the text.

**Level 3 has no busy limit.** Its stuck job keeps the processor busy until the student's code cuts it, so the
commonest mistake of the level is a busy processor. With the limit on, its starter (level 2's solution) was stopped at
6.0 s and told only that it was busy; without it the run ends and `stuck-cut` names the release that was not cut.

A scheduler that waits in `k_usleep(100)` steps (`poll_sleep`) is accepted at every level (32.6, 27.0 and 39.2
processor seconds). `jump_to_nowhere` ends where it jumps: the bench takes away the memory that Renode's chip has and
the board has not, so the run aborts instead of sliding through zeros.

## Known weaknesses

- A level 1 solution at level 2 also fails `priority`: it sleeps until a tick that has passed when a release is late,
  which costs a tick each time.
