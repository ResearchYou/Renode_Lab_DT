# tm07: the moved driver on the board

Runs: `tm07-all` (commit `9ecc9563`: the reference and the 12 variants) and `tm07b-starters`
(the two starters again, after a comment-only edit of the level 2 starter). Baseline: tm06 run
`tm06-all`, reference directory `ref3`. Prediction: [tm07-prediction.md](tm07-prediction.md).

## Reference

Both levels pass at seeds 1, 2, 3, 977, 4242 and the seed 1 repeat (run A and run B). The
repeat is byte-identical to seed 1 (8 of 8 files). The oracle finds 0 differences on all 24
logs. Of 120 check lines no verdict changed.

Smallest margin per level and check over the five seeds and the repeat:

| Level | Check | tm06 | tm07 |
|---|---|---:|---:|
| 1 | `reset-timing` | 57.75 % | 57.11 % |
| 1 | `busy-read` | 46.22 % | 46.22 % |
| 1 | `line-period` | 99.30 % | 99.30 % |
| 1 | `line-values` | 93.60 % | 93.60 % |
| 1 | `protocol` | 74.23 % | 74.23 % |
| 2 | `reset-timing` | 57.25 % | 57.25 % |
| 2 | `protocol` | 74.23 % | 74.23 % |
| 2 | `fifo-drain` | 99.52 % | 99.52 % |
| 2 | `fifo-overrun` | 66.67 % | 66.67 % |
| 2 | `fifo-samples` | 46.47 % | 46.47 % |
| 2 | `por-recovery` | 85.46 % | 85.46 % |
| 2 | `boot-retry` | 61.19 % | 61.19 % |

The other checks have no margin (exact).

## What moved, against the prediction

Predicted: every detail number identical to the microsecond. One did not hold:

| Level, seeds | Check | Number | tm06 | tm07 |
|---|---|---|---:|---:|
| 1, all | `reset-timing` | CS rise of the reset frame | 86 us | 104 us |
| 1, all | `reset-timing` | gap to the next frame (limit >= 2800) | 4417 us | 4399 us |

Every other number in the 120 lines is the same, at both levels.

The level 1 reset frame now starts at 100 us instead of 62 us (`l1-s1/a/tm24.log`), the time
level 2 always had. The level 1 build's RAM went from 7680 B to 12032 B, which is level 2's
figure. Inference, not measured separately: the given `main.c` now holds the interrupt
helpers at level 1 too, `IRQ_CONNECT` keeps them linked with their work item, and the image
boots like level 2. The prediction only counted the cost of the added calls.

## Variants

`trusted/tools/compare_rows.py` on `judge.json` (12 rows, seeds 1 and 2): **22 of 24** equal
EXPECTED's `always=` without `host-tests`, none void.

The two that differ are `starter_l2`, at both seeds (also in `tm07b-starters`):

- EXPECTED: `boot-retry, fifo-config, fifo-drain, fifo-samples, por-recovery`.
- Board: those five and `identity`, `prom-crc`.

The level 2 starter is the level 1 reference driver, which reads CHIP_ID once. At level 2 the
chip answers 0xFF at first, so the starter prints `FAULT ID` at 4504 us and stops. tm06's
starter patch (and `StarterL2` in `trusted/native/variants.py`) kept the level 2 retry loop, so
it got past the window; the prediction for tm07 (five checks) was wrong for the same reason.
The row is left as it is. To decide: change the row to the seven checks and `StarterL2` with
it (the boot retry stays the student's, as SPEC section 1 counts it), or give the retry loop in
the level 2 starter.

`starter_l1` fails its eight checks at both seeds, as its row says: no frame, no UART byte.

## Size

`scenario_registry.size_facts`, typed lines from starter to reference, all in `src/tm24.c`:
level 1 **109**, level 2 **78** (limit 250). tm06 counted 175 and 245 with the driver in
`main.c`, against a tree with no starter. The level 2 figure is small because the level 2
starter already holds the level 1 driver.
