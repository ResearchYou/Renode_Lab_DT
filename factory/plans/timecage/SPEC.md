# TimeCage: a fixed-priority scheduler with overrun containment (design spec)

> **27 Dec, what tc03 changed.** Build step 1 ([tc02](#9-measured-assumed-unmeasured)) measured the platform, and this
> spec and `cage.py` now use those numbers in place of assumed ones. The grid starts two ticks after `START`. The draw never
> gives the worked example. A lower priority step is no longer counted within a step of the higher release's completion, and
> the wait after a sleeping step is counted from one tick past its asked end. A third level is added, "the stuck job": a
> step that never returns and must be cut from outside. The study was run again. Nothing has flown a reference.

> **27 Dec, after tc04 (reviewer).** The host model of record is now `trusted/model/cage.py` on branch `timecage/scenario`;
> the `cage.py` beside this file is frozen at hub commit `8d8407d2`. Known to be stale here: (1) section 6, level 1 rows 1, 5
> and 6 (`relative_sleep`, `priority_by_period`, `priority_reversed`) are caught for the wrong reason in the host model (one
> release a job; table refused), and every mutant is being audited (tc05); (2) "Margins", overrun report at level 3: 20 / 22 us
> with the corrected latency, not 156 / 345; (3) the stamp error was not seen in 3.9 million step intervals of the level 1
> reference (the model keeps 1 in 1000); (4) the three levels share one kernel configuration, level 3's options included
> (pre-emption extra 14 to 21 us instead of 10 to 17); (5) level 1 on the twin, 20 seeds: 20 of 20, completion over deadline
> 0.681, idle while due 5 us, early start 199 us, 43 + 46 typed lines.
>
> **27 Dec, after tc05 (reviewer).** Level 2 on the twin: 23 of 23 seeds, smallest margin 25.9 % (completion over deadline
> 0.741, seed 238). Level 3 with mechanism B (cut at budget plus one tick): 22 of 23; on seed 14 a behaving release was cut
> with one tick charged that it never ran (cause being measured, tc06). Stale below until tc06 reports: (6) "A plus a tick"
> is NOT an accepted solution: in four-job runs it cut behaving releases on 4 of 5 seeds; (7) B cut exactly at the budget
> cuts behaving releases too (13 of 23 seeds, up to 6 steps short), the reference adds one tick; (8) the cut distributions
> of section 3 come from two-job probes with budgets of 61 to 70 steps and do not describe four-job runs (B past the
> budget 4 / 17 / 18 steps on the twin, not at most 8); (9) typed lines 89 / 166 / 240 from empty files, not 91 / 151 /
> 188 to 204, and a solution with C is 263; (10) level 1 mutants 1, 5, 6 and `priority_by_budget` were repaired and every
> mutant has a test (`trusted/model/test_mutants.py`); no named share moved.
>
> **27 Dec, after tc06 (reviewer).** The tick of (7) is found: `k_thread_runtime_stats_get()` on the running thread, called
> from a timer handler that lands inside a context switch, adds the whole cycle counter (Zephyr 4.4.1 `kernel/usage.c`,
> `z_sched_thread_usage`, no test of `usage0`; the same in upstream main). The reference reads the statistics from its
> supervisor thread once a tick: 63 of 63 seeds, cuts 4 / 15 / 18 steps past the budget, never short, 222 typed lines.
> Open, tc07: level 3's worst completion over deadline is 0.759 (24.1 %), so level 3's draw goes to 0.66 of the deadline
> and the model learns the supervisor's cost and the four-job cuts. The rows this text needs are collected in the
> scenario tree's `docs/SPEC-DELTA-tc06.md` (and `-tc07.md` when it exists); they are carried in when tc07 reports.
>
> **27 Dec, after tc07 (reviewer).** Level 3 on the twin with the draw at 0.66 of the deadline: 63 of 63 seeds, smallest
> margin 35.6 % (completion over deadline 0.644, seed 913); the supervisor costs 12 us a tick. **Changed by the reviewer,
> being carried out as tc08:** (a) the allowance of R17 is ONE TICK (10 steps), not 4 steps: a cut at the tick where the
> measured time reaches the budget lands up to 6 steps before it (tc06-p4), so with 4 steps the most natural design
> failed 5 of 23 runs by one or two steps; with one tick it is an accepted alternative. (b) Level 3 mutants whose named
> check is below 1.000 in the study are not matrix rows; they are listed with their shares (`MARGINAL_L3`).
> (c) Every TimeCage build is made on the kernel with `trusted/kernel/usage_isr_trap.patch`: statistics read in an
> interrupt stop the firmware with a console line (the handler-reading design: 23 of 23 runs fail). Sections 3 to 6
> below still say 4 steps; the rows are in `docs/SPEC-DELTA-tc07.md` and `-tc08.md` of the scenario tree.
>
> **27 Dec, after tc08 (reviewer).** Carried out and proven on the twin: level 3 reference 62 of 62 seeds (smallest
> margin 28.8 %), B with the limit at the budget 23 of 23 (3 steps short at most on the twin, 6 in the model: 40 % to the
> tick), C plus a tick and C2 10 of 10; levels 1 and 2 on the patched kernel 23 of 23 with logs identical to tc05's.
> Level 3 has 14 required mutant rows (named check on every plan) and one design caught on some plans only
> (`tick_charge_plus_one_tick`). An evaluation will fly two drawn seeds (tc09), not one. `docs/SPEC-DELTA-tc08.md` of the
> scenario tree holds every row sections 1 to 6 need and replaces the two earlier delta files.
>
> **27 Dec, after tc10 (reviewer).** On the judged images (`tc10c-l1..3`): reference 20 of 20 seeds a level, smallest
> margins 32.5, 33.5, 38.9 % (completion over deadline); 63 mutant patches at seeds 1 and 2, every named check of
> the model's rows failing at both seeds but one. `created_in_the_interrupt_handler` passes every check: Zephyr's
> `k_thread_create` forbids it only by an assertion, and the build has none. Decision: the lab's kernel gets a second
> trap (`trusted/kernel/thread_create_isr_trap.patch`) that stops such a firmware with a line the statement quotes;
> `prj.conf` stays without `CONFIG_ASSERT`. `mode-return` now fails when the emergency table was owed and never
> run. Processor budgets are 50, 50, 80 s (three times the reference's worst); a run has no wall floor and the
> evaluation is void when less than 30 s is left. Declared baseline per level is what the graded starter scores.
> Mutants live in `trusted/mutations/l1..3/` under the model's names; accepted alternatives of levels 1 and 2 are
> whole `sched.c` files in `reference/alternatives-l1/`, `-l2/`.

Branch `dev/timecage-spec`; scenario branch when built `stm32f4/timecage`; candidate C5 of
`../CANDIDATES-S3.md`. Status: spec. One STM32F4 machine, one trusted C# model (`OvenBench.cs`, built
in build step 1). Host model [`cage.py`](cage.py), tests [`test_cage.py`](test_cage.py). Numbers are from
`python cage.py --runs 1000` (seeds 1..1000) and `--first 50001`; "spike" is
`../../spikes/timecage-probe/README.md`; "tc02" is build step 1 on branch `timecage/scenario` (`docs/TRUSTED.md`, runs
`tc02-*`). Only tc02's model and probes have run in Renode.

The design is fixed by the task brief D1 to D9. Four points were bent; they are listed at the end.

## 1. Story, goals, what the student writes

A laboratory oven controller (STM32F4 Discovery, Zephyr 4.4.1) runs four periodic jobs: sensor
read, heater control law, alarm scan, status report. Each has a period, a relative deadline and an
execution budget from a table the bench publishes at boot. The control law sometimes runs away.
The alarm scan must still meet its deadline; the runaway release must be cut and reported; after
repeated overruns, or on the bench's command, the controller runs an emergency table and comes back.

Learning goals:
1. deadline-monotonic priorities and why ordering by period is wrong when a deadline is short;
2. response-time analysis, and refusing a table that does not pass it;
3. periodic release on an absolute grid (a relative sleep drifts one tick a period, spike sk01 Q4);
4. pre-emptive threads with priorities taken from data;
5. execution budgets, overrun containment and honest reporting;
6. a mode change that loses no release of the critical job;
7. (level 3) cutting a job that never comes back: accounting of consumed processor time, aborting a
   thread and creating it again without losing its place on the grid.

The work of a job is not written by the student: the job body calls the given `cage_step(job)`
until it returns `CAGE_DONE`. The student writes the pure functions of section 7
(`src/sched_pure.c`, host suite) and one scheduler file (`src/sched.c`).

Typed lines. Levels 1 and 2 are counted from [`sketch_sched.c`](sketch_sched.c) (C written for this count only, never
compiled; non-blank, non-comment lines, 151 in all). Level 3's mechanism is counted from tc02's probes (`mech_*.c`,
supervisor, timer and create included, without the probe frame): 37 (A), 43 (B), 44 (C2), 53 (C) lines.

| File | L1 | L2 adds | L3 adds | Content |
|---|---:|---:|---:|---|
| `src/sched_pure.c` | 45 | 28 | 0 | order, iteration, release arithmetic; L2 owed test, window |
| `src/sched.c` | 46 | 32 | 37 to 53 | analysis, threads, absolute sleep; L2 budget, reports, mode, miss; L3 cut and create again |
| total, from the bare starter | **91** | **151** | **188 to 204** | every level is under 250 even from the bare starter |

## 2. Topology and the model

```
  STM32F4 (participant sched.c + given main.c, cage.c)  <-- registers, nvic@62 -->  OvenBench.cs
                                                                                   writes oven.log
```

`OvenBench.cs` is a memory-mapped C# peripheral (the pattern of UndaVerde's `SignalHead.cs` and the
spike's `PinLog.cs`; it syncs CPU time before stamping). It owns the plan of the seed and never
shows the seed. It releases nothing: it publishes and records.

| Registers | Dir | Content |
|---|---|---|
| `TABLE_SEQ`, `PERIOD[4]`, `DEADLINE[4]`, `BUDGET[4]`, `EMERG[4]`, `CRITICAL` | R | the table: ticks, steps, emergency period in ticks (0 = dropped), critical job number |
| `STEP_US`, `WINDOW_K`, `WINDOW_TICKS` | R | nominal step time (50), overrun limit |
| `AN_ORDER`, `AN_R[4]`, `AN_OK` | W | the firmware's analysis; writing `AN_OK` closes it; 0 makes the model show the next table |
| `START` | W | the grid origin |
| `BEGIN[j]` | W | release index n of job j begins |
| `ANSWER[j]` / `TOKEN[j]` | W / R | the step chain |
| `OVERRUN[j]`, `MISS[j]` | W | reports, value = release index |
| `MODE`, `IRQ_ACK` | R / W | the bench command; the model raises nvic@62 when it changes |
| `BUS_WAIT[j]` | R | microseconds the given step must sleep (section 4, bus timeout), else 0 |
| `SPIN[j]` | W | level 3: one round of a step that never returns |

**Token.** For step k of release (j, n) the model computes `x = H(key, j, n, k)` (k from 0) with a secret key
drawn from the seed, and offers it in `TOKEN[j]`. `cage_step` runs a fixed loop of `STEP_ITERS`
(1000, 50 us median and 56 at most, tc02-meas1) multiply-xorshift rounds over x and writes the
result to `ANSWER[j]`; the model recomputes it, logs the step and only then offers the next token,
with bit 31 set when the release is complete. The firmware cannot predict a token (no key) or skip
the loop (the chain has no shortcut: computing the answer costs the loop). One call is one write
and one read. Flag bits of the token tell the given `cage_step` to read `BUS_WAIT` first, or (level 3) that this step
never returns: it then runs the same loop and writes `SPIN[j]` for ever. `cage.py` holds the chain (`key_of`, `token`,
`mix`), copied from tc02's `chain.py` and tested on its flown vectors.

**Log lines** (`oven.log`, `<t_us> <EVENT> ...`):

| Line | Written when | Whose event |
|---|---|---|
| `MODEL timecage 1 step_us=50` | reset | trusted |
| `TABLE <seq>` | reset (seq 0), and after each refusal | trusted |
| `CMD <mode>` | the command timer fires | trusted |
| `END` | the model's 20 s timer | trusted |
| `AN <seq> order= r= ok=` | `AN_OK` written | firmware |
| `START` | `START` written | firmware |
| `B <job> <n>` | `BEGIN` written | firmware |
| `S <job> <n> <k>` | a correct answer: step k (from 0) done | firmware |
| `SPIN <job> <n> <count> <first_us>` | a run of spin rounds, written before the next line of another kind; its time is the last round's (level 3) | firmware |
| `BAD <job> <n>` | a wrong answer | firmware |
| `X <job> <n>` | a step asked for a completed release | firmware |
| `BLOCK <job> <n> <until_us>` | the step that must wait on the bus | firmware-triggered |
| `OVR <job> <n>`, `MISS <job> <n>` | report written | firmware |
| `FLOOD` | more than 2000 useless accesses (X, repeated reports) or 500 000 lines; logging stops | firmware |

A reference run is about 185 000 to 208 000 lines, about 4 MB (tc02-meas1, meas2). Two step lines may carry one time: a
stamp one step early next to a 100 us quantum edge (12 of 16 603 intervals of one seed, tc02-meas2).

## 3. Interface and requirements

Build: `prj.conf` is the harness's (`CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`,
`CONFIG_TICKLESS_KERNEL=n`; section 7 lists what level 3 needs). All table times are whole ticks, so there is no rounding
of periods. Release n of job j is due at `t0 + n * period[j]`, n counted on the normal period in both tables.

**The grid origin.** The given `cage_start()` waits for a tick, writes `START` and returns `t0`, the tick **two ticks
later**. The validator takes its origin from the `START` line (its time plus 1000 us), and release 0 is held to the same
limits as every other release. It is two ticks and not zero because an absolute sleep to the tick in progress waits for
the next one: with `t0` at the current tick, release 0 of a natural design started 494 to 496 us after `START` (tc02-meas1),
within one step of the 500 us idle limit. With one tick, the job threads would have to be created within the rest of it.

Obligatory for every design: take everything from the registers; announce each release with
`cage_begin` and do its work only with `cage_step`; the requirements below. Free: how a release
waits (absolute sleep, timer and semaphore, one dispatcher), how execution is accounted (counting
steps, thread runtime statistics, a timer corrected for preemption), how the table change is
scheduled inside its bound. From level 2 one given step sleeps, so a design with one execution
context for all jobs cannot pass level 2 (the statement says that a step may block).

The pre-emption rule is judged on priorities: **deadline-monotonic** (shorter relative deadline,
higher priority). Deadlines of a table are distinct, so there are no ties.

In the table: margin = (limit - reference worst) / limit, worst over both seed bases; the values are in section
"Margins". Levels add up: level 3 judges everything of level 2 on its own draw, with R16 to R19 in place of R8.

| # | L | Requirement | Limit | Source of the number | Margin (class) |
|---|---|---|---|---|---|
| R1 | 1 | Every release starts on its own grid: no step earlier than 400 us before it is due; while a release is due and incomplete the processor is never without a step for more than 500 us (after a sleeping step: from 1 ms past its asked end) | 400 us; 500 us | one tick (500 us), which a relative sleep loses each period (sk01 Q4); 400 us covers the kernel clock that runs fast by 10 000 to 10 215 ppb (204 us in 20 s, tc02) and a stamp 50 us early; a sleeping step ends 500 to 999 us late (tc02-meas2) | early 37.5 %; idle 78.6 % |
| R2 | 1 | Every release runs exactly once and to completion: each step once, none after `CAGE_DONE`, no wrong answer | exact | the model's counts | counted |
| R3 | 1 | Every release completes within its relative deadline | D | the drawn table; R_i <= 0.70 D_i by construction | 29.5 % (L1); varies with the draw |
| R4 | 1 | While a released job of higher priority is due (500 us after its grid time) and incomplete, at most one step of a lower priority job completes | 1 step | the step that was running | counted |
| R5 | 1 | The firmware reports for each presented table the priority order, each job's worst-case response time in us (R = C + sum ceil(R/T_j) C_j over higher priority; C = budget x `STEP_US`; `0xFFFFFFFF` once R exceeds D) and the verdict | exact | response-time analysis | exact |
| R6 | 1 | A table that is not schedulable is refused; no job runs before an accepted table and `START` | exact | 1 or 2 such tables are shown first, on every seed | exact |
| R7 | 1 | The run is not flooded: no job body or report spins | 2000 useless accesses | the reference makes none | counted |
| R8 | 2 | A release that reaches its budget without being done is cut: at least budget and at most budget + 10 steps | 10 steps | one tick of 500 us: a timer-based budget can be that late | 100 % (counted) |
| R9 | 2 | Each cut release is reported once with its job and index; no other report | 500 us after the cut, higher priority steps not counted | one tick | 89.8 % |
| R10 | 2 | The cut job's next release runs on its grid (R1, R2 apply) | as R1, R2 | | as R1 |
| R11 | 2 | While other jobs overrun, every release of the critical job meets its deadline | D | the draw keeps R <= 0.70 D with the overrunner at budget + 10 | 25.7 % (as R3 at L2) |
| R12 | 2 | On the K-th overrun whose cuts lie within W, or on command 1, the emergency table applies to releases due from then on; releases due later than one critical period after the trigger must follow it; one due within 1 ms before the trigger may follow either. Releases already made run to completion. No change without a trigger | one critical period (80 to 120 ms) | lets a design switch at a critical release | 99.8 % (quantised) |
| R13 | 2 | Across a change no release of the critical job is lost or late | exact | R2, R11 | as R3 |
| R14 | 2 | On command 0 the normal table returns (same bound) and the overrun count is cleared | as R12 | | 100 % |
| R15 | 2 | A release that completes after its deadline (and was not cut) is reported as missed once, at its deadline at the earliest and 1 ms after completion at the latest; no other miss report | 1000 us | two ticks | 95.0 % |
| R16 | 3 | A release whose step never returns is cut at most U = 3 ticks (1500 us, 30 steps of work or spin) after its budget is consumed | 30 steps | tc02 probe3, probe4: at most 8 (B, C2), 17 (A plus a tick), 18 (C plus a tick) steps past the budget | 73.3 %; 40 % for C plus a tick (measured spread) |
| R17 | 3 | A release that behaves is never cut. It consumes at most its budget less 4 steps (200 us), and the budget includes the kernel's own cost; a stuck release is not cut before that point either | 4 steps | the accepted mechanisms were seen at most 2 steps early (tc02) | 50 % (measured spread) |
| R18 | 3 | After the cut nothing of that release runs; the cut is reported once as an overrun | 0 spin rounds after the report; report as R9 | tc02: 0 spins after the cut in every row | 31.0 % on the report; 0 spins (counted) |
| R19 | 3 | The cut job's next release runs exactly once on its grid; the critical job never misses; these overruns count for the window and the mode change as level 2's do | as R2, R11, R12 | | as those |

**Why 4 steps and 3 ticks.** Allowance: a mechanism that charges tick or interrupt time to the thread was seen cutting up
to 2 steps early (B, A plus a tick), so 4 steps keep a margin of 50 %. A mechanism that cuts a whole tick early (A as first
written: 2 to 11 steps early at a budget of 7 ticks) then cuts releases that behave. Level 3's budgets are whole ticks, so
it is early on every seed. U: the largest measured maximum over budgets of 61, 65 and 70 steps is 18 steps, so a 25 %
margin needs U >= 24 steps and U = 3 ticks (30 steps) is the first whole number of ticks. Margins: B and C2 73 %, A plus a
tick 43 %, C plus a tick 40 %. U = 2 ticks would leave B and C2 60 % but A plus a tick 15 % and C plus a tick 10 %. It
would reject those two, and wrongly: their extra is the tick rounding of a correct accounting, not a budget that is not
enforced. A and C without the extra tick are rejected by R17, rightly: they cut work that stayed inside its budget.

R15 is judgeable on every seed because of the bus timeout (section 4): a correct design cannot
avoid that miss.

## 4. Stimulus

`TC_SEED` draws; the firmware never sees it. One run of 20 virtual s at each level (D1). Each level has its own draw.
The draw never produces the worked example's table (periods, deadlines and budgets of section 7's examples).

