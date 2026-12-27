# tc05: prediction (written before any pod and before any change to cage.py)

Seen before writing: tc02 to tc04 reports, and the unchanged host model run for the six faults of item 6 at
seeds 1 and 2 (its verdicts are not the twin's).

## Twin reference, levels 2 and 3 (virtual us, worst over 23 seeds a level)

| quantity | L2 | L3 |
|---|---:|---:|
| completion / deadline | 0.74 (seed 238) | 0.72 |
| idle while due | 10 | 15 |
| early start | 200 | 200 |
| overrun report latency | 5 | 30 |
| miss report latency | 30 | 30 |
| mode lag, us | 90 000 | 90 000 |

## Q1: steps past (short of) the budget on the twin, four-job level 3 runs

| mechanism | min / median / max past | max short |
|---|---|---:|
| B | -2 / 3 / 10 | 2 |
| A + 1 tick | -2 / 3 / 14 | 2 |
| C + 1 tick | -1 / 5 / 18 | 1 |
| C2 | -1 / 3 / 9 | 1 |

n is about 14 cuts a run. Margins to 30 and to 4 steps are all 25 % or more.

## Q2: a level 3 run
Renode wall 12 s, peak 850 MiB, 200 000 log lines, 4 MB, parse + evaluate 0.3 s.

## Typed lines added
Level 2: sched_pure.c +24, sched.c +45. Level 3: sched_pure.c +0, sched.c +40.

## Audit: mutants that die of a side effect (besides relative_sleep, priority_by_period, priority_reversed)
priority_by_budget (its analysis also uses the budget order: the good table is refused); relative_sleep at level 2
also loses a job for ever at the first release it does not owe. No other.

## Item 6 on the twin (seeds 1, 2): checks that fail

| fault | fails |
|---|---|
| L2 no budget enforcement | budget-cut, overrun-report, mode-change, critical-deadline, deadline, miss-report |
| L2 overruns never trip | mode-change |
| L2 misses not reported | miss-report |
| L3 level 2's counted cut | stuck-cut and every other check but analysis and run-completes |
| L3 B one tick early | budget-cut, stuck-cut, release-once, deadline, miss-report |
| L3 created again one release late | release-once, release-latency, deadline, overrun-report, miss-report, stuck-cut |
