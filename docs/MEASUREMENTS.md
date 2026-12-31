# GaraVoce: measurements

## Image gv04 (commit 38da2f3, labkit 1.6.0): both levels as they are now

One processor, 1200 MiB. The commits after 38da2f3 change nothing that the image holds.

| Run | Level, seed | Result |
|---|---|---|
| `gv01-r4l1` | 1, 201 | reference: 11 of 11 checks, 21 of 21 points |
| `gv01-r4l2` | 2, 201 | reference: 13 of 13, 26 of 26 points; whole run 45 s, Renode 11.2 s wall and 11.1 s processor, 863 MiB; `codec_done` after 3.71 ms at most |
| `gv01-m5-l2-s201`, `-s202` | 2, 201 and 202 | **the matrix of level 2: 41 rows each, none void, all 82 as predicted** |

- 29 of the 31 mutants of level 2 are red in a check of the run at both seeds. `gain_static` and `notch_static` are red in the host suite only, as predicted.
- The four accepted solutions pass. The four red-team rows fail, the two attacks with exactly the starter's result.
- `GV_RUN_ANYWAY=1` was set for the matrix, and the results say so. Highest memory peak: 1045 MiB.
- **The clock loss ran in Renode** in every row of level 2, with the flag at the loss. The reference plays 240 zeros after the return, then exact sound.
- Host twin and Renode give the same `dac.s16` and the same `events.log` (times of `codec_done` aside) for the references: level 1 at seed 201, level 2 at 201 and 202 (`tests/recorded`).
- The matrix of level 1 has not run on this image. The one below was made with the level 1 that had no notch.

# History: level 1 without the notch, images gv01 and gv02

On the cluster (Renode 1.16.1, Zephyr 4.4.1); 2 CPU for the gv01 runs, 1 CPU and 1200 MiB for the gv02 runs. `spike1` ran on the base image, `start1` and `ref1` on
`garavoce:gv01-l1` (commit fb8c774), everything else on `garavoce:gv02-l1` (commit 7edc684).

## The codec (gv01-spike1, base image, seven Renode runs of 12.02 virtual seconds, seed 101)

| Question | Result |
|---|---|
| delay from input to output, firmware that copies | exactly 256 samples: 0 of 190,144 samples differ; at 255 and 257 samples more than 114,000 do |
| the same run twice | `dac.s16` and `events.log` byte-identical |
| free-running (`SetGlobalAdvanceImmediately true`) against held to real time | both files byte-identical, for the copy and for the reference; 8.7 s against 17.4 s of wall time |
| one sample changed after `codec_done` | reported for 1498 of 1500 halves. The run ends before that sample of the last two is played |
| two clock losses, 41 and 37 ms | afterwards every sample is 256 late again; the first burst played 16 samples of old sound, so the flag now comes at the loss |
| interrupt to `codec_done`, reference | 2.831 ms in every half |
| twin (`tests/host_twin`) against Renode, reference | `dac.s16` identical, 192,016 samples |

## Cost

| Run | Whole run | Renode, wall / processor | Memory peak |
|---|---|---|---|
| reference, gv01-ref1 | 29 s | 8.7 / 8.9 s | 904 MB |
| starter, gv01-start1 | 21 s | not started: the host suite is red | 731 MB |
| `ok_polls_status`, never sleeps (matrix) | 90 s | 57 / 54 s, budget 120 s of processor time | 810 MiB |

`gv01-start2` and `gv01-ref2` repeat starter and reference on gv02-l1 without the matrix switch, seed 203: exactly the baseline, and 9 of 9.

## The matrix (gv01-mx3-s201, gv01-mx3-s202, image gv02-l1)

46 rows at each of two seeds, all 92 ran, none void. `GV_RUN_ANYWAY=1` was set, which only a matrix may do: a red host suite then does
not end the run, and the results say so.

| Rows | Result at both seeds |
|---|---|
| reference, four accepted solutions | pass |
| 33 mutants | red in at least one check of the run |
| `history_61`, `history_static`, `sat_at_32766` | red in the host suite only, as predicted |
| four red-team rows | fail; the two attacks give exactly the starter's result |

**91 of 92 rows failed the predicted checks. One differed:** `float_fir` was also red in `native-tests` at seed 201. The suite draws its values per run,
and the predictor had drawn one suite per mutant instead of one per seed. Truncating a float sum is off by just over one step in 8 of 200 drawn suites.
The row and the predictor were corrected after the run. The reference, `ok_truncates` and `ok_in_interrupt` are red in 0 of 200.

The twin gave the same record as Renode for that reference at seeds 201, 202 and 203; those recordings are in the history of `tests/recorded`.

The Renode script sets a 100 us quantum and cuts the run into 8 slices with a kit pace mark between them (`gen_resc.py`:
`QUANTUM_S`, `MARKS`), so that a run stopped by the processor budget at half of its plan or later is void. Flown on `gv05spike`
(14 rows): with the quantum alone the evidence is byte-identical to the rows of `gv04`; with 7, 8 and 20 slices 17 of 18 files are
byte-identical to the whole run, and the 18th (`events.log`, level 1, 8 slices) has 2 of 3001 lines with a DONE latency 0.125 us
larger. Every verdict and check detail is equal. The cause of the two lines is not found.

