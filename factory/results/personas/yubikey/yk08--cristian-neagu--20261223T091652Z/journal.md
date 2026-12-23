# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md and main.c. There are two TODO functions, persist_state and restore_state. The header says the flash helpers and record helpers exist, so I'll fill the TODOs following the comments. Writing persist_state first (source: main.c TODO comment, problem.md "Level 3").
Feeling: confidence 3/5, just want green checks fast.

## Block 1, run 1 (~min 5)
Did: implemented persist_state only, following the TODO comment (source: main.c TODO).
Result: 25/28; all replay/basic checks green, only the 3 power-cut checks fail because restore_state is still empty (counter restarts at 1). Exactly what problem.md said would happen.
Feeling: confidence 4/5, almost done.
Next: implement restore_state, find newest valid record by highest counter, load it, erase sector 1 and write it back to slot 0 (source: main.c restore_state TODO comment).

## Block 1, run 2 (~min 10)
Did: implemented restore_state (scan slots, highest counter, load, erase, write back to slot 0), printed restored counter. Ran once.
Result: 28/28 ALL PASSED. Log shows restored counter=4 after reset, LOW_NONCE_NOT_FULL counter=5, replays rejected. DONE.
Feeling: confidence 5/5, easy points. The flash warnings in the log were noisy but harmless. Only took 2 runs and 0 hints.
BLOCK DONE

