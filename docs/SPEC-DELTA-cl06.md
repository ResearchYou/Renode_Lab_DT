# SPEC changes after cl06 (the C references and starters)

No requirement, limit or check of SPEC.md was changed. The reference in C follows
`cargo.Policy()` at level 1 and `cargo.Fw` at level 2; its logs are the twin's line for line on
all 80 flown runs and on the seed 1 flights of `cl06-pod1` (`judge.py`: `first difference: none`).

## Margins measured with the reference in C (replaces the model guesses of SPEC "Margins")

`trusted/tools/flown_margins.py` over the 80 runs of `cl06-pod2`, `cl06-pod3`, `cl06-pod4`:

| Level | Quantity | Least | Most | Limit | Margin of the most |
|---|---|---:|---:|---:|---:|
| 1 | longest answer (us) | 1254 | 1419 | 400000 | 99.6 % |
| 1 | erase commands | 0 | 0 | 250 | 100.0 % |
| 1 | pages programmed | 124 | 124 | 256 | 51.6 % |
| 1 | fewest free sectors | 2 | 5 | - | - |
| 1 | longest mount (us) | 89993 | 90759 | - | - |
| 2 | longest answer (us) | 23500 | 51501 | 400000 | 87.1 % |
| 2 | erase commands | 58 | 64 | 250 | 74.4 % |
| 2 | pages programmed | 1005 | 1102 | - | - |
| 2 | fewest free sectors | 2 | 3 | - | - |
| 2 | longest mount (us) | 96241 | 97452 | - | - |

The longest flown answer is 51.5 ms, not the model's 43.1 ms (the C driver's tick roundings);
the most erases are 64, not the model's 66. Level 1 programs 124 pages of the 256 the chip has
(224 usable good pages), leaving at least 2 free sectors after the five abandoned open sectors.
Every row with a limit keeps at least 25 % (smallest: level 1 pages, 51.6 %).

## Starters

The level 1 starter's stubs pass 36 of 229 host cases (the stub `cl_newer` false and
`cl_check` `CL_BAD` match the cases that expect those values), not 0. The level 2 starter (the
level 1 reference plus TODO lines) fails `answers` and `double` (28/33) at seed 1 in
`cl06-pod5`: after 240 writes `full` leaves the page with two flips and its write unacknowledged,
so a later mount drops it and the read answers `empty` (failing `double`).

## Typed lines

Final counts are 246 at level 1 (105, 32, 2, 107 in the four files) and 98 at level 2 (0, 0, 0,
98), beside the SPEC estimate 233 and 116. The first count at level 1 was 343; after moving
`cl_flash_id`, `cl_flash_read` and their SPI setup into the level 1 starter (SPEC section 1) and
keeping the reference compact it is 246. Both are under 250.
