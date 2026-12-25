# Measurements

On two processors of the cluster; ask for `--cpu 2 --mem 3Gi`.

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

## Faster runs

With `GS_ADVANCE=1` (Renode does not wait for real time) the level 2 reference took 57 s of Renode instead of 90 s, 110 s of processor time instead of
146 s, and wrote the same six logs byte for byte (rows `reference` and `reference_advance` of `gs02-batch2firsta`, one seed). It is not the default yet.
