# Instructor notes: level 3 (survive a power cut)

## What level 3 asks

After request 6 (`AUTH_103`) the host holds, Renode resets the board, and the
host resumes at request 7. RAM is cleared, so the counter and the 8-entry
replay ring must be kept in flash sector 1 (`0x08004000`, 16 KiB). The flash
driver, the record format (`struct token_record`, magic, CRC-8) and its helpers
(`record_is_blank`, `record_valid`, `record_read`, `record_from_state`,
`record_to_state`, `record_write`) are given; the student writes only
`persist_state` (after every accepted AUTH) and `restore_state` (at boot).

## The three checks the starter fails, and why

The starter passes the 21 checks before and around the reset (level 2.1 rules
are intact) plus `POWER_CUT`, and fails exactly:

- `LOW_NONCE_NOT_FULL` (request 7): expects OK with counter 5, because the
  restored ring has 4 of 8 pairs so the stale rule does not apply. Without
  flash the token starts at counter 0 and accepts it with counter 1.
- `REPLAY_DISTANCE_2` (request 8): expects `ERR_REPLAY` for a pair accepted
  before the reset; the empty ring accepts it.
- `REPLAY_SAME_SEQ` (request 9): expects `ERR_REPLAY` for the same reason.

## Reference solution in words

`persist_state`: `record_from_state(&rec)`; find the first slot with
`record_is_blank(slot)` and `record_write` there; if no slot is blank, erase
sector 1 with `flash_erase_sector1(0)` and write slot 0. `restore_state`: scan
all slots, keep the valid one with the highest `counter` (slot order is not
age after a compaction), `record_to_state` on it, print the restored counter
with `uart_uint`; then erase sector 1 and write the record back to slot 0 (or
just erase if nothing was valid). The record helpers make both functions
about 45 lines; the reference uses a word loop for the copy, but with the
`memcpy`/`memset` now in `main.c`, `newest = rec;` and `= {0}` link too.
The driver and record helpers are in the starter (yk-07, yk-08).

## Round 6 (l3c) findings

Six of six passed and no hints were requested. 5 of 6 lost a run to build
errors before any request ran:

- `undefined reference to 'memcpy'` from a struct assignment to a
  `struct token_record` (Ana, Andrei, Cristian, Darius, Sofia). `firmware`
  links `-nostdlib`, so the implicit copy has no definition; each worked
  around it with a word-by-word copy (some as a `record_copy` helper).
- `'NULL' undeclared` (Ana, Ioana) passing `NULL` to `flash_erase_sector1`;
  `main.c` included only `<stdint.h>`.
- Ioana and Sofia also ran once with only `persist_state` written (25/28,
  the three power-cut checks failing), which is the intended intermediate
  step; both passed after `restore_state`.

Ana could not exercise the erase-and-slot-0 path: the 24-request script
never fills the 53 slots, so that branch never runs. Several found the
`flash_controller Unhandled write ... PSIZE/PG` log noise alarming (stated
harmless in problem.md).

## What to say, per hint-ladder step

- Build fails on `memcpy` or `NULL`: say the build has no C library; `main.c`
  now defines `memcpy`/`memset` and includes `<stddef.h>`, so struct
  assignment, `= {0}` and `NULL` work; there is no `printf` (hint 1 area).
  If they still see it, check they did not remove the routines at the top.
- Starter run fails the three post-cut checks: the RAM state was lost; hint 1
  names the three checks and the two functions, hint 2 explains what must
  survive (counter 5 and 5 pairs before the cut; request 7 needs the counter,
  8 and 9 the ring).
- `persist_state` written, `restore_state` empty or failing: hints 3 to 6 cover
  saving a record, the blank-sector trap, choosing the newest record and
  compacting at boot; point them at the record helper section in problem.md.
- First boot writes nothing because the sector reads `0x00000000`, not blank:
  hint 4 (erase sector 1, write slot 0; erase in `restore_state` too).
- `restore_state` restores the wrong record: hint 5, newest is the highest
  `counter`, not the last valid slot.
- Reset after a restore loses state or sector fills: hint 6, compact at boot
  after loading, never erase before reading.
- Level 2.1 checks regress: hint 7, do not touch the replay rules; hint 8,
  keep `linker.ld` (`.bss > RAM AT > RAM` keeps the reset from wiping sector 1).