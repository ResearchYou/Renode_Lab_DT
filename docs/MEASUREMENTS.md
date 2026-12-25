# GaraVoce: measurements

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

The twin gives the same `events.log` (times of `codec_done` aside) and the same `dac.s16` as Renode for the reference at seeds 201, 202 and 203
(`tests/recorded`, `tests/test_model.py`).
