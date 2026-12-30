# uv17: prediction, written before the images are built

What changes in the images: the comparisons of `startup-sequence` and `fail-safe-flash` allow 5 ms beyond each end of a
stated range, and the flash after RESET is counted from RESET, not from the half period of the fail-safe flash that RESET
interrupts. Found by the audit of 30 Dec with the host model: start-up flash set to 1000 ms failed at 18 of 18 runs
(999.7 ms on the bench's clock), all red set to 300 ms at 6 of 6, a flash of 2500 ms after RESET at 12 of 12.

| row | level | result |
|---|---|---|
| `ranges_low`, `ranges_high` | 1, 2, 3 | pass at both seeds |
| every row of uv15 and uv16 | 1, 2, 3 | the same failing checks: no mutant lies within 5 ms of a range's end |
