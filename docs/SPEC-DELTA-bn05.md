# TurnKeeper: what differs from the SPEC (after build steps 1 to 4)

One file for the reviewer: the rows of bn03 and bn04 that still hold, and bn05's. Numbers:
[MEASUREMENTS.md](MEASUREMENTS.md). Nothing in the hub was changed and no limit of a check was
touched.

## Decided by the reviewer, done

The model lives in `trusted/model/` with bn03's constants; rows are wrong, accepted or tolerated
(`wait_20ms`, `wait_38ms`); level 1's wrong rows also flown at level 2 on the model (all 20 caught);
references written anew; blocking reads, absolute sleeps (26 ms), fast points at once, polls every 50
tokens upwards, alone as the model. `tk_point_read` may be called from any thread (bn04's
`BusPeer.cs` fix `78866d5b` is accepted). The student computes the check values.

## Proposed changes

| Section | Old | New | Why / run |
|---|---|---|---|
| 5, budget | 60 / 135 processor s | 40 / 60 (three times the reference's most on the image, up to 10 s) | `bn05-seeds-*` |
| 5, never-sleeping | 25 processor s a virtual second, stopped below half | depends on the loop, see the open points | `bn05-e-rows-*` |
| 5 (f), baseline | `build`, `run-completes` | `build`, `trusted-inputs`: the starters' host suites are red, so no run flies | `bn05-rows-*` |
| 6, `waits_10ms` | "acts 10 ms after each frame" | holds only per frame; a `k_msleep(10)` in the loop fails `token` | `bn04-rows` |
| 6, `sleeps_20ms` | model's set | as C it also fails `reply`, `outbox`, `ignores`: the expected row is the twin's | `bn04-wrong` |
| 6, alternatives | | `single_reader`: one reader thread, a queue of two requests, passes | `bn05-rows-l2` |
| 7, pure functions | level 1 and 2 stubs in one file | level 1's starter has no `tk_next_address` / `tk_slot_us`: its build and 18 cases do not need them; they appear at level 2 | |
| 8, memory | pod peak about 1.1 GB; a never-sleeping one 1.8 GB | about 0.8 GiB for the reference and for the never-sleeping rows (0.92 GB pod peak) | `bn05-e-rows-*`, `bn05-never-*` |
| 9, hand-over | 1 us a byte | 5 us for 21 bytes | `bn03-q2` |
| 9, outbox | no cost | 22 instructions with nothing due, 33 with a report | `bn03-q2` |

## Open, for the reviewer

| Point | What was seen |
|---|---|
| never-sleeping, `tk_bus_get(K_NO_WAIT)` (the SPEC's mutant) | passes every check at both levels: 19.3 to 19.5 of 40 processor s (level 1), 37.5 to 39.0 of 60 (level 2). No budget fails it: it flies the whole plan on about twice the reference's processor time, so one that stopped it before half would not let the reference through; a budget between would void it. The statement forbids the loop |
| never-sleeping, register loop | void at both levels: the budget runs out past half of the plan. Run again, it voids again |
| never-sleeping, `k_yield` | fails `run-completes`, as designed |
| level 1 budget | 40 s rests on 10.471 s seen on `bn05`; the reference's most on `bn05e-l1` is 9.584 s, which by the same rule gives 30 s |

## Findings

| What | Finding |
|---|---|
| level 1's solution at level 2 | also fails `turn` (every seed) and `ignores` (some): a slow point is read in the only thread and the data sent without the token. The statement of level 2 says so |
| the model's level 1 node | now sleeps in a slow read (bn05 E3); seeds 1..5 give the twin's failed checks |
| reading order | the check table and both statements list the checks in one order so that a wrong firmware's first failing check is its own (tests/test_statements.py) |
| level 2, `one-frame` | level 1's solution fails it too on some seeds (4 of 20), and the statement says so |
| reason texts | name the event, its time, the measure and the limit; failed checks, measures and verdicts of 1008 model rows did not move |
| `.git-credentials` | still tracked from the blueprint; kept out of the image by the export and `.dockerignore`, not touched |