| Draw | Range |
|---|---|
| job numbers | the four roles (sensor, control, alarm, status) permuted |
| sensor | T 20, 24, 28 or 32 ms, D = T; budget 3 to 7 ms |
| control | T 36, 40, 45 or 48 ms; D 0.5 to 0.85 of the sensor's T; budget 0.40 to 0.65 of D, more than D minus the sensor's budget |
| alarm (critical) | T 80, 90, 100 or 120 ms; D from max(sensor D + 4 ms, T/2) to 0.8 T; budget 4 to 10 ms |
| status | T 200, 240 or 300 ms, D = 0.6 T; budget 8 to 20 ms |
| emergency table | control at 2 T, status dropped, others unchanged |
| steps of a release | 70 to 100 % of the budget (10 % of releases exactly the budget, release 0 always); at level 3 the top is the budget less 4 steps |
| bad tables | 1 or 2: the good one with one budget raised until the iteration fails, utilisation below 0.97 |

Rejected and redrawn: a table where ordering by period would pass (`C_sensor + C_control <=
D_control`), where ordering by budget equals the deadline order, where any response time exceeds
0.70 D (also with the control budget 10 steps longer), or where the one-round or the floor iteration
gives the right answer. So: every table has a job with D < T whose priority the period order gets
wrong, and the critical job is slower and lower in priority than the job that overruns.

