# TurnKeeper: what differs from the SPEC (after build steps 1 to 5)

One file for the reviewer: the rows of bn03 to bn05 that still hold, and bn06's. Numbers:
[MEASUREMENTS.md](MEASUREMENTS.md). Nothing in the hub was changed and no limit of a check was
touched; one limit was added (`idle`, 0.50).

## Held from steps 1 to 4

The model lives in `trusted/model/` with bn03's constants; rows are wrong, accepted or tolerated
(`wait_20ms`, `wait_38ms`); references written anew; blocking reads, absolute sleeps (26 ms), fast
points at once, polls every 50 tokens upwards, alone as the model. `tk_point_read` may be called from
any thread. The student computes the check values.

| Section | Old | New | Why / run |
|---|---|---|---|
| 5, budget | 60 / 135 processor s | 40 / 60 (three times the reference's most, up to 10 s) | `bn05-seeds-*` |
| 5 (f), baseline | `build`, `run-completes` | `build`, `trusted-inputs`: the starters' host suites are red | `bn05-rows-*` |
| 6, `waits_10ms` | "acts 10 ms after each frame" | holds only per frame; a `k_msleep(10)` in the loop fails `token` | `bn04-rows` |
| 6, `sleeps_20ms` | model's set | as C it also fails `reply`, `outbox`, `ignores` | `bn04-wrong`, `bn06-matrix-l1` |
| 6, alternatives | | `single_reader` passes | `bn05-rows-l2` |
| 7, pure functions | one file of stubs | `tk_next_address` / `tk_slot_us` appear at level 2 only | |
| 8, memory | pod peak about 1.1 GB | about 0.8 GiB a row, never-sleeping ones too | `bn05-e-rows-*` |
| 9, hand-over / outbox | 1 us a byte / no cost | 5 us for 21 bytes / 22 and 33 instructions | `bn03-q2` |

## Added by bn06

| Section | Old | New | Why / run |
|---|---|---|---|
| 5, never-sleeping | the processor budget | check `idle`: instructions executed at most half of MIPS x virtual time (`LOAD` lines of `bus.log`); weight 1; R17 in the statements | a `K_NO_WAIT` loop passed every check within the budget (bn05); `bn06-probe-*` |
| 5, void | a run stopped at its budget past half of its plan | failed, not void, when `idle` fails on it | the load is the same on any host |
| 6, rows | model's study | 21 / 23 rows as C with the on-target and tolerated ones; EXPECTED in `trusted/mutations/` | `bn06-matrix-*` |
| 6, red team | | three never-sleeping loops and `writes_the_graders_files` | `bn06-graded-*` |

## Rows the twin showed otherwise than EXPECTED as first written (commit 23dffb69)

| Row | What differed | Cause |
|---|---|---|
| `length_one_byte` (L1) | host suite passed at s1; `poll-answer` at s2 | the drawn 300-byte case catches it in 355 of 400 suites. The wrong length lets the node answer the token inside the long frame while that frame is still on the wire, and the poll that follows gets no answer |
| `resync_inside_data` (L1) | `poll-answer` at s2 | the same early answer |
| `deferred_without_token` (L2) | `lost-token` at s1: -4012 us, limit -4000 | the reader thread sends; the bus thread's running wait is not restarted, so the slot is counted from the last byte heard, not from the node's own data |
| `slow_without_postponed` (L2) | `one-frame`, `outbox`, `token` at s2 | written as one thread reading in line: it fails what level 1's solution fails on some seeds |

## Rows the lab catches on some seeds only

No wrong firmware passes a run at either seed. `length_one_byte`'s `host-tests` is the one check that
a row fails on some evaluations only; its run checks `ignores` and `turn` fail at both seeds.

## Findings

| What | Finding |
|---|---|
| reading order | with a red host suite the participant sees `host-tests` first; run anyway, the first failing run check is the row's own except `header_span_wrong`, `header_start_wrong` (`frame-check` before `token`), `hangs_on_bad_data` (`poll-answer` before `outbox`), `sleeps_20ms` (`ignores` before `token`), `deferred_without_token` seed 1 (`lost-token`) |
| never-sleeping score | a `K_NO_WAIT` loop fails `idle` alone: 31 of 32 and 54 of 55 points, verdict fail |
| level 1 budget | the reference's most on `bn06-l1` is 9.504 s: the rule alone would give 30 s; 40 s stays |
| `.git-credentials` | still tracked from the blueprint; kept out of the image by the export and `.dockerignore`, not touched |
