# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely, skimmed main.c, token_protocol.h and the mock host.
The level 2.1 replay ring is already implemented; only persist_state() and
restore_state() are empty. The record helpers do all the bit packing and CRC.
Plan: persist_state builds a record, finds the first blank slot, writes it; if
the sector is full, erase and write slot 0. restore_state scans slots, picks the
highest-counter valid record, loads it, reports the counter over UART, then
compacts to slot 0 (or just erases on first boot).

Realism notes so far (for mentors):
- The starter erases sector 1 on boot and compacts after every reset; fine for
  a lab, but the erase/write in persist_state is not atomic: a power cut between
  erase and program loses the state. Real token would keep two sectors or
  append records and only erase when full, and advance the counter with the
  write (or use a monotonic counter with wear levelling).
- flash_erase_sector1 does not call flash_wait_idle() before programming CR
  (RM0090 says wait BSY=0 first). Harmless here since flash is idle at boot.
- erase on every AUTH gives ~10k cycles; acceptable lab simplification.
No hints needed.

## Block 1, run 1 (~min 10)
Doing: implemented persist_state (first blank slot, erase+slot 0 if full,
failure printed) and restore_state (scan valid slots, keep highest counter,
load, compact to slot 0 after unconditional erase, print restored counter/ring).
Expect: all 24 checks OK, boot log shows restored counter=4, replay_count=4.
Result: 28/28 passed first try. UART shows restored counter=4 replay_count=4
after the reset; all replay, precedence and power-cut checks green. Only the
expected Renode Unhandled-write warnings for PSIZE/PG. Total ~45 lines changed,
well within the 80-line block. No hints used.
Feeling: confidence 5/5, satisfaction 5/5. Clean lab, correct starter.
Mentor notes: students will trip on (1) erasing before loading the newest record
in restore_state (flash wipes the only copy), (2) trap 1: unerased words read
0x00000000 so record_is_blank() is false and programming fails silently unless
the sector is erased first, (3) confusing the full-ring condition for the stale
rule, (4) thinking replay identity includes seq. The black-box record helpers
make the flash controller details invisible; good. Realism caveat: non-atomic
erase+program in persist_state would lose state on a power cut mid-write, and
erasing every AUTH wears flash in real life.
BLOCK DONE