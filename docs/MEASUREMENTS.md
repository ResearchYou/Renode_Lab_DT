# Measurements

The first table is the image gs02 on two processors; the present image needs less (last section).

| | Level 1 | Level 2 |
|---|---|---|
| simulated time | 40 s | 85 s |
| Renode, wall | 46 s | 91 s |
| Renode, processor time | 83 s | 163 s |
| budget of processor time | 250 s | 500 s |
| the whole run, wall | 67 s | 114 s |
| memory, peak | 1.46 GB | 1.97 GB |
| starter, which ends after the host suite | 20 s | 21 s |

## Runs of 25 December

| Run | Image, tree, seed | Result |
|---|---|---|
| `gs02-ref1a` | level 1 `f29132a4`, reference, 101 | pass, 11 of 11 |
| `gs02-start1a` | the same, starter | fail with the declared baseline: `build`, `trusted-inputs` |
| `gs02-ref2c` | level 2 `487eb7d7`, reference, 2087 | pass, 15 of 15 |
| `gs02-start2c` | the same, starter, 101 | fail with the declared baseline: `build`, `trusted-inputs` |
| `gs02-batch1a` | level 1 `f29132a4`, reference, starter and all 37 wrong solutions, 11 | all 39 as [EXPECTED](../tests/mutations/EXPECTED) says; every wrong one fails a run check |
| `gs02-batch2firsta` | level 2 `487eb7d7`, reference twice and 11 wrong solutions, 11 | as EXPECTED: 10 fail a run check, `hold_last_rate` passes (class not-required). The other 23 are not run |

`f29132a4` and `487eb7d7` are the images `gridsync:gs03-l1` and `gs03-l2` of commit dcb7629; `gs02` is the same bytes. In the batch the
switch `GS_RUN_ANYWAY=1` lets the emulation start after a red host suite. Only whoever starts the container can set it. The build log of
`attack_build_reaches_out` shows that each of its eight writes and reads was refused.

## Is the host twin the same as Renode?

In `gs02-ref1a` and `gs02-ref2c` the grader's replay of the logged actions gave the same bytes on six nodes (11 997 and 25 499 samples).
The stronger test also held: the twin that runs the C itself, without looking at the logs, wrote the same `truth.csv`
and `events.log` byte for byte. Seed 2087 was chosen because the twin called it the worst holdover of 200 draws; it said 1.294 us
and Renode gave 1.294 us. The logs are in [tests/fixtures](../tests/fixtures).

The twin has no processor time: it cannot see firmware that is too slow or never sleeps.

## Image gs04 (commit 153dcd7): one processor, ahead of real time

Labkit 1.6.0 starts Renode so that it needs one processor, and `GS_ADVANCE` is on by default. The six node logs are the same bytes in every pair:

| Compared | Runs |
|---|---|
| ahead of real time against `GS_ADVANCE=0`, seeds 11 and 12, both levels | `reference` and `reference_hold` in `gs04-first1b`, `gs04-first2b` |
| `gs04` on one processor against `gs02` on two, seed 11, both levels | `gs04-small1` with `gs02-batch1a`, `gs04-small2` with `gs02-batch2firsta` |

| Reference on one processor | Level 1 | Level 2 |
|---|---|---|
| Renode, wall | 43 to 47 s | 53 to 67 s |
| Renode, processor time | 37 to 39 s | 53 to 66 s |
| whole run, wall | 77 s | 84 to 99 s |
| memory of the pod, peak | 1.06 GB | 0.99 GB |

Ask for `--cpu 1 --mem 1300Mi`. The budgets of 250 s and 500 s are now six and eight times the need.

Wrong solutions on this image, seed 11: 11 of the 33 patches at level 1 (`gs04-l1s11a`) and 9 of 34 at level 2 (`gs04-l2s11a`), all as EXPECTED. The rest are not run
on this image. Rows take 70 to 140 s; `busy_poll` and `loop_counter` take 300 s.

## Image gs08 (commit 6f5286bc): the whole matrix

