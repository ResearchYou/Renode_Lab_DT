# TimeCage, level 3: the stuck job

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

## What is new at level 3

You start from a level 2 solution. An overrun is now a release whose step **never returns**: your
job cannot count its way out of it. Level 2's requirements still hold, on a new draw of tables with
budgets of whole ticks.

**The band, in ticks.** A release that uses at most its budget minus one tick is never cut; a release
that never returns is cut at most three ticks after its budget is used.
This replaces level 2's "budget to budget + 10 steps". Where the numbers come from: a tick is the
grain in which time passes for the kernel, the time a job has used also holds the kernel's own cost,
and a cut that waits for several ticks would let the critical job be late.

1. Nothing of a cut release runs afterwards.
2. The cut is reported once, as an overrun (`cage_overrun`), and counts for the window and the change
   of table like any other.
3. The cut job's next release runs exactly once on its grid, and so do all later ones.
4. The critical job never misses. The job that carries the run's overruns is drawn, and each of the
   two other non-critical jobs has one stuck release as well: a budget enforced on one job only is
   not enough.

**The lab's kernel** stops a firmware that reads a thread's run-time statistics in an interrupt
handler, and prints on the console:

```
TIMECAGE: thread runtime statistics read from an interrupt, which corrupts them; read them from a thread. Stopped.
```

(On real Cortex-M hardware such a read can return nonsense without saying so.) The first failing
check of the report quotes the line.

It also stops a firmware that creates a thread in an interrupt handler (create it from a thread), and prints
`TIMECAGE: thread created in an interrupt handler, which the kernel does not allow; create it from a thread. Stopped.`
The report quotes that line the same way.

## What happens in a run

The run is 20 virtual seconds. The seconds are drawn, the order is that of level 2, with stuck
releases as its overruns: a single one; a burst of `k - 1`; a burst of `k` and one more inside the
emergency; command 0; one; command 1 and one; command 0 and one. A step of the status job sleeps past
its next release twice, and near the end two more jobs get stuck once each.

## Pure functions

Level 3 adds none; the host suite runs level 2's.

## How it is graded

Each evaluation builds your two files, runs the host suite and flies **two** drawn runs; a check
passes only if it passes in both. A red build or host suite ends the evaluation before the runs.

A run may use 80 s of processor time on the grading machine; the reference has needed up to 29.3 s.
Level 2's limit on how busy the simulated processor is does not apply here: a stuck job keeps it busy
until it is cut. A run stopped at the processor time before half of its virtual time fails; one stopped
at half or later is not judged: the grading machine was probably busy, so run it again; if that
happens every time, your firmware keeps the processor busy somewhere.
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
| `stuck-cut` | 4 | a release that never returns is cut in its band |
| `run-completes` | 1 | the run reaches its end without a flood and within its processor budget |

Each failing check names the job, the release, what was measured and the limit. When several fail, read `stuck-cut` first, then `budget-cut`: the rest usually follows from them.

## Run it

`bash tests/run.sh` runs the worked examples on your machine. **Run** in the IDE builds and grades
(`docker compose run --rm digital-twin`, with `LAB_LEVEL=3` for the images).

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
| `SPIN job n count first` | `count` rounds of a step that does not return, from `first` to the line's time |
| `FLOOD` | too many useless accesses; the bench stops logging |
| `END` | the bench ended the run |
