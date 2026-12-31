# TimeCage, level 1: priorities, analysis and the grid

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

## What to build (level 1)

1. **Refuse a table that cannot be scheduled.** The bench shows one or two bad tables before the
   good one. For each table report, with `cage_analysis(order, resp_us, ok)`, the priority order
   (`order[0]` is the job of highest priority), each job's worst-case response time in microseconds
   (indexed by job number) and the verdict. The next table appears after you report `ok = false`;
   `cage_table_next` returns true when it has read a new one. No job may run before an accepted
   table and `cage_start()`.
2. **Deadline-monotonic priorities:** the job with the shorter relative deadline has the higher
   priority. Deadlines of a table are distinct. Ordering by period is wrong: every table has a job
   whose short deadline makes it more urgent than its period says.
3. **Response time:** `R = C + sum over higher priority jobs j of ceil(R / T_j) * C_j`, with
   `C = budget * step_us`. Iterate until `R` stops changing; once `R` passes the deadline report
   `SCHED_MISSES` for that job and the verdict false.
4. **The grid.** `cage_start()` returns `t0`, the tick two ticks after the call. Release `n` of job
   `j` is due at tick `t0 + n * period[j]`, for every `n` from 0. Announce a release with
   `cage_begin(j, n)` and then do its steps.

## The limits

| requirement | limit | where the number comes from |
|---|---|---|
| no step of a release before it is due | at most 400 us early | the kernel clock runs a little fast against the bench: 204 us in 20 s, and a time stamp may be one step early |
| while a release is due and unfinished, the processor is not without a step | at most 500 us | one tick: what a relative sleep loses in every period |
| every release runs exactly once, to `CAGE_DONE`, and no step is asked after it | exact | |
| every release completes within its relative deadline | D | the table |
| while a higher priority job is due (500 us after its grid time) and unfinished, lower priority steps that complete | at most 1 | the step that was already running |
| useless accesses (steps after done, repeated reports) | at most 2000 | a job or report that spins floods the bench |

## Pure functions (`src/sched_pure.c`)

| function | examples |
|---|---|
| `sched_dm_order` | deadlines `{48,30,130,240}` -> `{1,0,2,3}`; `{40,80,60,400}` -> `{0,2,1,3}`; `{200,100,50,25}` -> `{3,2,1,0}` |
| `sched_response_times` | periods `{24000,40000,90000,200000}`, deadlines `{24000,15000,65000,120000}`, order `{1,0,2,3}`: costs `{5000,5500,7000,13000}` -> `{10500,5500,17500,35500}`; `{5000,9000,7000,13000}` -> `{14000,9000,21000,39000}`; `{12000,5500,7000,13000}` -> `{17500,5500,36500,67000}`; all schedulable |
| `sched_release_tick` | `(t0=1000, period=48, n=0)` -> 1000; `(1000,48,3)` -> 1144; `(12,400,7)` -> 2812 |
| `sched_next_index` (first release due later than `now`) | `t0=1000`, period 48: now 1000 -> 1; 1047 -> 1; 1096 -> 3 |

`sched_release_owed` and `sched_window_push` belong to level 2.

## What happens in a run

The run is 20 virtual seconds: first the refused tables and their analyses, then the accepted one,
`START`, and after that the releases of the four jobs until the bench ends the run.

## How it is graded

Each evaluation builds your two files, runs the host suite and flies **two** drawn runs; a check
passes only if it passes in both. A red build or host suite ends the evaluation before the runs.

A run may use 60 s of processor time on the grading machine; the reference has needed up to 18.7 s.
At every tenth of a run the grader also reads how much of the time so far the simulated processor was
busy: above 90 % the run is stopped and fails. The reference is busy about 54 % of the time;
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
| `run-completes` | 1 | the run reaches its end without a flood and within its processor budget |

Each failing check names the job, the release, what was measured and the limit. When several fail, read `analysis` first, then `release-once`: a wrong order or a job that never starts breaks the rest.

## Run it

`bash tests/run.sh` runs the worked examples on your machine. **Run** in the IDE builds and grades
(`docker compose run --rm digital-twin`, with `LAB_LEVEL=1` for the images).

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
| `FLOOD` | too many useless accesses; the bench stops logging |
| `END` | the bench ended the run |