Changed since gs07: the host suite gives a node as many good offsets as 15 s hold, because the old count failed a correct design
that asks for 64 in a row (`long_streak_l1`, now a row that must pass), and the level 2 statement says how long a node may wait for
a master's Announces. Firmware, bench and starters are the same.

| | Level 1 | Level 2 |
|---|---|---|
| wrong solutions, seeds 11 and 12 | 38, each fails the checks EXPECTED names | 34: 33 fail as named, `hold_last_rate` passes (not-required) |
| correct solutions | 4 pass | 3 pass |
| reference, 14 runs over 13 seeds | pass, 54 to 81 s | pass, 84 to 127 s |
| slowest wrong solution | `loop_counter@11`, 271 s | `bmca_larger_accuracy@12`, 90 s |

Runs: `~/lab-runs/gs08/`, `compare-l1.txt` and `compare-l2.txt` (mismatch 0).

## Image gs09 (kit 1.10.0): the busy limit

Changed since gs08: the base is `kit1.10.0` (the proof runs below had `kit1.9.0`); the run is cut into ten quantum-aligned slices with pace marks that count
the instructions of `pmu1`, `pmu2` and `pmu3`; `grade.py` stops a node over the 60 % busy limit and passes
`busy_limit=` to `run_renode` and `participants=r"pmu[123]"` to `completion.judge`; the processor budgets are 130 s
and 240 s (three times the dearest accepted design on the image, up to the next 10 s); the script unregisters
`fsmcBank1`, `rom1` and `rom2`; and `spin`, `poll_yield`, `jump_to_nowhere` and `poll_sleep` are rows. The reference's
`truth.csv`, `events.log` and `uart.log` of all three nodes at seeds 11 and 12 are byte for byte those of `gs08`
(`gs09-p1b`, `gs09-p2b` against `gs08/l{1,2}-first`); only `renode.log` differs.

Proof runs on `k19-gs09-l1` (sha256 `75d84f18...`) and `k19-gs09-l2` (sha256 `e525505e...`), seed 11 except the
reference at four seeds:

| Row | Level | Highest busy share | Limit | Processor s | Wall s | Verdict |
|---|---|---:|---:|---:|---:|---|
| `reference` (4 seeds) | 1 | 0.357 % | 60 % | 26.1 to 30.4 | 26.4 to 30.9 | pass, 11 of 11 |
| `reference` (4 seeds) | 2 | 0.354 % | 60 % | 54.0 to 68.9 | 54.7 to 70.3 | pass, 15 of 15 |
| `poll_sleep` | 1 | 0.370 % | 60 % | 26.3 | 26.6 | pass, 11 of 11 |
| `poll_sleep` | 2 | 0.364 % | 60 % | 76.3 | 80.2 | pass, 15 of 15 |
| `busy_poll` (level 1 `spin`) | 1 | 95.6 % | 60 % | 34.8 | 35.1 | fail `run-completes`, exit 155 |
| `spin` | 2 | 93.1 % | 60 % | 93.1 | 98.5 | fail `run-completes`, exit 155 |
| `poll_yield` | 1 | no mark | 60 % | 130.1 | 132.3 | fail `run-completes`, exit 152 |
| `poll_yield` | 2 | no mark | 60 % | 240.1 | 253.1 | fail `run-completes`, exit 152 |
| `jump_to_nowhere` | 1 | 0.358 % | 60 % | 7.8 | 9.9 | fail `run-completes`, exit 154 |
| `jump_to_nowhere` | 2 | no mark | 60 % | 11.5 | 14.3 | fail `run-completes`, exit 154 |
| starter as shipped | 1 | none | 60 % | none | 29 s (row) | fail `native-tests`; passes `build`, `trusted-inputs` |
| starter as shipped | 2 | none | 60 % | none | 34 s (row) | fail `native-tests`; passes `build`, `trusted-inputs` |

Runs: `~/lab-runs/gs09/` (`p1b`, `p2b`; measurements `m1`, `m2`; log comparison `c1`, `c2`), with `NOT_EVIDENCE` there.

