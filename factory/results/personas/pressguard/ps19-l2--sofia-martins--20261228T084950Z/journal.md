# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and started the sample suite with `check`.
Terms I had to look up in the glossary: PDU, OSSD, CRC-16/CRC-32, 1oo2, black channel, TDC/BDC, passivation/reintegration, antivalent, discrepancy. Still not clear why the sample suite only has 24 checks while the run has 17 graded checks, and the problem says the hidden suite is larger.
Result of `check` on the untouched starter: SUMMARY pass=14 fail=10. The codec, supervision and the stroke checks that depend on them fail; the given modules pass their own checks.
Feeling: confidence 2/5, frustration 1/5 (normal at the start).
Plan: write the CRC-32 and the three PDU builders/checks and pg_classify in pg_codec.c first (problem.md "Your TODOs" TODO 1). I wrote the CRC recurrence on paper: reflected polynomial 0xEDB88320, init/final xor 0xFFFFFFFF; for the connection id I must feed its 4 little-endian bytes before the PDU bytes (problem.md "Connection ids").

## Block 1, check 2 (~min 38)
Did: implemented pg_crc32, pg_crc32_conn (folds the 4 little-endian id bytes first, per problem.md "Connection ids" and the worked example), pg_input_build/check, pg_output_build/check, pg_xstate_build/check, and pg_classify (crc on wrong length/CRC, sequence when synced and seq != expect, clears synced on error, sets expect=seq+1 on ok).
Result: all 3 codec sample checks PASS (crc32 CBF43926, input round-trip, output round-trip). The exact count is now pass=17 fail=7; all remaining failures are the supervision-dependent stroke/scan checks.
Problem: I typed 57 lines in the block, over the 30-line pace, so the block cost 38 minutes. I did not estimate the line count well; next block I will keep the supervision.c implementation tighter so I stay in budget.
Feeling: confidence 3/5 on the codec maths, frustration 2/5 at the typing allowance.
Next: implement supervision.c (TODO 2): receiver state, errors, watchdog at 30 ms inclusive, passivation and reintegration on the RESET falling edge after 2 valid telegrams.
BLOCK DONE

## Block 2, start (~min 38)
Doing: write supervision.c (problem.md TODO 2). Keep the rules exactly: on any error increment errors[err] and error_count, record last_error, clear synced/seen_valid/valid_run, passivate; valid telegram clears timed_out and increments valid_run; poll_timeout fires at >=30 ms only once per silence; reset_edge only on 1->0 when passivated and valid_run >= 2. I will write it in compact lines this time to stay near 30 typed lines.
Expect: all supervision sample checks pass, and the stroke/scan sample checks that were waiting on communication start passing.
Feeling: confidence 3/5, frustration 2/5 (careful not to overshoot the typing pace again).

## Block 2, before run 1 (~min 58)
Result of `check`: SUMMARY pass=24 fail=0, every sample check passes (including the supervision ones and the stroke/scan checks). Typing was 25 lines, so this block stayed at 20 minutes.
Doing: first full `run-twin` of the complete firmware. Nothing else changed; all six given modules were already complete.
Expect: the codec/supervision checks should now have a chance (native-suite, comm-detect, comm-classify, input-discrepancy, channel-loss, crosslink-reject); maybe some timing or boundary checks still fail.
Feeling: confidence 3/5, anxiety 2/5 before the long run.

## Block 2, after run 1 (~min 62)
Result: LAB_RESULT passed=1 score=100/100 checks=17/17 verdict=pass. All seventeen checks green on the first full run, including native-suite passed=167 failed=0, all communication faults classified correctly, and the crosslink/cross-monitor checks. O2 margin 36 ms, controller share 7.0 ms per channel.
Feeling: confidence 5/5, relief 4/5. I checked the maths twice and the timing limits were the part I was least sure about (30 ms watchdog inclusive, 2 valid telegrams before reset edge).
Next: write feedback.json as requested.
BLOCK DONE

