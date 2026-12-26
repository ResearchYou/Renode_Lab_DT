# cs15: the predictive planner reserve range

Task cs15 item 9.  The level 2 statement sentence (`levels/2/problem/problem.md:134`) named
"a reserve from 18 to 24 points above the floor plus one eclipse"; cs14 found reserve 10 passes
both check limits (200 draws, worst 50.22 %, worst share 67.53 %).  This note measures the
predictive planner at reserves 0, 4, 8, 12, 16, 26, 28 and 32 points (with 18, 20 and 24 for
the reference and the upper end a check), 200 draws each, with the factory hub's
`budget.py` plant (`--runs`-style loop in `~/lab-scratch/cs15/measure-reserves.py`, log
`~/lab-scratch/cs15/measure-reserves.log`, JSON `~/lab-scratch/cs15/reserve-measure.json`),
and the level 2 host suite at seed 2 (`~/lab-scratch/cs15/reserve-hostsuite.json`).

- The statement's floor is 46.0 % true charge; the energy-floor check accepts 44.0 %
  (`R11`).  "Energy-floor failures" below means draws below 44.0 % (the judged limit), not
  below 46.0 %.
- The payload-yield check requires 30.0 % of the best schedule (`R12`).
- The plant is `budget.py`'s: predictive gain `P_SUN_RANGE[0] - (BASE + ADCS) * 1.04`, largest
  battery 8.4 Wh, `NOMINAL_AFTER_55_S = 4.9`, `END_S = 10.0 + T_SUN + (T_SUN + T_ECL) + 10.2`.
- Host suite: `tests/local_suite.py` verdict, level 2, seed 2 (103 cases); only the
  `RESERVE_U8` constant of `reference/level2/src/planner.c` changes (`points * 2`).

| Reserve (points) | RESERVE_U8 | Host suite right of total | Energy-floor failures of 200 (< 44.0 %) | Worst true charge (%) | Payload-yield failures of 200 (< 30.0 %) | Worst share (%) |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 103 / 103 | 173 | 40.24 (seed 134) | 0 | 92.25 (seed 55) |
| 4 | 8 | 103 / 103 | 0 | 44.20 (seed 134) | 0 | 83.33 (seed 85) |
| 8 | 16 | 103 / 103 | 0 | 48.28 (seed 134) | 0 | 73.43 (seed 55) |
| 12 | 24 | 103 / 103 | 0 | 52.17 (seed 134) | 0 | 63.47 (seed 55) |
| 16 | 32 | 103 / 103 | 0 | 56.18 (seed 184) | 0 | 53.14 (seed 55) |
| 26 | 52 | 101 / 103 | 0 | 58.82 (seed 67) | 2 | 27.68 (seed 55) |
| 28 | 56 | 100 / 103 | 0 | 58.82 (seed 67) | 21 | 22.88 (seed 55) |
| 32 | 64 | 100 / 103 | 0 | 58.82 (seed 67) | 90 | 11.76 (seed 139) |

The same run also measured reserve 2 (66 floor failures below 44.0 %, worst 42.16 %), 6
(0 floor failures, worst 46.15 %; 0 below 46.0 % too), 18 (0, 57.43 %), 20 (0, 58.14 %),
24 (0, 58.82 %; share worst 32.84 %, 0 yield failures).  The host suite failures at 26 and 28
and 32: `planner-high-charge-on` and `planner-high-charge-on-state` at 26 (the off threshold
is 92 + 28 + 52 + 2 = 174 u8 > 170); 28 and 32 add `planner-on-at-140-with-20-s-to-eclipse`
(140 + 35 = 175 < 178 and < 186).

The numbers show the passing range is **4 to 24 points** above the floor plus one eclipse:
every reserve from 4 to 24 measured here passes both check limits in 200 draws and the host
suite; 0 fails the energy-floor check (173 of 200 below 44.0 %, worst 40.24 %), and 26
fails the payload-yield check in 2 of 200 (worst 27.68 %) and two host cases.  The host
suite's planner cases were not changed, and the range ends before 26 because 26 fails a host
case.

Sentence before (`levels/2/problem/problem.md:134`):

> A predictive planner with a reserve from 18 to 24 points above the floor plus one eclipse passes both limits (the reference uses 20 points), and a fixed threshold with hysteresis with a reserve from 2 to 10 points also passes; a smaller reserve can end under the floor or below the share limit, so decide the reserve from these tolerances.

Sentence after:

> A predictive planner with a reserve from 4 to 24 points above the floor plus one eclipse passes both check limits and the host suite (the reference uses 20 points; 0 points fails the 44.0 % floor in 173 of 200 draws of the bench's power plant, and 26 points fails the 30.0 % share limit in 2 of 200 and the host cases `planner-high-charge-on` and `planner-high-charge-on-state`), and a fixed threshold with hysteresis with a reserve from 2 to 10 points also passes; a smaller reserve can end under the floor or below the share limit, so decide the reserve from these tolerances.

The discussion question 2 and `docs/hints-l2.md` hint 3 now also say 4 to 24 (and
`trusted/tools/grade.py`'s energy-floor hint).
## Review: the statement promises 8 to 24

Reserve 4 passes the 200 draws with a worst true charge of 44.20 % against the judged 44.0 %: 0.2 points
of room, which is not a promise a statement can make for seeds nobody flew.  Reserve 8 leaves 4.28
points (48.28 %) and reserve 6 leaves 2.15.  The statement, discussion question 2, hint 3 of
`docs/hints-l2.md` and the energy-floor hint of `trusted/tools/grade.py` therefore say **8 to 24**;
the table above is unchanged and the sentence quotes the 0.2 points of reserve 4.
