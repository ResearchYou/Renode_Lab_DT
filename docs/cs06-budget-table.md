# cs06: which single parameter gives the margins back at 150:1

Offline: a scratch copy of the hub's `budget.py` at 150:1, 2000 draws per column, the planners' constants
following the parameter. "low" is the lowest true charge after the first NOMINAL, "share" the worst
payload time against the best schedule of the draw. An allowed planner must have 0 draws under 50 %
and 0 under share 0.5; a wrong one must fail on 2000 of 2000.

## Battery capacity (the reviewer's hypothesis)

| | x1.0 (today) | x1.25 | x1.5 |
|---|---|---|---|
| gate(3): low / under floor | 50.91 / 0 | 49.68 / 4 | 48.88 / 99 |
| gate(3): share / under 0.5 | 0.55 / 0 | 0.00 / 5 | 0.00 / 279 |
| gate(4): low / under floor | 50.91 / 0 | 49.68 / 4 | 48.88 / 99 |
| gate(4): share / under 0.5 | 0.50 / 1 | 0.00 / 94 | 0.00 / 790 |
| predictive(4): low / under floor | 50.05 / 0 | 48.99 / 31 | 48.41 / 200 |
| predictive(4): share / under 0.5 | 0.55 / 0 | 0.00 / 21 | 0.00 / 382 |
| always on: highest low (fails of 2000) | 40.73 (2000) | 40.73 (2000) | 41.58 (2000) |
| threshold 55: highest low (fails) | 44.30 (2000) | 46.46 (2000) | 47.91 (2000) |
| never on: fails R12 | 2000 | 2000 | 2000 |
| first eclipse's bottom, % | 32.49 | 34.44 | 35.72 |
| 39.5 % reported for at least, s | 0.30 | 0.40 | 0.50 |
| draws whose best schedule is under 3 s | 0 | 4 | 99 |

## Heater power (capacity unchanged, 9.2 to 10.0 Wh; today 1.2 W)

| | 0.8 W | 0.6 W | **0.5 W** | 0.4 W | 0.3 W |
|---|---|---|---|---|---|
| gate(3): low (all 0 under floor) | 50.24 | 50.32 | 50.43 | 50.06 | 50.14 |
| gate(4): low (all 0 under floor) | 52.22 | 51.36 | 51.47 | 51.10 | 51.18 |
| predictive(4): low (all 0 under floor) | 52.77 | 52.17 | 52.72 | 52.38 | 52.50 |
| worst share of gate(3), gate(4), pred(4) | 0.64 | 0.68 | 0.68 | 0.75 | 0.76 |
| always on: highest low (fails of 2000) | 40.74 (2000) | 42.86 (2000) | 44.00 (2000) | 45.27 (2000) | 46.38 (2000) |
| threshold 55: highest low (fails) | 46.94 (2000) | 48.32 (2000) | 49.07 (2000) | 49.82 (2000) | 50.41 (**1997**) |
| never on: fails R12 | 2000 | 2000 | 2000 | 2000 | 2000 |
| first eclipse's bottom, % | 34.16 | 34.99 | 35.38 | 35.77 | 36.12 |
| 39.5 % reported for at least, s | 0.40 | 0.40 | 0.50 | 0.50 | 0.50 |
| seeds 1 to 1000 where command set A is not over before 54.5 % is reported (twin) | 2 | 12 | **37** | 72 | not flown |

Command set A overlaps at 1.2 W: 0 of 1000 (worst room 419 ms); capacity x1.25 and x1.5: 0.

## Choice: heater 0.5 W

It is the only column of those flown that brings the 39.5 % back above 400 ms (0.5 s), the first
eclipse back above 35 % (35.38) and keeps the floor, with every wrong planner still failing on every
draw (0.4 W works too, with 0.2 points left for the threshold-55 planner). Capacity cannot do it:
one sun is now 23.8 bench s, and a larger battery gains too little in it before eclipse 2.

**It needs a second change**, and that is for the reviewer to decide: the first eclipse ends higher,
so 54.5 % comes before command set A is over in 37 of 1000 seeds (worst by 681 ms). This is what M3
asks for (a higher bottom), not something another value of this parameter avoids.
