# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom, then main.c around the TODO functions. I understand the driver and record helpers are already there; I just need to fill persist_state and restore_state.
Plan: in persist_state use record_from_state, find first record_is_blank slot, erase if full, record_write. In restore_state scan valid slots, keep the one with highest counter, load it, erase and compact to slot 0. If no valid record, reset globals (RAM is garbage) and erase sector.
Feeling: confidence 3/5, a bit nervous about the flash wear limit and the initial 0x00000000 sector.
Next: edit the two functions and run the twin.

## Block 1, run 1 (~min 35)
Doing: implemented persist_state (find blank slot from 0, erase if full, record_write) and restore_state (scan valid slots, pick highest counter, reset globals if none, erase and compact newest to slot 0).
Expect: all checks should pass, erase count 1 per power-up.
Result: 32/32 passed first try! STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR all green (erases 1,1,1). Felt great, confidence 5/5. The main surprise was just how easy the helpers made it once I read the record format carefully.
Feeling: confidence 5/5, relief, a bit proud it worked on the first run.
Next: done, write feedback.
BLOCK DONE