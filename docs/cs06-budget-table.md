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

## Native flights: the offline model is too kind to the wrong planners

`trusted/native/flight.py --level 2` on scratch copies of the tree with the one parameter changed (25/26 Dec,
`~/lab-scratch/cs06/`). `budget.py` lets a planner act from the end of SAFE and flies two whole orbits;
natively the computer is in NOMINAL only after rate script 1 and the run ends 3 s before eclipse 3 does, so a
wrong planner loses one drain and part of another. A wrong planner has to fail R11 on 200 of 200.

| Parameter (seeds 1 to 200) | `planner_no_eclipse` fails R11 | `payload_whenever_sun` fails R11 | reference |
|---|---|---|---|
| none (1.2 W, 9.2 to 10.0 Wh) | **200** | **200** | 999 of 1000, 49.82 % at seed 660 (cs05) |
| capacity x1.25 | 199 | 200 | not flown (offline: under the floor) |
| capacity x1.5 | 196 | 200 | seeds 1 to 100: 76 pass, R11 worst 49.11 % (13 fail), R12 34.3 % (22 fail), R14 16 fail |
| heater 0.8 W | 196 | not flown | not flown |
| heater 0.6 W | 192 | not flown | not flown |
| heater 0.5 W | **184** | **192** | with set A every 0.6 s: 1000 of 1000 at L1 and L2, R11 worst 52.20 % (seed 849), R12 72.8 % (769) |
| ADCS 0.0 W | 13 | not flown | 185 of 200 (R14: 15 fail), R11 worst 53.18 % |
| base 0.2 W | 7 | not flown | 193 of 200, R11 worst 53.76 % |

With the heater at 0.5 W `trip_at_39` fails R7 on 1000 of 1000 level 1 seeds.

## Result: no single parameter

Two goals conflict. **The trip time (M2) needs the eclipse drain at most three quarters of today's** (39.5 %
is reported for 0.5 points over the drain: 0.38 s now, 0.5 s with a 0.5 W heater). **The wrong planners must
still end under the floor on every seed**, and every parameter that slows the drain lets some of them
survive: with a 0.5 W heater `planner_no_eclipse` passes R11 on 16 of 200 seeds and `payload_whenever_sun`
on 8; at 0.8 W, which does not restore M2, 4 of 200 already pass. A larger battery also loses the floor of the
reference (M1). The base and ADCS loads are worse still. Array power does not enter the eclipse drain.

So the scenario stays at 1.2 W and 9.2 to 10.0 Wh. The reviewer decides between 100:1 and a 150:1 with more
than one change. The nearest one tried: heater 0.5 W and set A every 0.6 s
(`~/lab-reports/20261225/cs06-proposals/heater-0.5W-and-set-A.patch`), which gives the reference its three
margins and would still need something that makes the two wrong planners fail on every seed.
