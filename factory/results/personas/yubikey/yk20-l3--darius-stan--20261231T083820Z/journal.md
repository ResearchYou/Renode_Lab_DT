# Journal of Darius Stan

## Block 1, run 1 (~min 0)
Doing: read problem.md, mostly the examples table and the record helpers. Wrote persist_state: take record from state, find first blank slot, write it; if no slot, erase sector and write slot 0. Still left restore_state empty.
Expect: STATE_IN_FLASH goes green, restore after power cut still broken.
Result: pending.
Feeling: confidence 3/5, tired 3/5. C looks okay when it is just calling helpers.
Result: 26/32. STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR green. All the after-cut checks red because restore_state is empty (counter comes back 1).
Feeling: confidence 4/5, tired 3/5. Online judge says next bug is obvious.
Next: write restore_state — scan valid slots, keep highest counter, erase and rewrite slot 0 (source: hint in report says restore_state and problem.md "newest record is highest counter"; erase at boot because first sector reads zeros, source: problem.md "Two facts that cost time").

## Block 1, run 2 (~min 18)
Doing: wrote restore_state: loop slots, record_valid + record_read, keep highest counter; then flash_erase_sector1, record_write(0, &best), record_to_state(&best).
Expect: all the red counters/replay checks go green.
Result: 32/32 all green. STATE_IN_FLASH, FLASH_PROGRAM, FLASH_WEAR pass, 1 erase per power-up. Done in two submits.
Feeling: confidence 5/5, tired 4/5. Nice, faster than Codeforces.
Next: nothing, all checks passed.

BLOCK DONE