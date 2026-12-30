# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looked at the table of requests and the "record helpers" section. Looks like two functions to write: persist_state and restore_state. There are helpers record_from_state, record_to_state, record_is_blank, record_valid, record_read, record_write, flash_erase_sector1. 53 slots, 28 requests, so just find a blank slot and write. First boot slots read 0x00000000 so none look blank -> erase sector 1 once (allowed 2 erases per powerup). restore scans all slots, keeps valid one with highest counter. Not sure about C types but the helpers hide pointers mostly. Let me write it.

## Block 1, before run 1 (~min 8)
Doing: implemented persist_state (find first blank slot via record_is_blank, else flash_erase_sector1 then slot 0; record_from_state + record_write) and restore_state (scan slots, pick valid max counter, record_to_state, else zero state). Source: problem.md "The record helpers" and function comments.
Expect: STATE_IN_FLASH and the post-power-cut requests go green.

## Block 1, after run 1 (~min 35)
Result: 32/32 green on the first submit! STATE_IN_FLASH, FLASH_PROGRAM, FLASH_WEAR all pass. Erases per power-up 1, 0, 0.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised, the helper functions did all the scary flash stuff. Writing it took more lines than I thought (typing-left said 32 lines, cost 32 min), had to squeeze lines to fit the 40-line cap. First boot needed an erase because the slots read 0x00000000, just like the note said.
Next: nothing, done. Could've used fewer prints but whatever, it works.

BLOCK DONE