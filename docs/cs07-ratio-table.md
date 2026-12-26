# cs07: the orbit's time ratio, chosen by native flights (26 Dec)

Native flights (`trusted/native/flight.py` and `check_run.py`) of scratch copies of the tree with only the
ratio and what follows from it changed: `ORBIT_RATIO`, the level 2 length (10 s, the latest end of the
first eclipse, + one sun + one orbit + 10.2 s; 82 s at 150:1) and the planners' gain constant. 100 and 110
are flown at 1000 seeds, the other ratios at seeds 1 to 200 (each fails a column there); the wrong planners
at seeds 1 to 200, command set A at 1000. These flights have the latch-up as it was, also in sun 1.

| ratio | L2 length, s | reference L1 passes | reference L2 passes | worst R11, % (seed) | worst R12, % (seed) | `trip_at_39` fails R7 | `payload_whenever_sun` fails R11 | `planner_no_eclipse` fails R11 | `payload_never` fails R12 | set A late | first eclipse's lowest charge, % (seed) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 100 | 112.9 | 1000 of 1000 | 1000 of 1000 | 52.63 (660) | 62.5 (316) | 1000 of 1000 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 35.748 (968) |
| **110** | 104.5 | 1000 of 1000 | 1000 of 1000 | 51.99 (660) | 60.0 (660) | 1000 of 1000 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 35.107 (968) |
| 120 | 97.5 | 200 of 200 | 200 of 200 | 52.50 (139) | 61.2 (183) | 200 of 200 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 34.749 (64) |
| 125 | 94.4 | 200 of 200 | 200 of 200 | 52.33 (139) | 61.2 (55) | 200 of 200 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 34.456 (64) |
| 130 | 91.5 | 200 of 200 | 200 of 200 | 52.02 (139) | 55.9 (55) | 197 of 200 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 34.140 (64) |
| 140 | 86.4 | 200 of 200 | 200 of 200 | 51.47 (139) | 54.4 (55) | 194 of 200 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 33.515 (64) |
| 150 | 82.0 | 200 of 200 | 200 of 200 | 50.93 (139) | 56.0 (183) | 185 of 200 | 200 of 200 | 200 of 200 | 200 of 200 | 0 of 1000 | 32.898 (64) |

The rule: the largest ratio at which the reference passes 1000 of 1000 at both levels with worst R11 at
least 51.5 % and worst R12 at least 60 %, `trip_at_39` fails on every seed, the wrong planners fail on
every seed, command set A fits on every seed and the first eclipse stays above 35 %. **It chooses 110**
(R12's worst, 60.0 %, is at the limit). 120 and 125 fail only the first eclipse; from 130 up R12 and
`trip_at_39` fail too.

After the stimulus change (the latch-up in sun 2 or later) the reference at 110:1 was flown again at
seeds 1 to 1000: 1000 of 1000 at level 2, worst R11 51.99 % (seed 660), worst R12 60.0 % (seed 660);
the three wrong planners fail on 200 of 200.

| Level 2 at 110:1, seeds 1 to 200 | passes R1 to R15 | R14 fails |
|---|---|---|
| reference | 200 of 200 | 0 |
| `gate_planner` (`accepted/`) | 200 of 200 | 0 |
| `latch_no_retry`, latch-up also in sun 1 | 58 of 200 | 142 of 200 |
| `latch_no_retry`, latch-up from sun 2 | 0 of 200 | 200 of 200 |
