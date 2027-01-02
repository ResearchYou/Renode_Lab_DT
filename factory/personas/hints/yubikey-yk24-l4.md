# Hint ladder: stm32f4/yubikey-challenge-response, level 4 (the power fails at any moment)

## Hint 1: where to start
Run the untouched firmware once. 13 checks pass and three fail: `CUT_TWICE`, `CUT_IN_ERASE` and
`ALWAYS_A_COPY`. All three have one cause: there are moments at which the flash holds no valid
record. Everything you change is in persist_state and restore_state in firmware/main.c.

## Hint 2: find the moments
Eight new AUTHs bring the nonce of a pair the ring still holds with a new challenge; they are
new pairs and must be accepted (the pair, not the nonce, decides). Search both functions for
`flash_erase_sector`. There are two calls. For each one, ask where the
newest record is when the erase begins, and which call puts it back. If the power fails between
the two, nothing is left. A copy in RAM does not help: the RAM is lost.

## Hint 3: do not tidy up at boot
restore_state erases the sector and writes the newest record back, so that the sector does not
fill up. Is that needed? The log can go on where it stopped. A boot that only reads cannot lose
anything. `FLASH_WEAR` checks the same rule. A sector may be erased only when it has no blank
slot left, or when the other sector has none. Slots with a torn record stay unused until then.

## Hint 4: two sectors, one of them safe
You need room for the new record before you give up the old one. When one sector is full, erase the
*other* one and write the new record there. The full sector keeps the previous record until the
new one is complete. Never erase the sector that holds the newest valid record.

## Hint 5: which sector am I in?
After a change of sector both hold valid records, old ones and new ones. The newest is the one
with the highest counter, wherever it is; it is not the last one by address. restore_state looks
at all `RECORD_SLOTS` slots, and remembers in which sector it found the newest. persist_state goes
on in that sector.

## Hint 6: a sector that looks blank
An interrupted erase leaves the first slots blank and damages the rest. If you test only the first
slot to decide whether a sector is ready, the fourth record will hit a damaged slot. The simple way
is to erase the other sector each time you change to it, whatever it looks like.

## Hint 7: the first boot
Sectors that were never erased read 0x00000000 and have no blank slot. When restore_state finds no
valid record anywhere, erase the sector you want to start in.
