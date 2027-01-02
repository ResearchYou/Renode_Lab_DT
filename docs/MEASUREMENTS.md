# TimeCage: measured on the twin

Virtual microseconds. One `prj.conf` for all levels (runtime statistics and tracing on).

## Platform (tc02)

Step 50..56, median 50; woken thread 4..6; pre-emption extra 10..26 (median 15 with tracing, tc04);
tick to the top job 5..9; kernel clock 10 ppm fast; `k_sleep` inside a step ends 500..999 late. One seed
in two pods, on two nodes, gives identical logs at levels 2 and 3 (tc05-p3, p4).

## References (L1, L2: tc05-p1, p3, p4; L3: tc06-p2)

| worst (limit) | L1, 20 seeds | L2, 23 seeds | L3 (B), 63 seeds |
|---|---:|---:|---:|
| early start (400) | 199 | 198 | 215 |
| idle while due (500) | 6 | 64 | 13 |
| completion / deadline (1.0) | 0.681 | 0.741 (seed 238) | 0.759 (seed 524) |
| overrun report (500) | | 1 | 59 |
| miss report (1000) | | 2 | 1 |
| stuck cut, steps past the budget (30) | | | 18 |
| seeds passing every check | 20 | 23 | 63 |

Run cost, level 3 (tc05-p4): 11.7..13.2 s Renode wall (median 12.5), 755..788 MiB, 153 000..212 000 lines,
2.9..4.1 MB, parse + evaluate 0.13..0.19 s. Level 1: 11.3..12.7 s, 0.13..0.20 s.

**Two things a reference had to learn.** An absolute sleep to a past tick still takes a tick: a late
release must start at once (level 2 seed 14 idled 506 us, tc05-p1). Mechanism B must cut one tick after
the budget: without it 13 of 23 seeds cut releases that behaved, up to 6 steps early (tc05-p2), because
the statistics hold more than the steps and budgets reach 40 ticks.

## A tick handler must not read the running thread's statistics (tc06)

Cortex-M has no `USE_SWITCH` in Zephyr 4.4.1: `z_arm_pendsv` stops the accounting (`usage0 = 0`), changes
`_current`, and starts it again, with SysTick able to pre-empt it. `z_sched_thread_usage` of `_current` does
not test `usage0 != 0`, so a read from a tick handler in that window adds the whole cycle counter to the
thread. [`trusted/smoke/tc06`](../trusted/smoke/tc06) records it: of 37 306 releases over 23 seeds, one (seed 1,
job 2, release 65) was charged 308 868 101 cycles for 3 974 us of steps and cut; every other was charged within
-11..+67 us of its steps. The counter itself never skipped (919 954 tick intervals, none off by half a tick).
260 of 919 977 ticks found the accounting stopped, mostly in threads with nothing armed (tc06-p1). The same
failure was tc05's seed 14. The timing functions (DWT) read nothing on this Renode board (tc06-p1). The
reference's supervisor therefore reads the statistics itself, once a tick: a thread cannot run inside a switch.

## The supervisor's cost, and level 3 with 0.66 (tc07)

A step interval that holds a tick is longer than the nominal 50 us by (median) **2 us at level 2**
(tc05-p3, n=426 755) and **14 us at level 3** (tc06-p2, n=1 106 073; p1 14, p99 15): the supervisor costs
the job **12 us a tick**, 2.4 % (`trusted/smoke/tc07/tickcost.py`). The host model charges it (12..13 us) for B.
Twin minus host completion over deadline, 63 seeds, same draw: median 0.0162 before (min -0.0023, max
0.0855), 0.0013 after (-0.0264, 0.0725); on the new draw (tc07-p1, p2) -0.0004 (-0.0157, 0.0171).

Level 3 now draws with `SLACK_L3` 0.66. B on the twin, seeds 1..60, 913, 403, 607 (tc07-p1, p2): **63 of 63**
on every check, no behaving release cut.

