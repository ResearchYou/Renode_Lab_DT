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

## Hint 3: use the given driver
The flash driver is already in firmware/main.c: `flash_erase_sector1`, `flash_program_word`,
`flash_unlock`, `flash_lock` and `flash_wait_idle` work; you do not need to touch FLASH_CR
yourself. Call `flash_erase_sector1` before the first write, then `flash_unlock`, your
`flash_program_word` calls, and `flash_lock`. problem.md has the FLASH_CR sequence the driver
follows in case you want to know what it does.

## Hint 4: erase first, always
In this emulator a word that was never erased reads 0x00000000, not 0xFF, and programming it
"succeeds". If your code looks for the first 0xFFFFFFFF word to find a free slot, it finds none
on a fresh sector. Erase sector 1 when it holds nothing of yours, before the first write.

## Hint 5: a record format you can find again
Give every record a fixed size and a magic word, so `restore_state` can tell your records from
garbage and stop at the first word that is not one. Appending one record per accepted AUTH is
simpler than rewriting a block: the counter is the newest record's counter, the ring is the
newest 8 records' pairs.

## Hint 6: the sector fills up
16 KiB holds a few hundred small records. At boot, after you restored the state, erase the
sector and write the state back compactly (the ring plus the counter), so the log never runs
out of room. Never erase before you have restored.

## Hint 7: what must not change
Level 2.1's rules (pair identity, the 8-slot ring, the stale rule with `<`, the check order)
still apply after the cut, unchanged. Do not touch `linker.ld`: it already keeps `.bss` out of
flash, otherwise reloading the image at reset would zero the start of sector 1.
