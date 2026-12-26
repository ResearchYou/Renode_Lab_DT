# Journal of Ana Georgescu

## Block 1, before run 1 (~min 12)
Read problem.md once fully. Implemented both functions in one go:
- persist_state: record_from_state, scan for first record_is_blank slot, if none erase sector and start at slot 0, then record_write. Reports failures on UART.
- restore_state: scan all 53 slots for record_valid, keep highest counter; if none, zero state and erase sector (first boot reads 0x00000000, not blank); if found, record_to_state, erase sector and rewrite that record to slot 0 (compaction at boot, so one erase per power-up max and slots stay available).
Expect: all 32 checks green, including STATE_IN_FLASH, FLASH_PROGRAM, FLASH_WEAR.
Realism note for mentors: a real chip reads 0xFF after erase, and on a real board partition the erase-at-boot plus rewrite means power loss between erase and write loses everything (acknowledged in the lab text). Also the boot line "TOKEN: resident secret loaded" prints before restore; fine.

## Block 1, after run 1 (~min 16)
Result: 32/32 on first run. STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR all green (1 erase per power-up). Took about 15 minutes total including reading; no hints needed.
Mentor notes:
- What mentors must explain: the sector never-erased reads 0x00000000 in this simulator vs 0xFF on real silicon (biggest trap for students who just scan for blank slots); and that "compact at boot" means erase+rewrite slot 0, which is safe here only because the lab never cuts power between erase and write. On real hardware you would keep two sectors or a journal so the erase isn't a window where the only copy is gone. Also the "erase at boot when nothing valid" is really "if no valid record, erase before first write".
- Other realism issues: the given flash driver ignores FLASH_SR error clearing (real STM32F4 needs writing 1s to clear error flags), and record_valid/record_is_blank do plain reads of flash without checking BSY; fine for the lab.
- Students will struggle mostly with: finding the highest counter among valid slots; tracking replay_next and ring order when restoring (ring order matters for RING_ORDER, so restore replay_next/replay_count from the record, not recompute); and wear counting if they erase on every persist or don't compact.
- Debug output via UART is nicely visible; the power-cut reboot lines make state transitions clear.
BLOCK DONE