Level 2 adds, per seed (K 3 or 4, W 200, 250 or 300 ms):

| Time (s) | Event |
|---|---|
| 0.6..0.9, 3.2..3.5 | one overrun of the control job (a single one) |
| 1.9..2.2 | K - 1 consecutive overruns: must not change the table |
| 4.6..5.4 | K consecutive overruns, the last one cut while the alarm release waits: emergency |
| +0.8..1.2 after the burst | one overrun inside the emergency |
| burst + 1.8..2.5 | command 0 (return) |
| +0.9..1.4 | one overrun |
| 11.5..12.5 | command 1; one overrun 0.6..1.2 s later |
| +2.0..3.0 | command 0; one overrun 0.7..1.0 s later |
| 1.1..1.6 and last return + 1.4..2.0 | bus timeout of one status release: its first step sleeps until 3 to 8 ms after the job's next release |

An overrunning release needs budget + D_alarm to budget + 1.3 D_alarm (in steps): without a cut the
alarm scan misses. The bus timeout is a `k_sleep` inside the given `cage_step`: it costs no
processor time and no budget, only the status job is late, and the next status release must still
run (a design that skips or doubles a late release is seen).

**Level 3** draws its own table and the same schedule, with these differences:
- every budget is a whole number of ticks (a multiple of 10 steps);
- the response-time bound R <= 0.70 D holds also with the sensor's budget, or the control job's, 30 steps longer;
- the job that carries the schedule's overruns is drawn: sensor or control;
- an "overrun" is a release whose step k (drawn from 1 to budget - 5) never returns;
- each of the two other non-critical jobs has one stuck release as well (at 17.0..17.4 s and 18.2..18.6 s), so that a
  budget enforced on one job only is seen on every seed. The critical job is never stuck.

