# What the TimeCage SPEC should say after tc06, tc07 and tc08

Old lines are from `factory/plans/timecage/SPEC.md`; numbers in `MEASUREMENTS.md`. This file is enough on its own for what
still holds of `SPEC-DELTA-tc06.md` and `-tc07.md`.

| Where | Old | New | Measurement |
|---|---|---|---|
| 27 Dec note | "one tick charged that it never ran (cause being measured, tc06)" | "a tick handler that reads the running thread's statistics inside PendSV gets the whole cycle counter; the lab's kernel stops such a read, the reference reads from its supervisor thread" | tc06-p1, p2; tc08-p5 |
| draw, slack | response time <= 0.70 x deadline, all levels | levels 1, 2: 0.70; level 3: **0.66** | twin worst 0.712 (seed 326), tc08-p2 |
| R17, the band | a release that consumes at most budget - 4 steps is never cut | at most its budget minus **one tick** (10 steps) | B at the budget: up to 6 short at 4 steps (tc06-p4), 3 now, no behaving release cut (tc08-p4) |
| R17, why and margin | "seen at most 2 steps early (tc02); 50 %" | "B one tick over is never early; B at the budget and C2 up to 3 steps, C 1: margin 70 %" | tc08-p4 |
| R16, why | "at most 8 (B, C2), 17 (A plus a tick), 18 (C plus a tick)" | "B 17, C plus a tick 17, C2 9 steps past"; margin 43 % | tc08-p1, p2, p4 |
| "Why 4 steps and 3 ticks" | "4 steps keep a margin of 50 %" | "Why one tick and 3 ticks: the measured time is a tick coarse and carries the steps' overhead, so B may cut at the budget or one tick over it" | tc06-p4, tc08-p4 |
| new, after that paragraph | - | "Reading the running thread's statistics from an interrupt is wrong on Cortex-M. The lab's kernel stops the firmware there with a console line; read them from a thread." | tc06-p1; tc07-p3; tc08-p5 |
| trusted inputs | - | `trusted/kernel/usage_isr_trap.patch`, on every build of every level | tc08-p3: levels 1, 2 logs identical |
| Alternatives | reference "(B: ... read at each tick)"; row `tick_charge_plus_one_tick` (A) accepted | "(B: read by the supervisor thread each tick)"; **B with the limit at the budget accepted**; A not accepted; C2's timer handler only wakes the supervisor | tc08-p4, p5 |
| Level 3 mutants | 12 rows | 14 required: with `cut_a_tick_early` (B's limit one tick before the budget), `cut_two_ticks_early`, `statistics_read_in_a_handler` | host study; tc08-p5 |
| new list | - | designs caught on some plans only: `tick_charge_plus_one_tick` (R17): `budget-cut` 0.080 of plans in the model, twin 4 of 10 | host study; tc08-p5 |
| Typed lines, L3 total | 188 to 204 | 222 (`sched.c` adds 61 over level 2); C 263, C2 245 | tc06 |
