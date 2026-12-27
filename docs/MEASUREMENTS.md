# TimeCage: measured on the twin

Virtual microseconds. One `prj.conf` for all levels (runtime statistics and tracing on).

## Platform (tc02)

Step 50..56, median 50; woken thread 4..6; pre-emption extra 10..26 (median 15 with tracing, tc04);
tick to the top job 5..9; kernel clock 10 ppm fast; `k_sleep` inside a step ends 500..999 late. One seed
in two pods, on two nodes, gives identical logs at levels 2 and 3 (tc05-p3, p4).

## References (runs tc05-p1, p3, p4)

| worst (limit) | L1, 20 seeds | L2, 23 seeds | L3 (B), 23 seeds |
|---|---:|---:|---:|
| early start (400) | 199 | 198 | 193 |
| idle while due (500) | 6 | 64 | 15 379 (seed 14) |
| completion / deadline (1.0) | 0.681 | 0.741 (seed 238) | 0.746 |
| overrun report (500) | | 1 | 62 |
| miss report (1000) | | 2 | 1 |
| stuck cut, steps past the budget (30) | | | 18 |
| seeds passing every check | 20 | 23 | 22 |

Run cost, level 3: 11.7..13.2 s Renode wall (median 12.5), 755..788 MiB, 153 000..212 000 lines,
2.9..4.1 MB, parse + evaluate 0.13..0.19 s. Level 1: 11.3..12.7 s, 0.13..0.20 s.

**Two things a reference had to learn.** An absolute sleep to a past tick still takes a tick: a late
release must start at once (level 2 seed 14 idled 506 us, tc05-p1). Mechanism B must cut one tick after
the budget: without it 13 of 23 seeds cut releases that behaved, up to 6 steps early (tc05-p2), because
the statistics hold more than the steps and budgets reach 40 ticks.

**Open: level 3, seed 14** (tc05-p4). Release 17 of job 2 (budget 290, need 286) is cut at 284 steps
(`3431078 OVR 2 17`) although the cut is one tick over the budget. About one tick more than it ran was
charged; why is not known. So R17's 4 steps are not held on every seed by B.

## Cuts of a stuck release (steps past / short of the budget; limits 30 / 4)

The host model on the same seeds is in brackets; its distributions come from two-job probes with budgets
of 61 to 70 steps and do not hold for four jobs with budgets up to 400.

| mechanism | n | past min / median / max | short max | seeds passing |
|---|---:|---|---:|---|
| B as probed (cut at the budget, tc05-p2) | 319 | -6 / 7 / 8 (-2 / 3 / 8) | 6 (2) | 8 of 23 |
| B reference, one tick over | 319 | 4 / 17 / 18 | 0 | 22 of 23 |
| C, one-shot timer with switch hooks, one tick over | 71 | -1 / 8 / 16 (-1 / 4 / 17) | 1 (1) | 5 of 5 |
| C2, one-shot timer corrected from statistics | 71 | -3 / 8 / 9 (-1 / 3 / 8) | 3 (1) | 5 of 5 |
| A, ticks charged, one tick over (not in the tree) | 71 | -7 / 8 / 8 (-1 / 3 / 8) | 7 (1) | 1 of 5 |

C2 keeps exactly 25 % of the 4 steps and reads the same statistics as B; more seeds may fail it. A
charges a whole tick to whoever the tick interrupts and cut a release of 350 steps at 330.

## The validator's eyes (seeds 1 and 2, tc05-p3, p4)

| fault flown | checks that fail (the host model's mutant gives the same unless said) |
|---|---|
| L2 no budget enforcement | budget-cut, deadline, critical-deadline, overrun-report, miss-report; mode-change at seed 1 |
| L2 overruns never trip | mode-change |
| L2 misses not reported | miss-report |
| L3 level 2's counted cut only | all but analysis and run-completes |
| L3 B cut one tick before the budget | all but analysis and run-completes (seed 2: mode-return passes; model fails it) |
| L3 created again one release late | release-once, release-latency, deadline, priority, overrun-report, mode-change, mode-return, miss-report, stuck-cut |
