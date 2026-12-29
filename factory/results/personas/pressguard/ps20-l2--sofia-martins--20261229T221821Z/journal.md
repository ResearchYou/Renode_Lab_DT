# Journal of Sofia Martins

## Block 1, start (~min 0)
Doing: read problem.md carefully and the fixed headers pressguard.h, pg_codec.h, supervision.h. Made a glossary list of every abbreviation (PDU, OSSD, NC/NO, TDC/BDC, CRC). Terms I did not know before: CRC (source: problem.md Glossary: transport checksum CRC-16/CCITT-FALSE and safety CRC-32), black channel, passivation, reintegration (source: problem.md Glossary).
Math notes: CRC-32 is a bitwise loop with polynomial 0xEDB88320, init 0xFFFFFFFF, final XOR 0xFFFFFFFF (source: problem.md "CRC-32" and problem.md check values). The connection id is four little-endian bytes hashed BEFORE the PDU bytes (source: problem.md "Connection ids" and worked example lines 206-218).
Expect: started with check to see the starter status.
Result: SUMMARY pass=14 fail=10. Failing: crc32 check value, input/output vector, 3 supervision tests, plus stroke/scan tests that depend on communication never starting.
Feeling: confidence 2/5, confusion 2/5. The problem is very dense and full of abbreviations, but the worked example gives a concrete byte sequence I can test against.
Next: implement TODO 1 in pg_codec.c first (CRC functions, pack/check, classify), since supervision and the press cannot work until telegrams are accepted.

## Block 1, after codec edit (~min 35)
Doing: implemented pg_crc32 (polynomial 0xEDB88320, init/final XOR 0xFFFFFFFF), pg_crc32_conn (folds conn_id as 4 LE bytes first, source: problem.md worked example lines 206-218), INPUT/OUTPUT/XSTATE build and check, and pg_classify (crc / sequence / ok, synced and expect updates, source: problem.md "Sequence rules and error classes" lines 220-232). First check had a compiler warning about a misleading-indentation if on one line, fixed it.
Expect: CRC check value and vector round-trips pass; supervision tests still fail because supervision.c is still the stub.
Result: PASS crc32 check value CBF43926, PASS input vector CRC round-trip connection A, PASS output vector round-trip A->IO. SUMMARY pass=17 fail=7. Remaining failures: 3 supervision checks and 4 press/scan checks that wait for valid input telegrams.
Feeling: confidence 3/5, confusion 2/5. The CRC bit loop was confusing to write because I had never implemented CRC, but the check value matches so I trust it. I am a bit worried the round-trip test only compares my code against itself; I checked my implementation against the worked example bytes on paper (id bytes 01 00 a0 51 then pdu 01 00 5f 2a 01) and the logic matches the specified LE order.
Next: TODO 2 supervision.c — synced/expect, valid_run of 2, watchdog at 30 ms, passivation and reset falling-edge reintegration.
## Block 2, before sample check (~min 58)
Doing: implemented supervision.c. Recorded: valid telegram sets seen_valid, increments valid_run, updates last_valid_ms and clears timed_out; CRC/sequence error and 30 ms watchdog call fail() which clears synced/valid_run, sets passivated, increments error_count and errors[class], records last_error. Reintegration only on RESET falling edge with valid_run >= 2 (source: problem.md "Sequence rules and error classes" and supervision.h comments). Forced passivation resets valid_run without counting a comm error.
Expect: all 24 sample checks pass and the normal cycle starts.
Result: SUMMARY pass=24 fail=0, exit code 0. All sample tests green.
Feeling: confidence 3/5, relief 4/5. The sample suite passes but I still do not know whether the full twin will agree (timing, reset edge, watchdog).
Next: run-twin on the starter to see the 17 graded checks.

## Block 2, before twin run (~min 58)
Doing: running the twin with both TODOs implemented.
Expect: boot-ready, production and many checks pass; maybe some edge cases fail (reintegration probe, F10 boundary, status timing).
Result: native hidden suite had 164/167 pass, 3 failures all in supervision watchdog. The cause was my pg_classify choosing the expected PDU length from the connection id; the test feeds an 8-byte OUTPUT PDU on PG_CONN_IO_A so my code rejected good telegrams as crc errors, keeping last_valid_ms stale and timing out early.
Fix: pg_classify now accepts any of the three safety PDU lengths (8, 9 or 12) and checks the CRC with conn_id; removed conn_len() (source: run-01 log NATIVE_FAIL expressions). Sample check still 24/24.
Feeling: confidence 2/5, frustration 2/5. Hidden tests caught an assumption I made about length and connection id.
Next: run-twin again.

## Block 2, second twin run (~min 60)
Doing: rerunning twin after the pg_classify length fix.
Expect: native-suite passes and the 17 checks run.
Result: native suite 167/167 passed. Board run matched host answers (75852 calls). PG_SEED=327709231. All 17 graded checks PASS, score 100/100, verdict=pass. Strokes in P = 7; all faults classified and bounded; XL1-XL6 no crosslink stop; X1 A valve off +31 ms.
Feeling: confidence 5/5, relief 5/5, surprise 3/5. I did not expect it to pass the full twin right after one fix. Writing the CRC from the description was the hardest part; the wording that a "swapped pair gives two" sequence errors was confusing at first but my implementation produced the expected counts.
Next: session passed, write feedback.json.
BLOCK DONE

