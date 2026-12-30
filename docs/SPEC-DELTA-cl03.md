# SPEC changes after cl03 (level 2 flown in Renode, runs `cl03-p1` to `cl03-p4`)

`cargo.py` was unchanged. Every level 2 row (seeds 1..3, plain also 4, 5, and five runs with the
code bit by bit) failed exactly the model's checks, and each log is the model's line for line, times
aside, when the model writes the bench's data (point 3).

## 1. A wrong row and the bench's 500 ms

`waits_the_datasheet_maximum` has one answer of 808 ms in each of seeds 1..3 (model: 806). A bench
that drops a request after 500 ms makes it fail `answers` too, against section 6. The bench now
waits 2 s at level 2 (level 1: 500 ms). The statement should name the value.

## 2. `ignores_fail_bit` reads the fail bit after an erase

Section 6 says "the fail bit is not read". `cargo.Fw` ignores it after a program only; after an
erase it retires the sector. The smoke firmware follows `cargo.py`.

## 3. A program cut after 249 bytes depends on the data

Byte 249, the code word's high byte, stays FF. The page decodes if that differs from the true byte
in at most one bit. So old or new after such a cut depends on the data: plain seed 1 parted from
the model at line 4499 (`cl03-p1`) with the model's data and not at all with the bench's
(`judge.py` now flies its twin with them). `erases_victim_before_copying` seed 2 fails `torn` and
`correct` with the bench's data, not with the model's. A statement may not promise either.

## 4. Level 1 rows outside the model (seed 1)

| Row | Failed checks |
|---|---|
| `copy_in_processor_flash`, `copy_in_upper_ram` | durable, torn, correct, image |
| `hangs_after_a_cut` | all but `run-completes` |
| `resets_in_a_write` | answers |

The copy rows fail `image` too: a cut after 256 bytes leaves the new page on the chip, the firmware
never wrote its copy, the first read after the restart fixes the page as old, and the depot reads
the new one.

## 5. What a cut leaves

Measured with `CL_PROBE` (`cl03-p4`): SRAM holds 0xA5, the flash FF; `rom1`, `rom2` and the
external bank read 0 and keep nothing; the CCM is not mapped in Renode's F4 and reads 0. **Two
things still live through a cut:** the RTC backup registers (`0x40002850` on) and `FLASH_OPTCR`
(`0x40023C14`, its write-protect bits, after the unlock keys). The option bytes' own region takes
no write. Since the review the reset macro sets both back: the same probe (`cl03r-p1`) finds 0 and
`0FFFAAED` after each of six cuts, and the logs of plain level 1 and level 2 at seed 1 keep every byte.

Since the fill now comes before the program is loaded, `.noinit` and `.bss` start as 0 after a cut,
as at the first power-on (cl02: 0xA5).
