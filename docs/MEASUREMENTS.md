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

## Cuts (steps past / short of the budget, all cuts; limits 30 / 4)

The host model on the same seeds is in brackets; its distributions come from two-job probes with budgets
of 61 to 70 steps.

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