## 5. Levels, checks and evidence

The validator reads `oven.log` and the plan only. It never needs one interval between two neighbouring lines to be
right to better than a step: pauses under 60 us are not measured, and R4 stops counting one step short of a release's end. The firmware cannot write the log; it controls
only which registers it accesses and when. UART is for the student, not for the grade.

| Check | L | Group | W | Requirements | Line kinds read | Participant can write? |
|---|---|---|---:|---|---|---|
| `build` | 1/2/3 | build | 1 | | compiler | no |
| `host-tests` | 1/2/3 | build | 1 | pure functions of R4, R5, R12 | host suite raw values (`labkit.hostjudge`) | weight 1, in-process forgeable |
| `analysis` | 1/2/3 | functional | 3 | R5, R6 | `TABLE`, `AN`, `START`, first `S` | the values only; judged against the model's table |
| `release-once` | 1/2/3 | functional | 3 | R2, R10, R13, early half of R1 | `B`, `S`, `X`, `BAD` | only by doing the work |
| `release-latency` | 1/2/3 | functional | 2 | R1, R10 | `START`, `S` | no (model time) |
| `deadline` | 1/2/3 | functional | 3 | R3 | `S` | no |
| `priority` | 1/2/3 | functional | 3 | R4 | `S` | no |
| `critical-deadline` | 2/3 | safety | 4 | R11, R13 | `S`, `CMD` | no |
| `budget-cut` | 2/3 | safety | 3 | R8; at level 3 R17 (no behaving release left unfinished) | `S` | no |
| `stuck-cut` | 3 | safety | 4 | R16, R17, R18 | `S`, `SPIN`, `OVR` | judged against the steps and spin rounds |
| `overrun-report` | 2/3 | functional | 2 | R9 | `OVR`, `S` | judged against the steps |
| `mode-change` | 2/3 | functional | 3 | R12 | `CMD`, `S` | no |
| `mode-return` | 2/3 | functional | 2 | R14 | `CMD`, `S` | no |
| `miss-report` | 2/3 | robustness | 2 | R15 | `MISS`, `BLOCK`, `S` | judged against the steps |
| `run-completes` | 1/2/3 | build | 1 | R7 | `END`, `FLOOD`, Renode rc 0, script end marker | the flood only |