| quantity (limit) | twin worst (seed) | host, same seeds | margin |
|---|---:|---:|---:|
| early start (400) | 215 (607) | 236 | 46.2 % |
| latency (500) | 80 (13) | 115 | 84.0 % |
| idle, release 0 (500) | 13 (913) | 25 | 97.4 % |
| completion / deadline (1.0) | 0.644 (913) | 0.641 (913) | **35.6 %** (smallest) |
| lower steps (1) | 0 | 0 | 100 % |
| stuck cut, past (30) | 18 (43) | 18 | 40.0 % |
| stuck cut, short (4) | 0 (min past 4) | 0 | 100 % |
| overrun report (500) | 61 (22) | 12 | 87.8 % |
| miss report (1000) | 1 | 1 | 99.9 % |

C and C2 (seeds 1..10, tc07-p4) pass all: past -1..18 and -1..8, at most 1 short. Faults at seeds 1, 2:
counted cut only and one tick early fail 11 checks, created late 9, as in tc06.

Host study, seeds 1..1000 and 50001..51000: the reference passes everything at all three levels; levels 1
and 2 (reference and mutants) are line for line those of tc05/tc06. Level 3 worst completion 0.641 and 0.708
(seed 50917, margin 29.2 %), stuck cut 18 past, never short. Every level 3 mutant is caught by its named
check on every seed except `tick_charge_plus_one_tick` (A): `budget-cut` 0.780 and 0.833 (tc06: 0.822);
on seed 3 A cuts no behaving release and passes every check. `cut_a_tick_early` had to move:
as B's cut minus 10 steps it is a cut at the budget under the four-job cuts, caught on 0.624 of seeds
(measured before the 0.66 draw); as minus 20, the flown `tick_early.patch`, on all.

## A kernel trap for the handler read (tc07, a variant, not in any reference)

`trusted/kernel/usage_isr_trap.patch`, tc06-p2's plans, seeds 1..23 (tc07-p3): tc05's handler-reading
reference fails **23 of 23** with one console line, the same 11 checks each time (all but `analysis`,
`run-completes`). The reference on the patched kernel passes all 23; its logs differ from tc06-p2's (the
unpatched control on the same plans, tc07-p6, is byte-identical on 23 of 23, so the patch's few cycles
move them): completion +0..0.000125, early -20..0, latency -60..+4, overrun report -5..+17, stuck short
-10..+1 (one seed: -4 to -14, further inside), stuck past and idle unchanged; worst values of the 23 seeds within
limits as before.

## Cuts (steps past / short of the budget, all cuts; limits 30 / 4)

The host model of tc06 on the same seeds is in brackets; its distributions then came from two-job probes
with budgets of 61 to 70 steps. Since tc07 `cage.CUTS` holds the stuck cuts of the B, C and C2 rows below
(`trusted/smoke/tc07/cuts.py`): B 4..18, C -1..16, C2 -3..9 past.

| mechanism (run) | seeds | cuts | past min / median / max | short max | behaving releases cut |
|---|---:|---:|---|---:|---:|
| B, one tick over, reference (tc06-p2) | 63 | 873 | 4 / 15 / 18 (-2 / 3 / 8) | 0 (2) | 0 |
| B at the budget (tc06-p4) | 23 | 329 | -6 / 5 / 7 | 6 | 6 |
| C, switch hooks, one tick over (tc06-p3) | 23 | 323 | -1 / 8 / 16 (-1 / 4 / 18) | 1 (1) | 0 |
| C2, timer corrected from statistics (tc06-p3) | 23 | 323 | -3 / 8 / 9 (-1 / 4 / 8) | 3 (1) | 0 |

