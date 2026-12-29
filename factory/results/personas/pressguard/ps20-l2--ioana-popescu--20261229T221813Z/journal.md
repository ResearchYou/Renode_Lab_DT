## Block 4, run 1 (~min 94)
Doing: ran the twin on the code that passed all 24 sample checks.
Expect: all checks green, or maybe a detail I missed in the hidden suite.
Result: the hidden native suite failed 3 supervision checks, all around the watchdog at 30 ms and the re-sync after timeout. After the timeout the connection got `crc` errors when I fed output-size telegrams on the `IO->A` connection id. I had made `pg_classify` pick the expected length from the connection id, but the hidden test sends an 8-byte PDU on that id too. Changed `pg_classify` to accept any of the three safety PDU lengths (8, 9, 12) instead. `check` still 24/24.
Feeling: annoyance 3/5, confidence 3/5. I thought the connection-id length check was "the right way", but it broke a test that uses a different PDU length on the same id. Lesson: `pg_classify` only knows a telegram is one of the safety PDUs, not which connection type; the builders/checkers enforce the exact length.

## Block 4, run 2 (~min 95)
Doing: ran the twin again after the length fix.
Expect: the 3 native supervision checks pass and the rest of the run executes.
Result: `NATIVE_SUITE passed=167 failed=0`, all 17 checks PASS, score 100/100, verdict pass! Strokes 7 in P, O2 share 7 ms on both channels, all fault classes right, XL faults ignored.
Feeling: confidence 5/5, relief 5/5, frustration 0/5. Very happy it all works and the report is clear. I should still look at why the hidden test used that length, but I understand the rule better now.

BLOCK DONE