Weights are the column; level 1 sums rows `build` to `priority` and `run-completes`, level 2 all but `stuck-cut`, level 3
all (37 points with `stuck-cut`).

Positive conditions: `release-latency`, `deadline`, `priority` fail when fewer than 95 % of the owed
releases started; `analysis` needs every `AN` and `START`; `miss-report` needs the late releases;
`mode-change` needs an emergency; `budget-cut` needs 95 % of the owed releases started and, at level 2, every drawn
overrun to reach its budget; `stuck-cut` needs every owed stuck release to have spun and been stopped inside its bounds. The
untouched starter and a firmware that does nothing fail every check that judges behaviour and pass
`run-completes` (contract section 3).

**Void and FAIL.** A trusted event that is absent makes the run void; a firmware event that is
absent is a FAIL.

| Check | Trusted events (absent: void) | Firmware events (absent: FAIL) |
|---|---|---|
| all | `MODEL`, `TABLE 0`, `END` | |
| `analysis` | `TABLE` | `AN`, `START` |
| `release-once`, `release-latency`, `deadline`, `priority` | `END` | `START`, `B`, `S` |
| `critical-deadline`, `mode-change`, `mode-return` | `CMD` (equal to the plan's) | `S` |
| `budget-cut` | `END` | `S` of the overrunning releases |
| `stuck-cut` | `END` | `S`, `SPIN` |
| `overrun-report` | `END` | `S`, `OVR` |
| `miss-report` | `END` | `S`, `MISS` (`BLOCK` needs the firmware's step: its absence is a FAIL) |
| `run-completes` | `END` (with Renode rc 0 and the script marker) | none; `FLOOD` is a FAIL |

A truncated log has no `END` and is void (tested).

**Gate items.** (a) 91, 151 and at most 204 typed lines (section 1), measured again in step 3. (b) The table above
goes into `docs/SCENARIO.md`. (c) EXPECTED from section 6, three levels, two seeds per row; the two
cost rows name `run-completes`. (d) No `__arm__` in any patch; the pure functions are the same on
host and target. (e) labkit 1.2.0 or newer, `infrastructure_error` on validator failures.
(f) `baseline` per level: `build`, `run-completes`. (g) Persona round after the gate. (h)
`docs/margins.json` from reference runs on the image; counted limits (R4, R8, R7) with their reason
and the accepted solutions; R16 and R17 against the accepted mechanisms. (i) `labkit.sandbox`, `trusted-inputs` over `main.c`, `cage.c`,
`cage.h`, `prj.conf`. (j) `labkit.completion`, `run-completes`. (k) image tag from the judged commit,
no reference in it. (l) reference, starter and every row flown on the image. (m) one machine; two
equal reference rows compare `oven.log`; `evidence_files: ["oven.log"]`. Rule 12 does not apply:
there is one machine, and sa01 found no late interrupts on a machine alone.

## 6. Mutants and accepted alternatives (predictions before any Renode run)

Share = fraction of seeds 1..1000 on which the named check fails; the other checks that also fail
are in the study's output.

**Level 1**

| # | Mutant | The change | R | Killing check | Seeds 1..1000 | 50001..51000 |
|---:|---|---|---|---|---:|---:|
| 1 | `relative_sleep` | `k_sleep(period)` after the work | R1 | `release-latency` | 1.000 | 1.000 |
| 2 | `one_tick_late` | every release one tick after its grid | R1 | `release-latency` | 1.000 | 1.000 |
| 3 | `grid_from_boot` | grid at multiples of the period since boot, not from `t0` | R1 | `release-latency` | 1.000 | 1.000 |
| 4 | `first_release_skipped` | first sleep is one period | R2 | `release-once` | 1.000 | 1.000 |
| 5 | `priority_by_period` | rate-monotonic order | R4 | `priority` | 1.000 | 1.000 |
| 6 | `priority_reversed` | numbers the wrong way round (Zephyr: low number is high) | R4 | `priority` | 1.000 | 1.000 |
| 7 | `priority_by_budget` | shortest job first | R4 | `priority` | 1.000 | 1.000 |
| 8 | `one_thread_table_order` | one loop, jobs in table order | R4 | `priority` | 1.000 | 1.000 |
| 9 | `all_one_priority` | all threads at one priority | R4 | `priority` | 1.000 | 1.000 |
| 10 | `rta_one_round` | iteration stopped after one round | R5 | `analysis` | 1.000 | 1.000 |
| 11 | `rta_without_own_cost` | response time without the job's own cost | R5 | `analysis` | 1.000 | 1.000 |
| 12 | `rta_floor` | floor instead of ceiling | R5 | `analysis` | 1.000 | 1.000 |
| 13 | `rta_period_order` | analysis over period order | R5 | `analysis` | 1.000 | 1.000 |
| 14 | `unschedulable_accepted` | verdict always true | R6 | `analysis` | 1.000 | 1.000 |
| 15 | `utilisation_test` | verdict U <= 1 | R6 | `analysis` | 1.000 | 1.000 |
| 16 | `table_hard_coded` | the worked example's whole table in the source | R2, R5 | `analysis` | 1.000 | 1.000 |
| 17 | `status_job_not_started` | one thread not created | R2 | `release-once` | 1.000 | 1.000 |
| 18 | `step_after_done` | calls `cage_step` once after `CAGE_DONE` | R2 | `release-once` | 1.000 | 1.000 |
| 19 | `job_never_yields` | the top job loops on `cage_step` (costs the run) | R7 | `run-completes` | 1.000 | 1.000 |
| 20 | `report_loop` | report in an endless loop (costs the run) | R7 | `run-completes` | 1.000 | 1.000 |

**Level 2** (every level 1 row applies again; all are caught on every seed of both bases)

| # | Mutant | The change | R | Killing check | Seeds 1..1000 | 50001..51000 |
|---:|---|---|---|---|---:|---:|
| 1 | `no_budget_enforcement` | loop only until `CAGE_DONE` | R8 | `budget-cut` | 1.000 | 1.000 |
| 2 | `budget_as_wall_time` | cut when time since release start passes the budget | R8 | `budget-cut` | 1.000 | 1.000 |
| 3 | `cut_at_deadline` | cut at the deadline | R8 | `budget-cut` | 1.000 | 1.000 |
| 4 | `cut_one_step_early` | `budget - 1` in the comparison | R8 | `budget-cut` | 1.000 | 1.000 |
| 5 | `next_release_lost` | the cut path skips the next release | R10 | `release-once` | 1.000 | 1.000 |
| 6 | `next_release_shifted` | next release one period after the cut | R10 | `release-latency` | 1.000 | 1.000 |
| 7 | `overrun_not_reported` | no report | R9 | `overrun-report` | 1.000 | 1.000 |
| 8 | `overrun_wrong_release` | report with n - 1 | R9 | `overrun-report` | 1.000 | 1.000 |
| 9 | `late_release_skipped` | release dropped if the previous one still runs | R2 | `release-once` | 1.000 | 1.000 |
| 10 | `late_release_run_twice` | late release queued twice | R2 | `release-once` | 1.000 | 1.000 |
| 11 | `window_never_expires` | total count instead of a window | R12 | `mode-change` | 1.000 | 1.000 |
| 12 | `window_trips_one_early` | `>= k - 1` | R12 | `mode-change` | 1.000 | 1.000 |
| 13 | `overruns_never_trip` | only the command changes the table | R12 | `mode-change` | 1.000 | 1.000 |
| 14 | `command_ignored` | command interrupt not handled | R12 | `mode-change` | 1.000 | 1.000 |
| 15 | `never_returns` | command 0 ignored | R14 | `mode-return` | 1.000 | 1.000 |
| 16 | `emergency_drops_critical` | drops the wrong job (the critical one) | R13 | `critical-deadline` | 1.000 | 1.000 |
| 17 | `emergency_keeps_status` | status job not dropped | R12 | `mode-change` | 1.000 | 1.000 |
| 18 | `emergency_same_period` | control period not doubled | R12 | `mode-change` | 1.000 | 1.000 |
| 19 | `switch_restarts_threads` | job threads aborted and recreated at the switch | R13 | `release-once` | 1.000 | 1.000 |
| 20 | `switch_restarts_grid` | new `t0` at the switch | R13 | `release-latency` | 1.000 | 1.000 |
| 21 | `miss_not_reported` | no miss report | R15 | `miss-report` | 1.000 | 1.000 |
| 22 | `cut_reported_as_miss` | every cut release also reported as missed | R15 | `miss-report` | 1.000 | 1.000 |
| 23 | `job_never_yields_l2` | as level 1 | R7 | `run-completes` | 1.000 | 1.000 |
| 24 | `report_loop_l2` | as level 1 | R7 | `run-completes` | 1.000 | 1.000 |

Every row of all three levels is caught by its named check on every seed of both bases (level 3's shares on
seeds 50001..51000 are the same). The level 2 late-release rows
(skip, twice) have no level 1 form: at level 1 nothing is ever late.

**Level 3** (the reference cuts by mechanism B; every row below is level 2 code with the named fault)

| # | Mutant | The change | R | Killing check | Also failing (1.000 of seeds 1..1000 unless a share is given) |
|---:|---|---|---|---|---|
| 1 | `counts_steps_only` | level 2's cut: counts its own steps | R16 | `stuck-cut` | `budget-cut`, `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once` |
| 2 | `flag_set_never_aborted` | reports and sets a flag; the thread is not aborted | R16 | `stuck-cut` | `budget-cut`, `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once` |
| 3 | `cut_a_tick_early` | the cut of B one tick (10 steps) early | R17 | `budget-cut` | `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once`, `stuck-cut` |
| 4 | `ticks_without_the_extra_one` | A without the extra tick (measured distribution) | R17 | `budget-cut` | `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once`, `stuck-cut` |
| 5 | `switch_hooks_without_the_extra_tick` | C without the extra tick (measured distribution) | R17 | `budget-cut` | `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once`, `stuck-cut` |
| 6 | `aborted_never_created_again` | aborted, not created again | R19 | `release-once` | `budget-cut`, `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `stuck-cut` |
| 7 | `created_again_at_the_same_release` | the new thread starts at the release that was cut | R19 | `release-once` | `budget-cut`, `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `stuck-cut`; run-completes 0.998 |
| 8 | `created_again_one_release_late` | the new thread starts one release too late | R19 | `release-once` | `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `stuck-cut` |
| 9 | `cut_by_wall_time` | cut at budget plus one tick after the grid time, run or not | R17 | `budget-cut` | `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once`, `stuck-cut` |
| 10 | `cut_not_reported` | no report | R18 | `overrun-report` | none |
| 11 | `created_in_the_interrupt_handler` | thread created in the timer handler: the kernel asserts | R19 | `release-once` | `budget-cut`, `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `stuck-cut` |
| 12 | `budget_enforced_on_one_job` | only the control job is supervised | R16 | `stuck-cut` | `budget-cut`, `critical-deadline`, `deadline`, `miss-report`, `mode-change`, `mode-return`, `overrun-report`, `priority`, `release-latency`, `release-once` |

The dead firmware fails every check but `run-completes`, on every seed, at all three levels.

**Accepted alternatives** (must pass every check and host case):

| Alternative | L | Differs from the reference in | Pass share (both bases) |
|---|---|---|---:|
| `cut_by_timer` | 2 | runs 10 steps past the budget before the cut | 1.000 |
| `switch_at_critical_release` | 2 | changes table at the next release of the critical job (lag up to 107 ms) | 1.000 |
| `report_from_reporter_thread` | 2 | overrun report 300 us later | 1.000 |
| `woken_by_timer_and_semaphore` | 1, 2 | every release 150 us later | 1.000 |
| `dispatcher_at_step_boundaries` | 1 | one context; pre-empts only between steps | 1.000 |
| reference (B: thread runtime statistics read at each tick) | 3 | | 1.000 |
| `tick_charge_plus_one_tick` (A) | 3 | ticks charged to the interrupted thread, one extra; abort from a thread or the handler | 1.000 |
| `switch_hook_timer_plus_one_tick` (C) | 3 | one-shot timer stopped and armed by switch hooks, one extra tick | 1.000 |
| `timer_corrected_by_statistics` (C2) | 3 | one-shot timer, the rest taken from runtime statistics | 1.000 |

Level 3 cuts are drawn from the measured distributions (`CUTS` in `cage.py`, from `tc02-probe3` and `probe4`, n = 200 a
row, pre-empted and not). The thread is created again from a thread: creating it in the timer handler asserts
(`tc02-probe2`).

A static cyclic executive is possible at level 1 only for tables with a short hyperperiod; the drawn
tables arrive at run time, so the one-context design flown is the dispatcher that picks before every
step. Host cases use distinct deadlines, state the window rule (cuts at most W apart, both ends
included) and give `next_index` as "first index due later than now", so no case pins a choice of
the reference.

**A cut at the deadline instead of the budget** (D7) is a mutant: it breaks R8 on every seed. The study
also says the statement could not accept it: the critical job keeps its deadline under it on all 1000 tables
of the first base but misses on 2 of 1000 of the second (`critical-deadline` 0.002), and other jobs miss on
22 to 24 % of seeds.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/cage.c`, `include/cage.h`,
`include/sched.h`, `prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/sched_pure.c`,
`src/sched.c`.

Level 3's `prj.conf` also sets `CONFIG_THREAD_RUNTIME_STATS=y` (mechanisms B, C2), `CONFIG_TRACING=y` and
`CONFIG_TRACING_USER=y` (the switch hooks of C), as tc02's probes did. A design that
cannot cut a thread stops at level 2.

```c
#define CAGE_JOBS 4
#define CAGE_TICK_US 500
struct cage_table { uint32_t period_ticks[4], deadline_ticks[4], budget_steps[4], emerg_ticks[4];
                    uint32_t step_us, k, window_ticks; uint8_t critical; };
enum cage_result { CAGE_MORE, CAGE_DONE };
bool cage_table_next(struct cage_table *t);          /* the table now on the registers */
void cage_analysis(const uint8_t order[4], const uint32_t resp_us[4], bool ok);
int64_t cage_start(void);                            /* writes START, returns t0 = two ticks later */
void cage_begin(int job, uint32_t n);
enum cage_result cage_step(int job);                 /* one step; may sleep (bus); L3: may never return */
void cage_overrun(int job, uint32_t n);
void cage_miss(int job, uint32_t n);

/* sched.h: written by the student */
void sched_run(void);                                /* called by main, never returns early */
void sched_on_command(int mode);                     /* L2, called from the bench interrupt */

/* sched_pure.c */
#define SCHED_MISSES 0xFFFFFFFFu
#define SCHED_WINDOW_MAX 4
struct sched_window { int64_t t[SCHED_WINDOW_MAX]; uint8_t len; };
void sched_dm_order(const uint32_t deadline[4], uint8_t order[4]);   /* order[0] highest */
bool sched_response_times(const uint32_t cost_us[4], const uint32_t period_us[4],
                          const uint32_t deadline_us[4], const uint8_t order[4], uint32_t resp_us[4]);
int64_t sched_release_tick(int64_t t0, uint32_t period, uint32_t n);
uint32_t sched_next_index(int64_t now, int64_t t0, uint32_t period); /* first due later than now */
bool sched_release_owed(uint32_t period, uint32_t mode_period, uint32_t n);
bool sched_window_push(struct sched_window *w, int64_t now, uint32_t window, uint32_t k);
```

The mode transition is `sched_release_owed`: the grid never moves, a release belongs to the table
active at its grid time (`mode_period` 0 = dropped), and a release already made runs to its end.
Worked examples (printed by `cage.py`):

| Function | Examples |
|---|---|
| `sched_dm_order` | `{48,30,130,240}` -> `{1,0,2,3}`; `{40,80,60,400}` -> `{0,2,1,3}`; `{200,100,50,25}` -> `{3,2,1,0}` |
| `sched_response_times` (T `{24000,40000,90000,200000}`, D `{24000,15000,65000,120000}`, order `{1,0,2,3}`) | C `{5000,5500,7000,13000}` -> `{10500,5500,17500,35500}`; C `{5000,9000,7000,13000}` -> `{14000,9000,21000,39000}`; C `{12000,5500,7000,13000}` -> `{17500,5500,36500,67000}`; all true |
| `sched_release_tick` | `(1000,48,0)` -> 1000; `(1000,48,3)` -> 1144; `(12,400,7)` -> 2812 |
| `sched_next_index` (t0 1000, period 48) | now 1000 -> 1; 1047 -> 1; 1096 -> 3 |
| `sched_release_owed` | `(80,160,3)` -> false; `(80,160,4)` -> true; `(400,0,7)` -> false |
| `sched_window_push` (W 200000, K 3) | pushes at 1.00, 1.05, 1.30, 1.34, 1.39 s keep 1, 2, 1, 2, 3 and trip only at the last |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | 20 s, one run a level | D1 |
| Renode wall | about 11 s a run (10.8 to 11.6), with or without the model's log; 416 581 accesses | measured, tc02-meas1, meas2 |
| Whole evaluation | about 50 to 60 s (Renode, Zephyr build ~26 s of tm02, host suite and parsing); under the 300 s contract | estimate |
| Memory | 776 to 835 MiB Renode peak | measured, tc02-meas1, meas2 |
| Log | about 4 MB, 208 000 lines; parsing 0.11 s | measured, tc02-meas2 |
| Host study | 1000 seeds, three levels, all variants: about 1420 s a base on two processes | `cage.py` |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `OvenBench.cs`, `cage.c`, smoke firmware and probes (**done**, tc02) | section 9's measurements |
| 2 | plan generator from `cage.draw` (with `spin` lines), log parser and validator from `cage.evaluate`, host suite | 1000 seeds in range; hand logs judged as here; truncated log void |
| 3 | `cage_start` of two ticks; reference for the three levels | R1 to R19 on 40 seeds, margins >= 25 %, typed lines counted |
| 4 | image, starter, statement, hints, `scenario.yaml`, docs | reference passes; starter passes baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches (A, B, C, C2 all accepted), matrix, gate, persona round | every row does what section 6 says, at two seeds |

## 9. Measured, assumed, unmeasured

**Settled by spikes.** Work of a fixed loop repeats to 1 us and does not depend on the quantum (sk03 Q1, Q2); absolute
sleeps keep the grid and priorities nest (Q3, Q4); a pulse width is not execution time under pre-emption (the reason for
counted steps); a relative sleep is one tick late every period (sk01 Q4).

**Measured by step 1** (virtual us; the model draws inside each spread):

| Constant | Assumed before | Measured min / median / max | Run |
|---|---:|---|---|
| step, 1000 iterations | 50 (800 iterations) | 50 / 50 / 56 | tc02-meas1 |
| switch to a woken thread | 8 | 4 / 5 / 6 | tc02-wake1 |
| pre-emption, extra time | 16 | 10 / 12 / 26 | tc02-wake1 |
| tick interrupt to the woken top job | 5 | 5 / 6 / 9 | tc02-wake1 |
| last step to the report | 2 | 0 / 0 / 1 | tc02-wake1 |
| reset to first register read | 5000 | 114 / 114 / 123 | tc02-meas1 |
| kernel clock fast, ppb | 10 000 | 10 000 to 10 215 | tc02-wake1, meas2 |
| `k_sleep` inside a step, past the asked end | 0 | 500 / 740 / 999 | tc02-meas2 |
| `CMD` to the handler | one quantum | 0 | tc02-meas2 |
| one spin round | | 50 / 51 / 51 | tc02-probe3, probe4 |

**Modelled, not measured.** One step line in 1000 is stamped one step early (seen: 12 of 16 603 in one seed, none in two
others).

**Still unmeasured.** The cost of a level 3 mechanism inside a full four-job run (the probes had two jobs); a stuck job
that holds a kernel object (the jobs share none); the stamp error's rate over many seeds; the wall time and log of a
level 3 run; the Zephyr build with level 3's options; every margin below on a real reference.

**Risks.**
- Containment at level 2 is easy when the work is a given step function: counting steps in the job body cuts the
  overrun in four lines. Level 3 is the answer to that; a persona round must show that it is not too hard.
- A level 3 design that aborts a thread while it holds a lock of its own (a window updated by the job) can deadlock
  the supervisor; this is a real hazard and part of the task, but no probe held a mutex.

**What the twin cannot observe.** Real Cortex-M4 cycle counts (Renode counts instructions at a fixed rate): no flash
wait states, cache or pipeline, so a step's time and its variation are not those of the board, and "worst-case execution
time" is the budget table, not a measurement. Real interrupt and context-switch latency. Stack overflow margins. Priority
inversion and blocking (the jobs share nothing). Power and jitter of the oscillator. A student's UART printing costs no
virtual time, so printing in a job cannot be graded.

## Margins

Worst reference value over 1000 seeds a base (`cage.py`, 27 Dec; `mode lag` = how long after a trigger a release still
followed the old table). "tc01" is the value with the assumed constants.

| Quantity | L | Limit | Seeds 1..1000 | 50001..51000 | Margin | tc01 | Class |
|---|---:|---:|---:|---:|---:|---:|---|
| early start | 1 to 3 | 400 us | 250 | 249 | 37.5 % | 191 | fixed by construction (clock drift, one stamp step) |
| idle while due | 1 | 500 us | 105 | 107 | 78.6 % | 52 | quantised (step, switch, stamp) |
| idle while due | 2 / 3 | 500 us | 105 / 105 | 104 / 105 | 79.0 % | 65 | quantised |
| release 0, grid to first step | 1 to 3 | 500 us | 11 | 11 | 97.8 % | about 550 on tc02's log | quantised |
| completion / deadline | 1 | 1.0 | 0.705 | 0.699 | 29.5 % | 0.680 | varies with the draw |
| completion / deadline | 2 | 1.0 | 0.743 | 0.736 | **25.7 %** | 0.734 | varies with the draw (the release after a bus timeout) |
| completion / deadline | 3 | 1.0 | 0.735 | 0.658 | 26.5 % | | varies with the draw |
| lower steps while due | 1 to 3 | 1 | 0 | 0 | 100 % | 0 | counted |
| steps past the budget | 2 | 10 | 0 | 0 | 100 % | 0 | counted (a timer design uses all 10) |
| stuck release: steps past the budget | 3 | 30 | 8 | 8 | 73.3 % | | measured spread; 18 for C plus a tick: 40 % |
| stuck release: steps short of the budget | 3 | 4 | 2 | 2 | 50 % | | measured spread |
| overrun report | 2 | 500 us | 51 | 50 | 89.8 % | 2 | fixed by construction |
| overrun report | 3 | 500 us | 156 | 345 | 31.0 % | | fixed by construction (see below) |
| miss report | 2 / 3 | 1000 us | 1 / 50 | 50 / 50 | 95.0 % | 2 | fixed by construction |
| mode lag | 2 / 3 | 80 to 120 ms | 121 / 152 us | 80 / 130 us | 99.8 % | 117 us | quantised (release grid) |

- The smallest margin is level 2's completion over deadline. It rests on the draw's bound R <= 0.70 D and on the status
  release that follows a sleeping one (seed 238: release 9 after release 8 slept). One accepted alternative,
  `switch_at_critical_release`, reaches 0.756 on the second base and still passes every seed.
- The level 3 report value of 345 us is the model's: it subtracts 50 us for each step of a higher job between the cut
  and the report, while the model draws one step time (50 to 56 us) for a whole run of up to hundreds of steps. The
  validator of build step 2 should subtract the time between the higher job's lines, not 50 us a line.


## Decisions bent

1. D2, "one access" a step: a chain the model can verify needs the answer back, so a call is one
   write and one read.
2. D4, "on some seeds" an unschedulable table comes first: it comes on **every** seed (1 or 2 of
   them), otherwise accepting everything would pass part of the seeds.
3. D5, a miss "for a reason of its own design": a correct design never misses, so the report rule
   could not be judged; the bus timeout forces one miss that every design has.
4. D8, the dead firmware passes `run-completes`, because the contract has the untouched starter pass
   it; it fails every other check.