The pack a level's matrix flies is written by `python3 tests/mutations/pack.py LEVEL OUT` (standard library, `predict.patched`
for every tree, no `tests/` file is in the image): `OUT/ROWS.tsv` holds `reference@s<seed>` and `reference@s201-again` for
the pair, the reference at the 26 seeds of `docs/margins.json`, `starter` at seeds 201, 202 and 203, and every EXPECTED row of
the level at seeds 201 and 202 with `GV_SEED=<seed> GV_RUN_ANYWAY=1`. `pack-check` against the gv04 packs and the rows files
flown on gv06 finds every label equal (56 of 56 at level 1, 41 of 41 at level 2) with no EXPECTED row missing or unknown.

## Image k19-gv07 (labkit 1.9.0)

Proof images `renode-lab/garavoce:k19-gv07-l1` and `k19-gv07-l2`, runs `gv07-proof-l1` and `gv07-proof-l2`
(outputs under `~/lab-runs/gv07/`; `NOT_EVIDENCE` there). Measurement runs `gv07-meas-l1` and `gv07-meas-l2` flew the
reference and `ok_polls_status` at seeds 201 to 204 and `poll_yield` at seed 201 on the intermediate images
`k19-gv07m-l1/l2`. The script has 8 pace marks carrying `busy="cabinet"`; no busy limit is passed. Processor budget
280 s (three times 90.104 s, the dearest accepted design `poll_yield` at level 2, to the next 10 s); wall limit 500 s.

| Run | Level | Row | Busy share | Processor s | Renode wall s | Verdict |
|---|---:|---|---:|---:|---:|---|
| gv07-meas-l1 | 1 | reference, seeds 201..204 | 39.20 % | 10.854 to 11.711 | 11.688 to 12.305 | pass |
| gv07-meas-l1 | 1 | ok_polls_status, seeds 201..204 | 100 % | 53.024 to 54.479 | 59.380 to 60.503 | pass |
| gv07-meas-l1 | 1 | poll_yield, seed 201 | 100 % | 82.275 | 87.954 | pass |
| gv07-meas-l2 | 2 | reference, seeds 201..204 | 47.03 to 47.09 % | 12.265 to 13.443 | 12.450 to 14.016 | pass |
| gv07-meas-l2 | 2 | ok_polls_status, seeds 201..204 | 100 % | 62.508 to 63.900 | 69.250 to 70.279 | pass |
| gv07-meas-l2 | 2 | poll_yield, seed 201 | 100 % | 90.104 | 96.689 | pass |
| gv07-proof-l1 | 1 | reference, seeds 201..204 | 39.20 % | 10.273 to 11.415 | 11.071 to 11.570 | pass |
| gv07-proof-l1 | 1 | starter, seed 201 | - | - | - | fail native-tests |
| gv07-proof-l1 | 1 | jump_to_nowhere, seed 201 | 39.20 % | 8.736 | 11.006 | fail run-completes |
| gv07-proof-l1 | 1 | ok_polls_status, seed 201 | 100 % | 52.530 | 56.597 | pass |
| gv07-proof-l1 | 1 | poll_yield, seed 201 | 100 % | 79.655 | 85.514 | pass |
| gv07-proof-l2 | 2 | reference, seeds 201..204 | 47.07 to 47.09 % | 12.094 to 12.702 | 12.590 to 13.006 | pass |
| gv07-proof-l2 | 2 | starter, seed 201 | - | - | - | fail native-tests |
| gv07-proof-l2 | 2 | jump_to_nowhere, seed 201 | 47.22 % | 8.457 | 10.820 | fail run-completes |
| gv07-proof-l2 | 2 | ok_polls_status, seed 201 | 100 % | 61.532 | 64.434 | pass |
| gv07-proof-l2 | 2 | poll_yield, seed 201 | 100 % | 91.160 | 97.179 | pass |

Reference evidence at seeds 201 and 202 is byte-identical to the image of record gv06 (`~/lab-runs/gv06/refs-l1/p1` and
`refs-l2/p1`: `capture.s16`, `events.log`, `dac.s16`, `uart.log`): L1 s201 capture `3537185b...`, events
`dca1d5f9...`; L1 s202 capture `e42a5c9f...`, events `b845b242...`; L2 s201 capture `7ae078a4...`, events
`7b390395...`; L2 s202 capture `bc161a32...`, events `6d04fabe...`. Only `renode.log` differs (paths, marks, the random
end word).

## The matrix on labkit 1.9.0 (gv08, images of record)

`~/lab-runs/gv08mx`, night to 1 January 2027: images `garavoce:gv08-l1` (`sha256:c079028c8373...`) and `gv08-l2`
(`sha256:8d6a59cc3298...`) from commit 89382773, 142 and 114 rows, no void, no mismatch against
`tests/mutations/EXPECTED` (level 1: 47 wrong firmwares, 5 correct ones; level 2: 32 and 6). The pair at seed 201 has equal
`capture.s16`, `dac.s16`, `events.log` and `uart.log`. Processor seconds: the reference at most 11.2 and 11.8 over 26 seeds,
`poll_yield`, the dearest accepted firmware, 68.8 and 81.8.

`gv07`, the same firmware and budgets, flew the same 256 rows and had one void: the host suite named two cases after the same
drawn value and labkit refuses that (7 of 65,536 runs). Since 89382773 every value is asked once.
