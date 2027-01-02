# Hint ladder: stm32f4/yubikey-challenge-response, level 3 (survive a power cut)

## Hint 1: where to start
Run the untouched firmware once. 24 or a few more checks pass, by the draw (24 to 26), and
the rest fail: some requests after the power cuts (the token forgot its counter and its replay
ring when the RAM was lost), the three flash checks, and `drawn_replays`, the eight drawn
replays (some after a power cut). Everything you write is the two TODO functions persist_state and restore_state in
firmware/main.c. Read "The task" in problem.md first.

## Hint 2: what has to survive
After request 6 the token has accepted four AUTHs: the counter (4) and the four (nonce,
challenge) pairs in the ring. Request 7 needs the counter and the number of pairs, requests 8 and
9 need the pairs, the drawn replays after a power cut need the ring too, and request 27 needs
to know which pair is the oldest. All of it is in one record. It must be in flash sector 1 (0x08004000, 16 KiB) before the cut, so write after every
accepted AUTH (`persist_state`), and read it back once at boot (`restore_state`).

## Hint 3: how to save a record
The flash driver and the record format are already in firmware/main.c. You do not design a
layout or touch FLASH_CR. The helpers can turn the current RAM state into a record, tell you
whether a slot is blank, and write a record into a slot. What should happen when no blank slot
is left? If a write fails, print something with `uart_puts` so the log shows it. Real flash can
only be programmed once after an erase, and every erase wears it out: `FLASH_PROGRAM` fails when
you write the same slot twice, and `FLASH_WEAR` when you erase more than twice in one power-up.
So append into a blank slot and erase only when the sector is full.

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
state, and print the restored counter with `uart_uint` if you want to see it in the log.

## Hint 6: compact at boot, after loading
Once the newest record is loaded, erase sector 1 and put that same record back in slot 0, so
the sector starts fresh and never fills between power cuts. Load before you erase: erasing
first throws the state away. If there was no valid record, erasing the sector is all there is
to do.

## Hint 7: the replay rules stay
The pair identity, the 8-slot ring, the stale rule with `<` and the check order still apply
after the cut, unchanged; a drawn replay that carries the same nonce as a printed request beside
it, before it or after it, with a challenge the ring holds, is a replay because its pair is in
the ring. They are already in the starter. Only persistence is new.

## Hint 8: leave the linker alone
Do not touch linker.ld: `.bss` is already placed `> RAM AT > RAM`, so loading the image again
after a power cut does not write zeros over the start of sector 1. If the build says that the
image loads something into flash sector 1, linker.ld was changed.