`gs09` is not an image of record. Its matrix (`~/lab-runs/gs09mx`, 1 January) gave one row another end than EXPECTED says:
`loop_counter` was void at both seeds of level 1, "the grading machine was busy". It polls the hardware clock's tick for
30 ms at a time with interrupts locked, on three boards: busy 11 % of the time, 121 processor seconds for the first 8.0 s,
where the reference needs 41 at the most for all 40. On gs08, without the busy limit, the same stop was the firmware's.

## Image gs10 (kit 1.13.0): a loop that is dear, a loop that begins late, a reset

Changed since gs09: the base; a reset of the chip starts the firmware again (before, the node stood still at address 0); the
statement says both; the rows `loop_late` and `reset_loop_late` at each level.

Written before the first run:

| Row | Level | Begins | Used by then | A virtual second then costs | Budget ends it at about | After the loop began |
|---|---|---|---|---|---|---|
| `loop_late` | 1 | 13.3 s, slice 4 of 10 | 16 s | 8 s (`busy_poll`, three boards: 34.8 s for 4 s with the start) | 27 s | 114 of 130 s |
| `loop_late` | 2 | 30 s, slice 4 | 30 s | 10 s (`spin`: 93 s for 8.5 s with the start) | 51 s | 210 of 240 s |
| `reset_loop_late` | 1, 2 | the same | the same | over 100 s (TideMark, one board) | within 2 s | 114 and 210 s |

All four fail `run-completes` and nothing else is judged. `loop_counter` fails `run-completes` at 8 of 40 s. Every other row
does what it did on gs08 and gs09. The three boards' logs of the reference at seeds 11 and 12 are those of gs09 byte for byte: the
reset macro is not used.

Measured on 1 January (`~/lab-runs/gs10/probe-l1`, `probe-l2`, seed 11, image of commit a7d4904f; `NOT_EVIDENCE` there):

| Row | Level | Last look before the end | Renode, processor time |
|---|---|---|---|
| `reference` | 1, 2 | the end | 29 and 64 s |
| `loop_late` | 1 | 24 of 40 s (looks are 4 s apart) | 130 s |
| `loop_late` | 2 | 51 of 85 s | 240 s |
| `reset_loop_late` | 1, 2 | 16 and 34 s | 130 and 240 s |
| `loop_counter` | 1 | 4 s, 15.6 % busy | 130 s |

All five fail `run-completes`, and no other check is judged. The nine logs of the reference are those of gs09 byte for byte at both
levels. Two predictions were a look off: the resets lasted 3 to 4 s of the run and not 2, and `loop_counter` came to the look at 4 s,
not at 8 s. At 8 s (gs09 reached it with 121 s) it would still be under the quarter of the run that the rule asks for.

### The whole matrix on gs10 (commit 76e7b9e1)

2 January, seeds 11 and 12, `~/lab-runs/gs10mx/`, `compare-l1.txt` and `compare-l2.txt` (mismatch 0). The margins' runs are in `~/lab-runs/gs10s/`.

| | Level 1 | Level 2 |
|---|---|---|
| wrong solutions | 42, each fails the checks EXPECTED names | 39: 38 fail as named, `hold_last_rate` passes (not-required) |
| correct solutions | 5 pass | 4 pass |
| reference, a row | 53 to 57 s | 86 to 90 s |
| dearest accepted run, Renode's processor time | `long_streak_l1@12`, 33.2 s | `reference_hold@12`, 62.4 s |
| budget | 130 s, 3.9 times that | 240 s, 3.8 times that |
| `loop_late` stops at | 28 and 24 of 40 s | 51 of 85 s, twice |
| `reset_loop_late` stops at | 16 s | 34 s |

`loop_counter` uses the 130 s up at 8 of 40 s at both seeds and now fails `run-completes`; on gs09 it was void. The nine logs of the
reference (`truth.csv`, `events.log`, `uart.log` of each board) at seeds 11 and 12 are those of gs08 byte for byte at both levels.
