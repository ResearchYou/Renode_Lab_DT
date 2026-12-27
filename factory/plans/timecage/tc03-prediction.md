# tc03: prediction, written before cage.py was changed

Seen before writing: tc01's numbers, the tc02 report (its table of steps past the budget) and one run of
`cuts.py` over the probe logs, whose output repeats that table. No distribution has been extracted from
the logs and no model run exists with the new constants.

## Levels 1 and 2 after D1 to D4 (worst of both bases)

| Quantity | tc01 | predicted | direction |
|---|---|---|---|
| early start | 191 us | 210 us | up (10215 ppb, origin estimate from `START`) |
| idle while due, L1 / L2 | 52 / 65 us | 110 / 130 us | up (step spread, one stamp error) |
| completion / deadline, L1 | 0.680 | 0.69 | up (steps up to 56 us) |
| completion / deadline, L2 | 0.734 | 0.74 (margin 26 %) | up (sleep ends 0.5 to 1 ms late) |
| lower steps while due | 0 | 0 | same |
| overrun report / miss report | 2 / 2 us | 60 / 60 us | up (stamp error) |
| `table_hard_coded` caught | 0.999, 0.998 | 1.000 by `analysis` | |
| release 0 idle | about 550 us on tc02's flown log | under 110 us with the two-tick origin | down |

## Level 3 numbers

Allowance 4 steps (200 us): the 2 steps seen early keep 50 %. U = 3 ticks (30 steps): the largest
measured maximum, 18 steps (C with its tick), keeps 40 %; 2 ticks would reject A+1 (17) and C+1 (18).
Level 3 budgets will be whole ticks, so that a mechanism one tick early is early on every seed.

## Level 3 mutant rows (checks that fail; `analysis` and `run-completes` pass unless named)

| Mutant | Predicted failing checks, share 1.000 unless a number is given |
|---|---|
| counts steps only (level 2's cut) | stuck-cut, release-once, release-latency, deadline, critical-deadline, overrun-report, mode-change, mode-return, miss-report |
| flag set, never aborted (reports) | as above |
| cuts one tick early | stuck-cut 0.9, budget-cut, release-once, deadline, overrun-report, mode-change |
| A without the extra tick | budget-cut, release-once, deadline, overrun-report, stuck-cut, mode-change 0.9 |
| C without the extra tick | as A, shares 0.9 to 1.0 |
| aborted, never created again | stuck-cut, release-once, release-latency, deadline, overrun-report, mode-change 0.9, mode-return 0.5, miss-report 0.5 |
| created again at the same index (runs twice) | release-once, overrun-report, mode-change 0.8 |
| created again one index late | release-once |
| cut by wall time since release | budget-cut, release-once, deadline, overrun-report, stuck-cut, miss-report |
| cut not reported | overrun-report only |
| thread created in the interrupt handler (assert) | every check but analysis and run-completes |
| enforcement on one job only | stuck-cut, release-once, release-latency, deadline, critical-deadline 0.5, overrun-report |
| dead firmware | every check but run-completes |

Accepted (B, C2, A with a tick, C with its tick): pass share 1.000 each; thinnest is C with its tick.

## Thinnest margin

The level 2 and level 3 completion time over deadline (about 26 %), set by the drawn bound R <= 0.70 D,
not by any mechanism. Among the cut limits, C with its tick (18 of 30 steps, 40 %).
