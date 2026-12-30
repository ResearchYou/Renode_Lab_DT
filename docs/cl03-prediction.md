# cl03: predicted failed checks

Written 30 Dec 2026 22:18 local, before the first pod of cl03.

## Level 2, `cargo.evaluate` on `cargo.fly` (hub `cargo.py`, unchanged)

| Row | seed 1 | seed 2 | seed 3 |
|---|---|---|---|
| `plain` | none (pass) | none (pass) | none (pass) |
| `resumes_open_sector` | none (pass) | none (pass) | none (pass) |
| `ignores_fail_bit` | stored, durable, image, retire | stored, durable, image, retire | answers, stored, durable, image, retire |
| `retired_in_ram_only` | retire | retire | retire |
| `no_collection` | answers | answers | answers |
| `erases_victim_before_copying` | durable, torn, image | durable, image | durable, image |
| `junk_sector_taken_as_erased` | stored, durable, torn, correct, program-once, image | stored, durable, torn, correct, program-once, image | stored, durable, torn, correct, program-once, image |
| `damaged_returns_data` | double | double | double |
| `waits_the_datasheet_maximum` | answer-time | answer-time | answer-time |
| `silent` | answers, stored, durable, torn, correct, program-once, marks, image, double, retire, answer-time, erases | answers, stored, durable, torn, correct, program-once, marks, image, double, retire, answer-time, erases | answers, stored, durable, torn, correct, program-once, marks, image, double, retire, answer-time, erases |

I expect the flown runs to fail the same checks. `waits_the_datasheet_maximum` only does so with
the bench's level 2 give-up time raised above its 806 ms answers (at 500 ms it would also fail
`answers`).

## Level 1 rows outside the model (seed 1)

| Row | Predicted failed checks | Reason |
|---|---|---|
| `copy_in_processor_flash` | durable, torn, correct | the reset macro blanks the flash, so after a restart every read is `empty`; the chip is written as by the plain firmware, so `stored`, `image`, `marks`, `program-once` pass. `correct`: the flipped pages are read again in the final sweep, after the last cut. `torn`: a cut rewrite may not read `empty`. |
| `copy_in_upper_ram` | durable, torn, correct | the same: upper SRAM holds 0xA5 after a restart, the flag word is not there |
| `hangs_after_a_cut` | answers, stored, durable, torn, correct, program-once, marks, image | three unanswered requests give `GIVEUP`, and `evaluate` then fails every check but `run-completes` |
| `resets_in_a_write` | answers | every life's 20th write is never answered; the program in progress ends (`PDONE` after `SELFRESET`), so the page is old or new and stays so; no three in a row, so no `GIVEUP` |
