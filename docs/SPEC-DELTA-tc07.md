# What the TimeCage SPEC should say after tc06 and tc07

Old lines are from `factory/plans/timecage/SPEC.md`; numbers in `MEASUREMENTS.md`.

| Where | Old | New | Measurement |
|---|---|---|---|
| 27 Dec note | "one tick charged that it never ran (cause being measured, tc06)" | "a tick handler that reads the running thread's statistics inside PendSV gets the whole cycle counter; the reference reads them from its supervisor thread" | tc06-p1, p2 |
| draw, slack | response time <= 0.70 x deadline, all levels | levels 1, 2: 0.70; level 3: **0.66** (the supervisor is 12 us a tick, 2.4 %) | twin worst 0.759 -> 0.644; tc07-p1, p2 |
| R16, why | "at most 8 (B, C2), 17 (A plus a tick), 18 (C plus a tick)"; margins 73.3 %, 40 % | "B 18, C plus a tick 18, C2 9 steps past"; margin 40 % | tc06-p2, p3; tc07-p4 |
| R17, why and margin | "seen at most 2 steps early (tc02); 50 %" | "B (one tick over) never early, C 1, C2 3 steps; C2 margin 25 %; B cut at the budget is 6 early and cut 6 behaving releases in 23 seeds" | tc06-p2..p4 |
| "Why 4 steps and 3 ticks" | "a mechanism that charges ... (B, A plus a tick), so 4 steps keep a margin of 50 %"; "Margins: B and C2 73 %, A plus a tick 43 %, C plus a tick 40 %" | "B must cut one tick after the budget; A plus a tick is rejected by R17; margins past: B 40 %, C 40 %, C2 70 %" | tc06-p2, p3; tc07-p4 |
| new, after that paragraph | - | "Reading the running thread's statistics from an interrupt is wrong on Cortex-M: it cut a behaving release on 1 of 23 seeds. The statement or a hint should say: read them from a thread." (Or the lab traps it: `trusted/kernel`, fails 23 of 23 with a console line; not adopted.) | tc06-p1; tc07-p3 |
| Alternatives | reference "(B: ... read at each tick)"; row `tick_charge_plus_one_tick` (A) accepted | "(B: read by the supervisor thread each tick)"; A row removed; C2's timer handler only wakes the supervisor | tc06-p2 |
| Level 3 mutants | 12 rows | 13: plus `tick_charge_plus_one_tick` (R17, `budget-cut`), the one row whose named check is not on every seed (`budget-cut` 0.780 / 0.833); `cut_a_tick_early` is B's limit one tick before the budget | host study |
| Typed lines, L3 total | 188 to 204 (measured 240) | 222 (`sched.c` adds 61 over level 2); C 263, C2 245 | tc06 |
