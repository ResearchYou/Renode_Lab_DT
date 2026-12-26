# cs11: the R11/R12 limit study

Model: `factory/plans/carpatsat/budget.py`, level 2 (`fly` with its latch-up, `best` unchanged),
seeds 1 to 2000. The numbers below are the worst true charge after the first NOMINAL and the
worst payload share of the best schedule over those 2000 draws (scratch result
`~/lab-scratch/cs11/table2000-latch.json`). With `latchup=False` the worst charges are
52.126 / 52.311 / 52.488 / 52.623 % for predictive reserves 4 / 6 / 8 / 10 (worst seed 660)
and 51.698 / 52.935 / 52.935 / 52.935 % for the fixed gate (seeds 1461, 1056); the latch-up
only lowers the predictive column, and the conclusion is the same.

| Planner (reserve, points) | Worst true charge % (seed) | Worst payload share % of best (seed) |
|---|---:|---:|
| predictive 4 | 52.330 (660) | 60.000 (316) |
| predictive 6 | 52.330 (660) | 49.468 (1736) |
| predictive 8 | 52.330 (660) | 38.710 (660) |
| predictive 10 | 52.330 (660) | 25.625 (303) |
| fixed gate 4 | 52.651 (1461) | 57.561 (316) |
| fixed gate 6 | 52.935 (1056) | 47.317 (316) |
| fixed gate 8 | 52.935 (1056) | 37.073 (316) |
| fixed gate 10 | 52.935 (1056) | 24.375 (303) |

## The three conditions

**a. 25 % from the reference.** The SAFE trip is below 40.0 %, so a whole-number floor F at
least 3 points above it is F >= 43. At F = 43, (worst charge - F) / F >= 0.25 requires a worst
charge of at least 1.25 x 43 = 53.75 %. The best predictive reserve, 10, reaches 52.330 %
(52.623 % without the latch-up), giving (52.330 - 43) / 43 = 21.7 % (22.4 % without the
latch-up). For F = 42 the best predictive reserve still gives only (52.330 - 42) / 42 = 24.6 %
(25.3 % without the latch-up). The share side can be met at F = 43: the largest allowed S is
45 for reserve 4 (margin (60.0 - 45)/45 = 33.3 %), 35 for reserve 6 (41.3 %), 30 for
reserve 8 (29.0 %) and 20 for reserve 10 (28.1 %). **a fails for every reserve at F >= 43.**

**b. the simpler design.** `gate_planner` with its own reserve passes both on all 2000 draws:
gate 4 has worst charge 52.651 % >= 43 and worst share 57.561 % >= 45; gate 6, 8 and 10 have
worst charge 52.935 % >= 43 and worst shares 47.317, 37.073, 24.375 %. So b is not a blocker.

**c. mutants and lazy planners.** At F = 43 the energy-floor mutants still fail: the 55 %
planner (`planner_no_eclipse`, and `planner_split` on ARM) fails 997 of 1000 draws (seeds 1
to 1000), `payload_whenever_sun` 1000 of 1000. `payload_never` has share 0 and fails
payload-yield 1000 of 1000. The lazy planners pass 0 of 1000 (never on: share 0; always on in
NOMINAL: worst charge below 43 on 1000 of 1000). At F = 42 the 55 % planner fails only 975 of
1000 draws (25 passes, 2.5 % > 2 %), and at F = 41 only 906 of 1000; **c fails for F <= 42.**
So a wants F <= 42 (and the SAFE-trip rule wants F >= 43), while c rules out every F <= 42
that the 55 % mutant passes: no whole-number F satisfies a, b and c together.
