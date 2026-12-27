# tm10: the matrix on the image against EXPECTED

Images `tidemark:tm10-l1` and `tm10-l2` (commit `bca36089`), runs `tm10-rows-l1` (69 rows) and
`tm10-rows-l2` (85 rows), 4 pods each.  `labkit.matrix compare` against EXPECTED as it was written
before the flights: level 1 `mutants=27 killed-by-run-check=22 ... mismatch=5`, level 2
`mutants=34 killed-by-run-check=27 ... mismatch=7`.  No mutant survives at either level.  No patch was
changed after its flight, so no row is superseded.

| Row | Level | EXPECTED said | The image, seed 1 and seed 2 | Cause | Done |
|---|---|---|---|---|---|
| `crc_span20`, `crc_include_crc`, `crc_init0`, `crc_reflected`, `crc_byte_sum` | 1 | `prom-crc`, `host-tests` | those and `busy-read`, `raw-one-frame`, `line-period`, `line-values`, the same at both | `row`: a wrong CRC also rejects the good PROM of run A, so nothing is sampled | rows corrected |
| the same five | 2 | `prom-crc`, `host-tests` | those and `fifo-config`, `fifo-drain`, `fifo-samples`, `por-recovery`, `boot-retry`, the same at both | `row` | rows corrected |
| `fifo_times_shift2` | 2 | `fifo-samples`, `host-tests` | `host-tests` only; `fifo-samples` passes with a worst T error of 1392 and 1341 us (limit 1500, reference 802) | `row`: a 2 ms shift lies inside the tolerance, because the reference's own error has the other sign | row is now `host-tests`, `class=host-only` |
| `retry_hangs` | 2 | `run-completes` | `run-completes` passes ("Renode reached 30 s"); `identity`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-samples`, `por-recovery`, `boot-retry` fail, at both | `check`: an empty endless loop costs Renode almost nothing (10.7 processor seconds for run A, budget 140), so the run completes | **open**: row and check unchanged |

Rows whose text changed, the control rows apart: **11** (10 CRC rows and `fifo_times_shift2`).

## What is open

`retry_hangs` is the only row aimed at `run-completes`.  On the image that check does not see this hang;
seven other checks do, so no wrong driver passes.  Correcting the row would leave `run-completes`
with no mutant, and the native model (`tests/test_proof.py`) reports only `run-completes` for a
hang.  A reviewer decides: a different mutant for that check (a loop that costs processor time),
or a change of the row, the native model and the test together.

## Closed by tm11

The row was wrong, not the check: `run-completes` judges the run, not the driver.  `retry_hangs`
now lists the seven checks above.  `run-completes` has two mutants of its own at each level,
flown on the same images at seeds 1 and 2 (`tm11-new-l1`, `-l2`): `spin_spi` is stopped at the
output limit and `uart_flood` at the processor budget.  `accepted_fifo_level` was removed (its
patch changed a comment only), so its two tm10 flights belong to no row of EXPECTED.
