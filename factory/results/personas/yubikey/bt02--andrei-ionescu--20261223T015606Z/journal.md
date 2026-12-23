# Journal of Andrei Ionescu

## Block 1, run 1 (~min 4)
Doing: read the starter before the problem, as usual. main.c already has the CRC, guard, replay ring, stale rule and the flash driver, so only persist_state and restore_state were empty. Filled both in one go: persist builds the record with record_from_state(), scans for the first blank slot with record_is_blank(), erases sector 1 and uses slot 0 if none is blank, then record_write() and prints a debug line. restore scans all slots for record_valid() with the highest counter, record_read()s the winner, loads it with record_to_state(), then erases sector 1 and writes the same record back to slot 0; prints the restored counter. (source: firmware/main.c TODO comments + problem.md Level 3).
Expect: builds clean, firmware runs, power-cut checks pass (LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ), boot shows restored counter=4.
Feeling: confidence 4/5, frustration 1/5. Straightforward once you read the provided helpers; half the work is already written for us. Curious how Renode behaves with these "Unhandled write" flash bits.

## Block 1, run 1 result (~min 6)
Result: ALL TOKEN SECURITY CHECKS PASSED on the first try — 16/16 functional, 6/6 replay, 2/2 precedence, POWER_CUT green. UART shows "restored counter=4 ring=4" after the reset, and requests 7-24 behave exactly as the table predicts.
Felt: confidence 5/5, frustration 1/5. The flash controller spams "Unhandled write ... PSIZE/PG" warnings in the Renode log, which looks scary at first, but the driver comment and problem.md both say they are harmless. Honestly this level was mostly reading the TODO comments; the record helper layer did the heavy lifting. In industry I'd not erase a whole sector on every AUTH — wear levelling / rotating slots matters — but here writing to the next blank slot and compacting at boot is fine until the sector fills (we got to slot 11 of ~44 before the script ended).
Next: done. Nothing left to change.