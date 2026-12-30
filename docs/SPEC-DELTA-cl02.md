# SPEC changes after cl02 (level 1 flown in Renode, run `cl02-p4`)

`cargo.py` was unchanged in this step. Seeds 1..3 of every level 1 row and seeds 4, 5 of the plain smoke were
judged beside the twin: the failed checks are the same on 23 of 26 runs, and the log is the same
line for line (times and data crcs aside) on those 23. The three others are one row.

Taken over by the hub's `cargo.py` and SPEC on 30 Dec: the supply now goes after an early answer (26 of
26 runs agree), the times are the measured ones, and the level 2 answer limit is 400 ms, since a
bit-by-bit code with slow choices needs up to 245 ms.

## 1. `answers_before_program_ends` also fails `durable` and `image`

- Old (SPEC section 6, level 1): "`answers_before_program_ends` ... always: stored".
- New: "always: stored, durable, image" (seeds 1..3 flown; `torn` did not fail).
- Lines (seed 1): run `107696 PROG page=15 ...` / `107697 ANS n=16 st=done ... stored=0` /
  `107896 CUT during=prog`; twin `PROG page=15` / `CUT during=prog`, no `ANS`. Later the run has
  `read 28 of page 11: empty, not the last acknowledged page`.
- Wrong side: the **twin**, against SPEC section 3 (R2, R4). In `Chip.program` the cut is raised
  inside the program call, before the fake can answer (`defer`). A firmware that answers early has
  answered before the supply goes, so it has lost an acknowledged write. Step 2 of the build order
  should let `fly` cut after the answer, and `test_cargo.py`'s sets for this row then change.

## 2. Times (section 9, assumed constants)

Least / middle / most over the five plain runs; `trace.log`, `cargo.log` and the console.

| Old (model, us) | New, measured in Renode (us) |
|---|---|
| program as the firmware sees it 1000 | 537 / 600 / 1014 |
| erase as the firmware sees it 5500 | 5003 / 5745 / 5991 (`CL_MEASURE` runs, 3 seeds and 1 bit-by-bit) |
| one page read and decoded 50 | read 288 (the 260-byte frame, polled); decode 95 word-wise, 330 bit by bit |
| work around a request 50 | 16 / 16 / 18 (a read answered `empty`) |
| cold start to the mount 20000 | 293 (`BOOT` to the first `03` frame) |
| (mount) | 83421 / 85633 / 90201 word-wise; 81264 / 95466 / 116221 bit by bit |

A level 1 run is 1.8 s of virtual time, not 1.3 s. Side wrong: the assumed constants. No limit of
level 1 depends on them; level 2's answer-time margin must be taken again after its first flights.
The mount is mostly the SPI read (73.7 ms for 256 pages), so a faster code saves little.

## 3. Additions the statement needs (the datasheet was silent)

- While busy, any command but `05` is ignored; a read then returns FF.
- A program that is not 260 bytes or not page aligned is ignored.
