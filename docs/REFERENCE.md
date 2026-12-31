# CargoLog references and starters (build step 3)

| Tree | What it is |
|---|---|
| [reference/firmware-l1/src](../reference/firmware-l1/src) | level 1 reference: `cargo.Policy()` in C: pure functions, page-format driver, map rebuilt at mount, writing out of place, no collection |
| [reference/firmware-l2/src](../reference/firmware-l2/src) | level 2 reference: the level 1 files byte for byte where nothing changes, plus collection, four spare sectors, greedy victim, erase when a sector is taken, renumbering copies, retirement with the mark before the answer, fail bit read after program and erase |
| [firmware/src](../firmware/src) | level 1 starter: the original stubs, with `cl_flash_id`, `cl_flash_read` and the SPI setup they need moved into `cl_flash.c` per SPEC section 1 |
| [levels/2/firmware/src](../levels/2/firmware/src) | level 2 starter: the level 1 reference files with only `TODO(level 2)` comment lines added |

`levels/*/LEVEL` hold the level numbers. The reference sources have no `#if`/`#ifdef`, no smoke
switch name, no `printk`, no register address and no `switch`; `cl_flash.h` uses `#pragma once`.

## Design

- The pure functions use a mask table built once for `cl_code`/`cl_correct` (word-wise, not a bit
  loop) and a 16-entry CRC table. `cl_check` is gated by correction, page number and CRC.
- The driver configures `spi1` through devicetree and sleeps with `k_sleep(K_TICKS(1))` while the
  chip is busy; it returns `!(status & 4)` after a program or an erase.
- Level 1 mounts a map from the chip's oldest-to-newest sequence numbers, allocates round robin
  among blank unmarked sectors, and never erases.
- Level 2 keeps four free sectors before allocation; a collection copies corrected live pages
  with new sequence numbers, leaves the victim for a later erase when it is taken, retires a
  sector on a program or erase fail bit, and writes the mark program before answering.

## Numbers

Runs `cl06-pod2` (level 1), `cl06-pod3` and `cl06-pod4` (level 2): 40 of 40 seeds pass every
check at each level, and `judge.py` finds `first difference: none` against the model's twin on
all 80. Graded runs `cl06-pod5` (seed 1): level 1 reference 24/24 and level 2 reference 33/33;
the level 1 starter fails `host-tests` (36 of 229 cases right, 2/24), the level 2 starter fails
`answers` and `double` (28/33).

| A level (40 runs, 1 CPU) | wall s | processor s | peak MB |
|---|---|---|---|
| 1: least, middle, most | 33.39, 36.80, 39.94 | 33.29, 36.76, 39.73 | 821, 836, 883 |
| 2: least, middle, most | 68.01, 87.11, 98.20 | 67.98, 87.05, 98.13 | 1066, 1125, 1177 |

Margins over the 80 flown runs (`trusted/tools/flown_margins.py`): level 1 pages programmed
124 of 256 (52 %), level 2 erases 58 to 64 of 250 (74 %), level 2 longest answer 23.50 to
51.50 ms of 400 ms (87 %), fewest free sectors 2 at each level, longest mount 97.5 ms. The
smallest limited margin is level 1's 51.6 %, above 25 %. The full table is in
[SPEC-DELTA-cl06.md](SPEC-DELTA-cl06.md).

[typed_lines.py](../trusted/tools/typed_lines.py) `STARTER REFERENCE` counts the non-blank lines,
comments included, that the reference adds: level 1 `cl_pure.c` 105, `cl_flash.c` 32,
`cl_flash.h` 2, `cl_ftl.c` 107 (246; 343 before the starter took the driver read and id);
level 2 0, 0, 0, 98 (98). The SPEC estimate is 233 and 116; both levels are under 250.

[tests/test_reference.py](../tests/test_reference.py) holds the clean sources (D1), the starter
against the reference (D4), the line caps (D5), the level 2 shared files and the host suites of
both reference `cl_pure.c` files (the sample suite and 20 drawn grader suites).
