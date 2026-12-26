# Journal of Cristian Neagu

## Block 1 (~min 0-20)
Skimmed problem.md and the stubs. proto.c looks already filled in; chain.c TODO1/2 and bms startup/step are the blanks. Implemented CRC-16/CCITT, frame build/parse with sync/short/len/crc order, record decode big-endian, chain_transact with per-hop timeout and retries, and auto-address returning the chain count. Did not run yet; startup/precharge still stubbed. Feeling: fine, bit of a wall of text but pattern is familiar from Go byte parsing.
Next: write bms_startup and the precharge state machine (F6 timeout/retry), then run the twin.
BLOCK DONE

## Block 2 (~min 36)
Doing: filled bms_startup (wait 300 ms, AUTO_ADDRESS, PING 1..4) and the precharge state machine (state 1 at 600 ms, 400 ms timeout -> open, set F6 flag, retry 200 ms later, close mains at 90 % pack then open precharge relay).
Expect: auto-address and precharge green; maybe other checks too since proto/control looked already done.
Feeling: curious why proto.c was already complete, but not complaining. Confidence 3/5.
Next: run the twin.

## Block 2, run 1
Result: bad frame at 0.309s, AUTO_ADDRESS CRC wrong (a503010001ba5b). The setup round never started.
Root cause: my CRC covered n+4 bytes instead of n+3, including one uninitialized CRC byte. Fixed build and parse length to cover len..payload.
Expect: AUTO_ADDRESS/CRC green on rerun.

## Block 2, run 2
Result: 34/34, all 18 checks green; SoC 400/400 within 5%, balance cell 13 bled 3 s, F6/F4/F5/F7/F9 all passed.
Feeling: nice, quick loop, mostly just two off-by-one CRC lengths. Confidence 5/5. Done.
BLOCK DONE

