# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem, saw the example and the TODOs in main.c. Two functions to fill: persist_state and restore_state. The helpers record_from_state / record_write / record_valid are already there. Plan: write persist_state first, run once to see records being written.

## Block 1, run 1 (~min 20)
Did: implemented persist_state, scans for first blank slot, erases sector if full, writes record and prints slot.
Expect: records persisted after every AUTH; boot still doesn't restore so power-cut checks fail.
Result: 25/28. Persist log lines show counter=1..13 slot=0..16. Exactly the 3 power-cut checks fail (LOW_NONCE_NOT_FULL got counter 1, REPLAY_DISTANCE_2 and REPLAY_SAME_SEQ accepted). Other 25 green.
Feeling: confidence 4/5, frustration 1/5. Cool, the record writing works on first try.
Next: implement restore_state to find newest valid record, load it, compact sector.

## Block 2, run 2 (~min 22)
Did: implemented restore_state: scan all slots for valid record with highest counter, load it, print counter, erase sector 1 and write it back to slot 0.
Expect: boot prints restored counter=4 and all checks pass.
Result: 28/28 ALL PASS. Boot showed restored counter=4, then persisted counter=5 slot=1. All 28 checks green.
Feeling: confidence 5/5, frustration 1/5. Done in 2 runs, no hints. The flash stuff was hidden in the helpers so it wasn't that bad.
BLOCK DONE