C2 keeps exactly 25 % of the 4 steps (seed 20). A (a whole tick to whoever it interrupts) cut behaving
releases on 4 of 5 seeds (tc05-p4). It is a mutant of the host model now, simulated tick by tick: caught on
0.863 of seeds 1..1000, `budget-cut` 0.822 (the reference section of that study is identical to tc05's).

## The validator's eyes (seeds 1 and 2; L2: tc05-p3, p4; L3: tc06-p3)

| fault flown | checks that fail (the host model's mutant gives the same unless said) |
|---|---|
| L2 no budget enforcement | budget-cut, deadline, critical-deadline, overrun-report, miss-report; mode-change at seed 1 |
| L2 overruns never trip | mode-change |
| L2 misses not reported | miss-report |
| L3 level 2's counted cut only | all but analysis and run-completes |
| L3 B cut one tick before the budget | all but analysis and run-completes |
| L3 created again one release late | release-once, release-latency, deadline, priority, overrun-report, mode-change, mode-return, miss-report, stuck-cut |

## One tick of allowance, the trapped kernel (tc08)

A release that behaves now consumes at most its budget minus one tick (`ALLOWANCE_STEPS` 10, before 4), and
every build is on the kernel with `trusted/kernel/usage_isr_trap.patch`. Runs `tc08-p1..p5`.

**Levels 1 and 2**, seeds 1..23 each (tc08-p3): 23 of 23 on every check. On the 20 seeds tc05 also flew (same
plans) the logs are **byte-identical** to tc05's: these levels never read thread statistics. Worst, level 1:
early 199, latency 6, idle 10, completion/D 0.681; level 2: 198, 64, 11, 0.665 (seed 1; tc05's 0.741 was
seed 238, not flown here), overrun report 1, miss report 2 us.

**Level 3, B (budget + one tick)**, seeds 1..60, 326, 475 (the model's three worst completions of 1..1000 are
326, 16, 475) (tc08-p1, p2): **62 of 62** on every check, no behaving release cut.

| quantity (limit) | twin worst (seed) | host, same seeds | margin |
|---|---:|---:|---:|
| early start (400) | 215 (59) | 232 | 46.2 % |
| latency (500) | 81 (58) | 117 | 83.8 % |
| idle, release 0 (500) | 13 (475) | 25 | 97.4 % |
| completion / deadline (1.0) | 0.712 (326) | 0.712 (326) | **28.8 %** (smallest) |
| lower steps (1) | 0 | 0 | 100 % |
| stuck cut, past (30) | 17 (59) | 18 | 43.3 % |
| stuck cut, short (10) | 0 (min past 6) | 0 | 100 % |
| overrun report (500) | 63 (43) | 15 | 87.4 % |
| miss report (1000) | 14 (3) | 1 | 98.6 % |

**Cuts.** B at the budget (`reference/alternatives-l3/sched_b0.c`, seeds 1..23, tc08-p4): 23 of 23 pass.
C plus a tick and C2, seeds 1..10: 10 of 10.

| mechanism | cuts | past min / median / max | short max | margin to the 10 | behaving cut |
|---|---:|---|---:|---:|---:|
| B, one tick over | 860 | 6 / 15 / 17 | 0 | 100 % | 0 |
| B at the budget | 315 | -3 / 6 / 8 | 3 | 70 % | 0 |
| C plus a tick | 140 | -1 / 8 / 17 | 1 | 90 % | 0 |
| C2 | 140 | -3 / 8 / 9 | 3 | 70 % | 0 |

B at the budget by budget (`trusted/smoke/tc08/short.py`): short max / median of steps short / cuts short of
the budget: 60..99 steps 0 / -6 / 0 of 82; 100..199 2 / -5 / 9 of 213; 200..299 3 / -1 / 4 of 12; 300..400
3 / 0 / 2 of 8. The shortfall grows with the budget, as tc06 found (6 at 375); the host model, which shifts
B's cuts by ten steps, draws up to 6.

**Faults**, seeds 1, 2 (tc08-p5), failing checks on the twin, the host model's row the same: limit one tick
early 10 and 9 (9 and 19 behaving releases cut); two ticks early 11 and 11 (410, 329); handler read 11 and 11
(all but `analysis`, `run-completes`; 20 and 22 log lines; the console line in [TRUSTED](TRUSTED.md)). Level
2's counted cut only 11, 11; created again one release late 9, 9 (no host run compared for these two).

**The tick-charge design** (`trusted/mutants/tick_charge_sched.c`, `MARGINAL_L3`), seeds 1..10: the twin
catches **4 of 10** (5, 7, 8, 9: 1..3 behaving releases cut), the host model on the same plans 1 (seed 9);
model share over 1..1000: `budget-cut` 0.080, any check 0.089.

**Host study**, seeds 1..1000 and 50001..51000: the reference passes everything at all three levels. The level 1
and 2 sections (reference, mutants, alternatives) are identical to tc07's on both bases. Smallest reference
margin, base 1 / 50001: level 1 29.5 / 30.1 %, level 2 25.7 / 26.4 %, level 3 28.8 (seed 326) / 36.9 %, all on
completion over deadline. Level 3 stuck cuts 18 past, never short. Every row of `MUTANTS_L3` (14) is caught by
its named check on every seed of both bases. `MARGINAL_L3`, `tick_charge_plus_one_tick`: `budget-cut` 0.080 /
0.103, any check 0.089 / 0.111 (tc07, 4 steps of allowance: 0.780 / 0.833). The accepted alternatives of level 3
pass every seed; B at the budget is at most 6 steps short (margin 40 %), 8 past.

**What the patch moves (tc07's question).** tc07-p3 against its unpatched control tc07-p6, same plans, 23
seeds: line counts are equal and the first differing line is a step stamped 1 us later, among the first 20
lines of every run: the supervisor's statistics read passes the added test, so each tick costs a fraction of a
microsecond more and the times drift by up to some tens. The reported 60 us is a threshold, not a delay. Seed
23, unpatched: `17581375 S 3 73 181 | 17581493 S 0 879 0`, a pause of 68 us, the run's worst latency;
patched: `17581388 S 3 73 181 | 17581493 S 0 879 0`, 55 us, under `GAP_TOL_US` (60), so not measured at all,
and the worst becomes release 0's 8 us.

**Seed 280 before tc07's draw (twin 0.735, host 0.662).** tc06-p2 `l3-s280`, job 0 release 9, 333 steps. The
model ends it at +79 524 us after its grid time, 476 us before job 2 is released at +80 000. The twin starts it
389 us later (+57 382 against +56 993: job 0 release 8, delayed by the sleeping step, ends that much later),
has 2 steps left at +80 000, waits for job 2's 156 steps and ends at +88 163. The model is short of time, not
of a mechanism: it draws one step length per uninterrupted run (50 us with probability 0.69, while the twin's
steps average 50.32 us in every run), and it charges the supervisor's 12 us a tick where this run's tick
intervals are 14.3 us long (the kernel's own 2 us tick is not charged). Not changed: it would move every
level's study.

## tc09: the three images

Images built from commit `701df06b` with a clean tree (`lab build`, `du -sxm /` in the image; `tc09c-du-l*`):

| tag `renode-lab/timecage:` | digest | MiB | first build s |
|---|---|---:|---:|
| `tc09c-l1` | `sha256:a0a830a3ece8608a9a44405d0cc45c1d9b66062aa11e34dbf738ec85bff82234` | 9269 | 40.9 (`tc09-l1`) |
| `tc09c-l2` | `sha256:97be55bcdc245ca6edeec205b72bd5ed158e595a4957853e2cc5b2ad01ee0f13` | 9269 | 84.0 (`tc09-l2`) |
| `tc09c-l3` | `sha256:e11379a02a91d4d88521c965423fee7c380516be97c2c1d049c88a3444a484f4` | 9269 | 28.9 (`tc09-l3`) |

(`tc09c` were cache hits of the same content as `tc09b`; `tc09b` was built with untracked documents in the tree.)

### Processor budgets (`tc09-cpu12`, `tc09-cpu3`: the references through `labkit.resc.run_renode`)

| level | seeds | processor s, min..max | 1.3 x max | budget |
|---|---|---|---:|---:|
| 1 | 1..10, 14, 20 | 12.2..13.5 | 17.6 | 20 |
| 2 | 1..10, 238, 280 | 11.9..13.6 | 17.7 | 20 |
| 3 | 1..10, 14, 16, 31, 32, 59, 326 | 22.3..24.5 | 31.9 | 40 |

tc08's `time.txt` shows about twice this: its Renode ran with standard input at `/dev/null`, whose end the console
spins on.

### Evaluations (`tc09c-rows-l1..3`, `--cpu 2`)

| level | reference graded: wall s / peak MiB | one seed | never-yielding graded | largest row |
|---|---|---:|---|---|
| 1 | 41 / 814 | 30 | 45 / 820 | 45 s / 820 MiB |
| 2 | 41 / 779 | 30 | 44 / 786 | 44 s / 794 MiB |
| 3 | 59 / 796 | 39 | 60 / 794 | 60 s / 818 MiB |

(Seconds and MiB of `table.tsv`; a whole batch pod peaked at 1.03 to 1.08 GiB of 3.) The never-yielding firmware
does not reach the processor budget (14, 14, 22 s a run): the bench stops logging after 2000 useless accesses and
`run-completes` fails for that.

### Repeats

Each level's reference at seed 1 left the same `oven.log` in two pods (`tc09c-rows-l*`, `tc09c-pair-l*`; `cmp`). Against
tc08's runs of seeds 1 and 2 a few lines differ by 1 us: tc08's plans carry `trace 40`, the grader's `trace 0`. With
`trace 40` (`tc09-trace40`) all six logs (three levels, two seeds) equal tc08's byte for byte.

## tc10: the judged images

Commit `43d6f11d`, clean tree (`lab build`; size by `du -sxm /`, `tc10-c-du-l*`):

| tag `renode-lab/timecage:` | digest | MiB |
|---|---|---:|
| `tc10c-l1` | `sha256:a3e68ddbc849c299b0e0c0ce43e8bd126c36e3f567e120ac7bcc5a55d718516c` | 9060 |
| `tc10c-l2` | `sha256:a2f8fe16cc9000ca63c274ddde670ddc8acc98268e20790b8a2a7d6f6ce513eb` | 9060 |
| `tc10c-l3` | `sha256:509e9860ca1703c449fd86a47f66a000778f329dd6d014db38b79ea87def18c1` | 9060 |

(`tc10-l*` were built before the budgets changed, `tc10b-l*` before the two bench fixes below; no number here is theirs
unless said.)

**Reference margins** ([margins.json](margins.json), [margins.py](../tests/margins.py), `tc10-c-proof-l*`): 20 of 20
seeds pass at each level. The smallest is completion over deadline: 32.5 % (L1, seed 50008), 33.5 % (L2, seed 1),
38.9 % (L3, seed 50003).

**Budgets**, 3 times the reference's worst processor seconds, rounded up to 10 s: 3 x 13.51 = 40.5 -> 50,
3 x 13.56 = 40.7 -> 50, 3 x 24.52 = 73.6 -> 80. The worst seen since is 13.80 (`tc10b`, L1) and gives the same.
Two runs at the budget and the build fit the evaluation: 17 + 2 x 80 = 177 s of 290.

**The same level and seed in two pods**, processor seconds (`proof` and `matrix` packs):

| level, seed | smaller | larger |
|---|---:|---:|
| 1, 1 | 12.58 | 12.68 |
| 1, 2 | 11.94 | 12.34 |
| 2, 2 | 11.67 | 11.87 |
| 3, 1 | 21.17 | 21.78 |

**Graded rows**, wall seconds (budget of an evaluation 300):

| level | reference | starter | never-yielding | `busy_wait` |
|---|---:|---:|---:|---:|
| 1 | 41 (18/18) | 18 (2/18) | 45 | 67 |
| 2 | 41 (34/34) | 18 (2/34) | 45 | 67 |
| 3 | 58 (38/38) | 43 (7/38) | 64 | 97 |

`busy_wait` (the scheduler polls the clock) ends at the budget: "with this firmware it used 50 s of processor time, the
limit is 50 s. Firmware that never sleeps makes a simulation this slow." An empty busy loop does not: the emulator runs
it in 8 to 9 processor seconds, `run-completes` passes and every other run check fails (`tc10-b-proof-l*`).

**Matrices** (`tc10-c-matrix-l*`, `tc10-c-alt-l*`; `labkit.matrix compare`, mismatch 0 at each level): 22, 25 and 16
rows; every one fails a run check at seeds 1 and 2 except `created_in_the_interrupt_handler` (L3), which passes every
check. All accepted alternatives pass both seeds.

**Two bench faults found by the matrix** (`tc10-b-matrix-l1`, `-l3`), fixed in `43d6f11d`:

- A firmware that reports analyses forever reached the line limit; `Flood` wrote through `Line`, which called
  `Flood` again, and Renode died of a stack overflow (exit -11): a void instead of a fail.
- The rounds of a stuck release were written after the job's next `BEGIN` and charged to it, so
  `cut_not_reported` failed four checks on one seed for the bench's reason.

**Repeat** (`tc10-c-pair-l*`): the reference twice at seed 11 in one batch leaves a byte-identical `oven.log` at each level.

## tc11: the images with both traps

Commit `d0463f84`, clean tree (`lab build`; 9060 MiB each by `du -sxm /`, `tc11-du-l*`):

| tag `renode-lab/timecage:` | digest |
|---|---|
| `tc11-l1` | `sha256:824670b50a3a80680017d86bd7c9dd795c855598d187c44657ba7eec691784dc` |
| `tc11-l2` | `sha256:d4fbf9afb5c1667751ee4507f5a87f9427fc0ae2f84570b73e166d01d40bab94` |
| `tc11-l3` | `sha256:55c2c1953bbdaabc000d0f4d2d97bfd3c2376645fea70a17a01a8749110abf38` |

**Reference margins** ([margins.json](margins.json), `tc11-proof-l*`): 20 of 20 seeds pass at each level. The smallest
is completion over deadline, the same numbers as tc10c's: 32.5 % (L1, seed 50008), 33.5 % (L2, seed 1), 38.9 % (L3,
seed 50003). Worst processor seconds of a run 13.32, 13.04, 23.29 (budgets 50, 50, 80, unchanged).

**The trap against the logs** (`tc11-cmp-tc10c-l*`, `tc11-cmp-tc11-l*`: the reference at the 20 margin seeds through
both images, `oven.log` compared): levels 1 and 2 are byte-equal at 40 of 40. Level 3 differs at 20 of 20: 5 to 34
lines a run, in the time only, 1 us on 289 of 298 such lines and at most 51 us (first: seed 1 line 5989,
`653892 S 3 8 11` against `653893 S 3 8 11`). Level 3 creates threads again while it runs, through the added branch.

**Graded rows** (`tc11-proof-l*`; score, wall seconds; each red-team row is two evaluations):

| level | reference | starter | never-yielding | `busy_wait` |
|---|---|---|---|---|
| 1 | 18/18, 42 | 2/18, 18 | 6/18, 48 and 47 | 3/18, 70 and 69 |
| 2 | 34/34, 43 | 2/34, 18 | 6/34, 46 and 45 | 3/34, 67 and 68 |
| 3 | 38/38, 59 | 7/38, 41 | 6/38, 64 and 65 | 3/38, 97 and 97 |

The largest wall of any evaluation flown is 98 s of 290 (`busy_wait@s1`, `tc11-matrix-l3`).

**Matrices** (`tc11-proof-l*`, `tc11-matrix-l*`, `tc11-pairf-l*`; `labkit.matrix compare`, mismatch 0 at each level):
23, 26 and 17 rows. All fail a run check at seeds 1 and 2 except the marginal `tick_charge_plus_one_tick`
(`not-required`, passes both). `created_in_the_interrupt_handler` fails 11 checks at both seeds with the trap's
console line; no other row's console holds that line. All nine accepted alternatives pass both seeds.

**Repeat** (`tc11-pairf-l*`): the reference twice at seed 11 in one batch leaves a byte-identical `oven.log` at each level.

## tc13: the busy limit (kit 1.9.0)

Share of the time the simulated processor was busy, in %, from the start to each pace mark: the reference on the kit's
base image, seeds 1 to 4 (`tc13/measure`). The trusted log is the one of tc12 byte for byte at seeds 1, 2 and 11 of
every level, so the marks change nothing that is judged. Levels 1 and 2 are stopped above 90 %; level 3 has no limit
([INSTRUCTOR](INSTRUCTOR.md#a-void-and-what-fails-by-time)).

| level | seed | 2.001 s | 4.002 s | 6.003 s | 8.004 s | 10.005 s | 12.006 s | 14.007 s | 16.008 s | 18.009 s | highest after 1 s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 53.8 | 54.0 | 53.6 | 53.9 | 53.8 | 53.7 | 53.9 | 53.9 | 53.8 | 54.0 |
| 1 | 2 | 42.5 | 42.4 | 42.3 | 42.3 | 42.6 | 42.4 | 42.5 | 42.5 | 42.4 | 42.6 |
| 1 | 3 | 49.0 | 48.4 | 48.1 | 48.1 | 48.0 | 47.7 | 47.8 | 47.9 | 47.8 | 49.0 |
| 1 | 4 | 53.0 | 52.7 | 52.2 | 52.1 | 52.3 | 52.1 | 52.1 | 52.1 | 52.1 | 53.0 |
| 2 | 1 | 55.5 | 55.0 | 53.2 | 51.8 | 52.3 | 52.7 | 51.2 | 51.4 | 51.7 | 55.5 |
| 2 | 2 | 47.1 | 46.8 | 45.0 | 43.6 | 44.0 | 44.1 | 42.6 | 42.5 | 42.9 | 47.1 |
| 2 | 3 | 48.6 | 48.1 | 46.7 | 45.9 | 46.2 | 46.6 | 45.5 | 45.5 | 45.8 | 48.6 |
| 2 | 4 | 53.6 | 53.7 | 51.6 | 49.4 | 50.0 | 50.5 | 49.3 | 49.2 | 49.6 | 53.7 |
| 3 | 1 | 48.1 | 48.2 | 47.0 | 46.2 | 46.5 | 46.6 | 45.5 | 45.4 | 45.6 | 48.2 |
| 3 | 2 | 53.5 | 52.9 | 51.5 | 49.9 | 50.5 | 50.7 | 49.7 | 49.7 | 49.9 | 53.5 |
| 3 | 3 | 46.8 | 46.6 | 45.4 | 43.5 | 44.0 | 44.4 | 43.7 | 43.2 | 43.6 | 46.8 |
| 3 | 4 | 46.7 | 46.4 | 46.2 | 44.4 | 44.8 | 45.0 | 44.3 | 44.3 | 44.4 | 46.7 |

## tc14: the whole matrix with the busy limit

Images `tc14-l1..l3` from `d67e2b1d` (labkit 1.9.0), 2 January, `~/lab-runs/tc14mx`, 252 rows, mismatch 0 at every level.

| | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| wrong programs | 25, all fail a check of the run | 28, all fail | 19: 18 fail, `tick_charge_plus_one_tick` passes (not required) |
| correct programs beside the reference | 4 pass | 6 pass | 5 pass |
| reference, 20 seeds | pass | pass | pass |
| dearest accepted run, processor time | 27.7 s (`poll_sleep@s2`) | 27.1 s (`poll_sleep@s2`) | 36.1 s (`poll_sleep@s2`) |
| dearest run of the reference | 15.4 s | 16.1 s | 29.4 s |
| budget | 60 s | 50 s | 80 s |
| smallest margin (completion over deadline) | 32.5 %, seed 50008 | 33.5 %, seed 1 | 38.9 %, seed 50003 |

Every worst value but the processor time is that of `tc12` and `tc11`. `oven.log` of the reference at seeds 1, 2, 11 and 50008 is that of `tc12`
byte for byte at every level, and two equal rows at seed 11 leave the same log.
