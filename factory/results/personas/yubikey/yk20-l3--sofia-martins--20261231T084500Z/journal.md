# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. The task: two functions, persist_state and restore_state.
Abbreviations checked in the Glossary: HID, nonce, challenge, MAC, CRC-8, guard, touch,
sector all defined. "Record", "slot", "blank", "valid" are defined in the helper table.
Math/state idea: a record is a snapshot (counter, replay_count, replay_next, 8 ring pairs,
magic, CRC-8). To keep history without overwriting, append to the next blank slot; only
erase when no slot is blank. First boot is special: never-erased flash reads 0x00000000,
so slots are neither blank nor valid until we erase once (source: problem.md "Two facts").
The lab never cuts power between erase and write (source: problem.md). At most 2 erases per
power-up allowed.

Plan: write persist_state first (~loops over slots, erase only if full), run once, then
write restore_state in the next block.

## Block 1, run 1
Doing: implemented persist_state: build record, find first blank slot, erase only if none,
write. Expect: compile OK; without restore_state the post-cut requests probably fail, but
STATE_IN_FLASH may go green.
Result: compiled with unused-function warnings for restore helpers. 26/32: first power-up
all green; after each cut counter restarts at 1 because restore_state is still empty.
STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR all PASS (erases per power-up 1, 0, 0).
Feeling: confidence 4/5, good; the persisting half works and uses only 1 erase on first boot.
Next: implement restore_state to scan valid slots, pick highest counter, load it, then
compact (erase and write the loaded state once) so every power-up starts with blank slots.
## Block 2, run 2 (~min 22)
Doing: write restore_state. Scan slots 0..RECORD_SLOTS-1, keep valid slot with highest
counter (two states never share a counter, source: problem.md "The task"). If none, set the
empty state (counter/count/next 0, ring zeroed) and erase the never-erased sector (source:
problem.md fact about 0x00000000 and hint 6 compact at boot). If found, load it with
record_to_state, erase the sector, then rewrite the loaded state once into slot 0 so the
next power-up never needs an erase mid-run.
Expect: LOW_NONCE_NOT_FULL gets counter 5 and the replay checks after both cuts pass.
Feeling: confidence 4/5, the logic follows directly from the highest-counter rule.
Result: all 32/32 checks PASS. State restored after both cuts; counters continue 4->5 and
13->14; replay ring order survived. FLASH_WEAR erases per power-up 1, 1, 1. Slowest last
answer 4.7 ms (limit 14 ms). Typed 34 lines this block, cost 22.7 minutes.
Feeling: confidence 5/5, relieved; the math/state model matched the flash records directly.
Note for feedback: problem text was clear, but the sentence about "no slot looks blank"
on first boot was the one thing I had to re-read twice; hint 6 confirmed compacting at
boot is intended.
BLOCK DONE

