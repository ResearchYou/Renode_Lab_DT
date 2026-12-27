# tm10: what the image will show (written before any matrix row flew)

`trusted/mutations/EXPECTED` is the prediction for the failed checks.  Below is what the
image adds to the native model, which never ran a pure row.  Seeds 1 and 2.

| Class of row | `host-tests` | Run checks on the image | Differs from EXPECTED? |
|---|---|---|---|
| pure compensation, level 1 (9 rows) | red at both seeds | `line-values` only (all 9 give wrong values on every sample of seeds 1 and 2, computed with `tm24.py`) | no |
| pure compensation, level 2 (9 rows) | red | `fifo-samples` only | no |
| pure CRC, level 1 (5 rows) | red | the good PROM is rejected in run A: `prom-crc` and also `busy-read`, `raw-one-frame`, `line-period`, `line-values` | **yes**, all 5: more checks than the row names |
| pure CRC, level 2 (5 rows) | red | `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-samples`, `por-recovery`, `boot-retry` | **yes**, all 5 |
| pure FIFO times (4 rows) | red | `fifo-samples` only; `fifo_times_shift2` (2 ms against a 1.5 ms tolerance, reference worst 0.8 ms) is the one that could pass at a seed | no |
| run-only (12 and 15 rows) | green | as the Python variant | no; `retry_hangs` is the row I am least sure of: a busy loop ends by the processor budget, and the other checks may read as failed, not only `run-completes` |
| host/target split (1 row a level) | green | `line-values` (level 1), `fifo-samples` (level 2) | no |
| controls | starter without the switch: red, nothing else judged; with it: the rows' lists | | no |
| accepted alternatives | green | all pass | no |

Expected mismatches: the 10 CRC rows (cause `row`), 5 of 27 at level 1 and 5 of 34 at
level 2; possibly `retry_hangs`.

Wall time: 150 rows (67 at level 1, 83 at level 2), about 40 s and 47 s each, two batches of 4
pods: **900 to 1500 s** from the first pod's start to the last table.
