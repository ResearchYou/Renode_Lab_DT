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
