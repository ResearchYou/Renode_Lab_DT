## Block 1, start (~min 0)
Read problem.md from top to bottom. Level 2: I write pg_codec.c (TODO 1) and supervision.c (TODO 2). Ran the untouched starter with `check` and `run-twin`: native suite 91 passed / 76 failed, CRC-32 and supervision are the first failures.
Plan: write pg_codec.c first, starting with CRC-32 and the three PDU builders.
Feeling: confidence 2/5, a bit anxious. The bit-twiddling for CRC-32 looks like something from the lecture, need to be careful with reflection and final XOR.

## Block 1, end (~min 21)
Did: implemented crc32_add, pg_crc32, pg_crc32_conn and the three PDU builders (pg_input_build, pg_output_build, pg_xstate_build) in pg_codec.c. Used put16/put32 and folded conn_id as four little-endian bytes before the payload (source: problem.md "Connection ids").
Typing: 27 lines this block (slightly over pace, cost 21.6 min).
Next: write the three check functions and pg_classify, then run check.
Feeling: still unsure, not tested yet.
BLOCK DONE

## Block 2, check (~min 60)
Did: wrote pg_input_check, pg_output_check, pg_xstate_check and pg_classify (length check, CRC with conn id, synced/expect sequence rules).
Typing: 47 lines this block (cost 37.6 min).
Result: `check` now passes all codec tests: crc32 check value and both vectors PASS; summary pass=17 fail=7. Remaining failures are all supervision-related (supervision 3, normal cycle 2, O8, scan valve monitor).
Feeling: confidence 3/5, relieved the CRC and byte order are right. Was a bit surprised how many lines I typed just for checks, time is going faster than I thought.
Next: write supervision.c.
BLOCK DONE

## Block 3, check (~min 89)
Did: wrote supervision.c: fail() helper counts errors, sets last_error/error_count, clears synced and valid_run and passivates; feed() classifies via pg_classify then feed_classified(); feed_classified() handles CRC/sequence errors or advances valid_run/last_valid; watchdog at 30 ms via poll_timeout; pg_sup_ok; reset falling edge reintegrates only with valid_run >= 2; pg_sup_passivate forces flag.
Typing: 37 lines this block (cost 29.6 min).
Result: `check` summary pass=24 fail=0! All 24 sample checks pass.
Feeling: confidence 4/5, very happy the sample suite is green. Still need the full twin run.
Next: run-twin on the full graded suite.
BLOCK DONE

## Block 4, run-twin result (~min 93)
Did: ran the full twin on the finished code, no further code changes.
Result: all 17 checks PASS, 100/100, native suite 167/167, all three segments reached the end. Seed 206302621. O2 share 7.0 ms, X1 A valve off at +24 ms, V1 LOCKOUT at +40 ms.
Feeling: confidence 5/5, very relieved and glad it passed on the first full run. The hardest part was the CRC-32 reflection and folding the connection id before the payload.
Next: write feedback.json and finish.
BLOCK DONE