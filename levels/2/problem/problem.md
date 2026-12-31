# TimeCage, level 2: budgets, reports and the emergency table

## The bench and your firmware

The oven controller is one STM32F4 (Zephyr, a tick is 500 us). It runs four periodic jobs: sensor
read, heater control, alarm scan, status report. The work of a job is given: you call
`cage_step(job)` until it returns `CAGE_DONE`. One step takes about 50 us of processor time. You
decide **when** each job runs.

You write two files, `src/sched.c` and `src/sched_pure.c`. Every other file is given and is
replaced by the grader's own copy before the build. The interface is in `include/cage.h` and
`include/sched.h`. Job numbers are 0..3; which role has which number is drawn for every run.

For each job the table (`cage_table_next`) holds its period and relative deadline in ticks and its
execution budget in steps of `step_us` microseconds.

## What is new at level 2

You start from a level 1 solution. Jobs now overrun, and the controller has two tables. Level 1's
requirements still hold. A step may block (`cage_step` may sleep), so one execution context for all
jobs cannot pass.

1. **Budget.** A release that would not finish within its budget is cut: it gets at least its budget
   and at most its budget + 10 steps (one tick), and is then given up. A release that finishes within
   its budget is never cut: some use exactly the budget.
2. **Report** each cut release once, with `cage_overrun(job, n)`, at most 500 us after the cut (time
   in which higher priority jobs ran does not count). No other overrun report.
3. The cut job's **next release** runs on its grid as usual.
4. The **critical job** (`critical` in the table) meets every deadline while others overrun.
5. **Emergency table.** When `k` overruns lie within `window_ticks` of each other (both ends
   included), or on command 1, the emergency periods (`emerg_ticks`, 0 = the job is dropped) apply to
   releases due from then on. The grid does not move: release `n` still counts on the normal period.
   A release due more than one critical period after the trigger must follow the new table; one due
   within 1 ms before the trigger may follow either; a release already made runs to its end. No
   change without a trigger.
6. **Return.** On command 0 the normal table returns, within the same bound, and the overrun count
   is cleared.
7. **Missed deadline.** A release that completes after its deadline, and was not cut, is reported
   once with `cage_miss(job, n)`, no earlier than its deadline and no later than 1 ms after it
   completes. No other miss report. The bench makes one job late by a step that sleeps.

The command arrives in an interrupt: the given `main.c` connects it to `sched_on_command(mode)`.

## The limits of level 2

| requirement | limit | where the number comes from |
|---|---|---|
| steps of a cut release | budget to budget + 10 | one tick of 500 us, how late a timer-based cut can be |
| overrun report after the cut | 500 us | one tick |
| change of table | releases due later than one critical period after the trigger | a change may wait for a release of the critical job |
| miss report | deadline to completion + 1 ms | two ticks |
| level 1's limits | unchanged; after a sleeping step the 500 us count from 1 ms past its asked end | a sleep ends up to two ticks late |

## Pure functions new at level 2

| function | examples |
|---|---|
| `sched_release_owed(period, mode_period, n)` | does release `n`, counted on the normal period, run under a table with this period: `(80,160,3)` -> false; `(80,160,4)` -> true; `(400,0,7)` -> false |
| `sched_window_push(w, now, window, k)` | remember an overrun; true when `k` lie within `window`: with window 200000 us and k=3, overruns at 1.00, 1.05, 1.30, 1.34, 1.39 s leave 1, 2, 1, 2, 3 in the window and only the last returns true |

## What happens in a run

The run is 20 virtual seconds. The seconds are drawn, the order is this: a single overrun; a burst of
`k - 1` overruns (the table must not change); a burst of `k` overruns (emergency table) and one more
overrun inside the emergency; command 0; one overrun; later command 1 and an overrun; command 0 and
an overrun. A step of the status job sleeps past its next release twice.

## How it is graded

Each evaluation builds your two files, runs the host suite and flies **two** drawn runs; a check
passes only if it passes in both. A red build or host suite ends the evaluation before the runs.

A run may use 50 s of processor time on the grading machine; the reference has needed up to 15.7 s.
At every tenth of a run the grader also reads how much of the time so far the simulated processor was
busy: above 90 % the run is stopped and fails. The reference is busy about 56 % of the time;
firmware that sleeps between releases stays below the limit. A run stopped at the processor time
before the first of those readings fails: some loops that never sleep slow the emulation that much.
Stopped later, it fails when your processor was found busy and less than half of the run was done;
otherwise it is not judged: the grading machine was probably busy, so run it again.
A run also ends at once, and fails, when your code jumps to an address
where the chip has neither RAM nor flash; the report names the address.

| check | points | what it asks |
|---|---:|---|
| `build` | 1 | your two files build with the given ones |
| `host-tests` | 1 | the pure functions return the stated values (the grader runs more cases than you see) |
| `trusted-inputs` | 1 | your build changed nothing of the grader |
| `analysis` | 3 | every table analysed as stated, then `START` |
| `release-once` | 3 | every release exactly once, never early |
| `release-latency` | 2 | no idle processor while a release is due |
| `deadline` | 3 | every release within its deadline |
| `priority` | 3 | deadline-monotonic pre-emption |
| `critical-deadline` | 4 | the critical job never misses |
| `budget-cut` | 3 | cut at the budget, and only then |
| `overrun-report` | 2 | each cut reported once |
| `mode-change` | 3 | the emergency table |
| `mode-return` | 2 | and back |
| `miss-report` | 2 | late releases reported |
| `run-completes` | 1 | the run reaches its end without a flood and within its processor budget |

Each failing check names the job, the release, what was measured and the limit. When several fail, read `budget-cut` first, then `critical-deadline`: an uncut overrun breaks the rest.

## Run it

`bash tests/run.sh` runs the worked examples on your machine. **Run** in the IDE builds and grades
(`docker compose run --rm digital-twin`, with `LAB_LEVEL=2` for the images).

## The bench's log

The report's output directory holds `oven.log`: `<time in us> <event>` lines.

| line | meaning |
|---|---|
| `TABLE n` | table `n` is now on the registers |
| `AN n order= r= ok=` | what you reported for table `n` |
| `START` | you wrote the start; the grid origin is 1000 us later |
| `B job n` | you announced release `n` |
| `S job n k` | step `k` of that release is done |
| `X job n` | a step asked for a release that was done |
| `BAD job n` | a wrong answer |
| `OVR job n`, `MISS job n` | your overrun and miss reports |
| `BLOCK job n until` | this step sleeps until that time |
| `CMD mode` | the bench's command |
| `FLOOD` | too many useless accesses; the bench stops logging |
| `END` | the bench ended the run |
