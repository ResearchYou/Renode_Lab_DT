# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Doing: ran the untouched starter first to see what's red. Only 3 fail: LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ, all after the reset. The hint says state must live in flash sector 1 (source: run-1 report hint).
Feeling: confidence 4/5, frustration 2/5. Everything else is already green, I just need to save/load the record.
Next: fill in persist_state and restore_state using the given record helpers (source: main.c record helpers and problem.md "Level 3").

## Block 1, run 2 (~min 16)
Doing: implemented persist_state to write the record to the first blank slot or erase sector 1 and use slot 0 when full; restore_state scans valid records for the highest counter, loads it, prints it and compacts to slot 0.
Expect: all three power-cut checks go green.
Result: all 28/28 passed. Boot prints restored counter=4 after the reset and the three failing replay checks are green.
Feeling: confidence 5/5, frustration 1/5. Took two runs total, nice and fast.

BLOCK DONE