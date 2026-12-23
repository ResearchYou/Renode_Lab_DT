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

## Hint 3: how to save a record
The flash driver and the record format are already in firmware/main.c. You do not design a
layout or touch FLASH_CR. The helpers can turn the current RAM state into a record, tell you
whether a slot is blank, and write a record into a slot. What should happen when no blank slot
is left? If a write fails, print something with `uart_puts` so the log shows it. Erasing on
every AUTH would wear real flash out: the `flash_wear` check counts sector erases during the
run, so append into a blank slot and erase only when the sector is full.

## Hint 4: a fresh sector is not blank here
In this emulator a word that was never erased reads 0x00000000, not 0xFFFFFFFF, so on the first
boot no slot looks blank even though it holds nothing. Erase sector 1 when you have no free
slot; and have `restore_state` leave the sector erased when it finds no valid record, so later
writes find blank slots. Remember the sector is the only place the state lives between an
erase and the next write; the lab never cuts power between the erase and the write that follows.

## Hint 5: the newest record is the highest counter
Do not take the last valid slot: after a boot compacts the sector, slot 0 holds the restored
record and later records follow it. Look at every valid slot, read it, and keep the one with
the highest `counter`; ignore slots whose magic or CRC is bad. Load that record into the RAM
state, and print the restored counter with `uart_uint`.

## Hint 6: compact at boot, after loading
Once the newest record is loaded, erase sector 1 and put that same record back in slot 0, so
the sector starts fresh and never fills between power cuts. Load before you erase: erasing
first throws the state away. If there was no valid record, erasing the sector is all there is
to do.

## Hint 7: level 2.1 must still hold
The pair identity, the 8-slot ring, the stale rule with `<` and the check order still apply
after the cut, unchanged. Only persistence is new.

## Hint 8: leave the linker alone
Do not touch linker.ld: `.bss` is already placed `> RAM AT > RAM`, so reloading the image at
reset does not zero the start of sector 1. Moving it back would make the saved flash state
disappear on every reset.
