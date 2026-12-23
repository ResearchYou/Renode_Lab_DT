# Hint ladder: stm32f4/yubikey-challenge-response, level 3 (survive a power cut)

## Hint 1: where to start
Run the untouched firmware once. 21 requests pass and three fail, all after the power cut
(LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ): the token forgot its counter and its
replay ring when RAM was cleared. Everything you write is the two TODO functions persist_state
and restore_state in firmware/main.c. Read "Level 3: survive a power cut" in problem.md first.

## Hint 2: what has to survive
After request 6 the token has accepted five AUTHs: the counter (5) and the five (nonce,
challenge) pairs in the ring. Request 7 needs the counter, requests 8 and 9 need the ring. Both
must be in flash sector 1 (0x08004000, 16 KiB) before the cut, so write after every accepted
AUTH (`persist_state`), and read them back once at boot (`restore_state`).

## Hint 3: use the given helpers
The flash driver and the record format are already in firmware/main.c. You do not design a
layout or touch FLASH_CR. `persist_state` is: `record_from_state(&rec)`, then the first slot
where `record_is_blank(slot)` is true, then `record_write(slot, &rec)`. `restore_state` is: for
every slot with `record_valid(slot)`, `record_read` it and keep the one with the highest
counter; then `record_to_state(&newest)`. Write `persist_state` first and run once.

## Hint 4: a fresh sector is not blank here
In this emulator a word that was never erased reads 0x00000000, not 0xFFFFFFFF, so on the first
boot `record_is_blank` is false for every slot. When no slot is blank, `persist_state` erases
sector 1 with `flash_erase_sector1(0)` and writes slot 0; `restore_state` erases sector 1 even
when it found no valid record, so later writes find blank slots.

## Hint 5: the newest record is the highest counter
Do not take the last valid slot: after a boot compacts the sector, slot 0 holds the restored
record and later records follow it. Compare `counter` and keep the largest.

## Hint 6: compact at boot, after loading
After `record_to_state`, erase sector 1 and write the same record back to slot 0 with
`record_write`, so the sector never fills between power cuts. Load first, then erase: erasing
before you have read the newest record throws the state away.

## Hint 7: what must not change
Level 2.1's rules (pair identity, the 8-slot ring, the stale rule with `<`, the check order)
still apply after the cut, unchanged. Do not touch `linker.ld`: it already keeps `.bss` out of
flash, otherwise reloading the image at reset would zero the start of sector 1.
