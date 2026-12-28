# TurnKeeper: what differs from the SPEC (after build steps 1 to 3)

One file for the reviewer: bn03's rows that still hold, the decisions taken, and bn04's findings.
Numbers: [MEASUREMENTS.md](MEASUREMENTS.md). Nothing in the hub was changed and no limit was tuned.

## Decided (reviewer, before bn04)

| # | Decision | Done |
|---|---|---|
| D1 | the model lives in `trusted/model/`, with bn03's constants; no limit changes | yes (hub commit a9245ae7) |
| D2 | rows are wrong, accepted or tolerated (`wait_20ms`, `wait_38ms`); `relative_waits` is no level 1 row | yes |
| D3 | level 1's wrong rows are also flown at level 2 | yes: all 20 caught on 300 of 300 seeds, bases 1 and 50001 |
| D4 | the reference is written anew; level 2 is level 1's plus its rules | yes |
| D5 | blocking reads, absolute sleeps (26 ms), fast points at once, polls every 50 tokens upwards, alone as the model | yes |
| D6 | budgets are step 4's | processor s most 14.9 (L1) and 35.7 (L2) |

## Proposed changes still open (from bn03)

| Section | Old | New | Measurement |
|---|---|---|---|
| 5, budget | 60 / 135 processor s | about 50 / 110 (three times the reference's most) | `bn04-proof2-*`: 14.9, 35.7 |
| 5, never-sleeping | 25 processor s a virtual second | 34 (a register loop), 75 (a `k_yield` loop) | `bn03-q5`; the model has 34 |
| 8, memory | pod peak about 1.1 GB | add: a firmware that never sleeps takes 1.8 GB | `bn03-q5` |
| 9, hand-over | 1 us a byte | 5 us for 21 bytes | `bn03-q2`; in the model |
| 9, outbox | no cost | 22 instructions with nothing due, 33 with a report | `bn03-q2` |

## New in bn04

| What | Finding | Run |
|---|---|---|
| `BusPeer.cs` point register | one pending read per point: two threads reading one slow point left one spinning for good (`deferred` FAIL of the reference, seed 8; the chained pair draws the same point on 7 of seeds 1..1000). Now one entry per read; the model never had the limit | `bn04-proof-l2` (39/40), `bn04-proof2-l2` (40/40) |
| section 6, `waits_10ms` | "acts 10 ms after each frame" holds only per frame; a `k_msleep(10)` in the loop fails `token` (17 to 18 ms). The statement should not call a settle sleep harmless | `bn04-rows` |
| section 6, `sleeps_20ms` | as C it also fails `reply`, `outbox`, `ignores`: step 5's expected row is the twin's | `bn04-wrong` |
| level 2 baseline | the level 1 reference also fails `turn` (5/5 seeds) and `ignores` (3/5) on a level 2 plan, level 1 checks a student has already passed; the model misses both (it reads a slow point in no time at level 1) | `bn04-rows` |
| `one_deferred_slot` | is a mistake only against a reference that can owe two answers at once; ours has two reader threads. A single reader thread is a legal design that neither the model nor this task flew | |

The C# stations and the model still give the same check sets on every accepted row and on 16 of 18
wrong flights (the two others: `sleeps_20ms`, explained in MEASUREMENTS.md).
