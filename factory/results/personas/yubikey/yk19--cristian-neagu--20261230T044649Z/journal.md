# Journal of Cristian Neagu

## Block 1, start (min 0)
Skimmed problem.md, mostly ignored the details. The starter already has record helpers, so I just pattern-matched: persist = make record, find first blank slot, erase if none, write. restore = scan valid slots, keep highest counter, load it; else zero. Should be ~45 lines. Running now.

## Block 1, run 1 (min ~5)
Doing: wrote persist_state (find blank slot, erase+slot 0 if none, record_write) and restore_state (scan valid slots, keep highest counter, record_to_state; zero if none).
Expect: maybe FLASH_WEAR or STATE fails because fresh sector reads zero, not blank.
Result: 32/32 first try, all green. STATE_IN_FLASH and FLASH_PROGRAM pass, FLASH_WEAR shows 1, 0, 0 erases.
Feeling: confidence 5/5, happy — fast green loop. The helpers did all the work.
Next: done. BLOCK DONE