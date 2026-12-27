# What the TimeCage SPEC should say after tc06

Old lines are from `factory/plans/timecage/SPEC.md`; numbers from tc06-p1..p4 (`MEASUREMENTS.md`).

| Where | Old | New | Measurement |
|---|---|---|---|
| 27 Dec note | "one tick charged that it never ran (cause being measured, tc06)" | "the statistics of the running thread, read by a tick handler inside PendSV, hold the whole cycle counter; the reference reads them from its supervisor thread; 63 of 63 seeds pass" | tc06-p1: 308 868 101 cycles for 3 974 us; tc06-p2 |
| R16, why | "at most 8 (B, C2), 17 (A plus a tick), 18 (C plus a tick)"; margins 73.3 %, 40 % | "B 18, C plus a tick 16, C2 9 steps past"; margin 40 % | tc06-p2, p3 |
| R17, why and margin | "seen at most 2 steps early (tc02); 50 %" | "B (one tick over) never early, C 1, C2 3 steps; C2 margin 25 %; B cut at the budget is 6 early and cut 6 behaving releases in 23 seeds" | tc06-p2..p4 |
| "Why 4 steps and 3 ticks" | "a mechanism that charges ... (B, A plus a tick), so 4 steps keep a margin of 50 %"; "Margins: B and C2 73 %, A plus a tick 43 %, C plus a tick 40 %" | "B must cut one tick after the budget; A plus a tick is rejected by R17 (it cuts behaving releases); margins past: B 40 %, C 47 %, C2 70 %" | tc06-p2, p3; tc05-p4 |
| new, after that paragraph | - | "Reading the running thread's statistics from an interrupt (a `k_timer` handler) is wrong on Cortex-M, on real hardware too: between `z_sched_usage_stop` and `_start` in PendSV the read adds `now - 0`. It cut a behaving release on 1 of 23 seeds. The statement or a hint should say: read them from a thread." | tc06-p1; `usage.c:182`, `swap_helper.S:53,357` |
| Alternatives | reference "(B: ... read at each tick)"; row `tick_charge_plus_one_tick` (A) accepted | "(B: read by the supervisor thread each tick)"; A row removed; C2's timer handler only wakes the supervisor | tc06-p2 |
| Level 3 mutants | 12 rows | 13: `tick_charge_plus_one_tick`, R17, `budget-cut` caught on 0.863 of 1000 seeds, `budget-cut` 0.822: the one row whose named check is not on every seed | host model, simulated |
| Typed lines, L3 total | 188 to 204 (measured 240) | 222 (`sched.c` adds 61 over level 2); C 263, C2 245 | `pace.py` count |
