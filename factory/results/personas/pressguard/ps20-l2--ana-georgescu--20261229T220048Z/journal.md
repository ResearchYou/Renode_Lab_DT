# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the problem statement once and the given modules. Level 2 means only pg_codec.c (9 open functions) and supervision.c. The spec is unusually precise: CRC-32 with little-endian connection id ahead of the PDU, sequence rules, 30 ms watchdog, passivation and reintegration only on the RESET falling edge after 2 valid telegrams.
Ran `check` on the untouched starter: 14 pass, 10 fail, all failures in codec/supervision and downstream stroke/valve tests. Expected.
Note for mentors: the given `pg_classify` contract has no PDU type argument, so the length identifies INPUT/OUTPUT/XSTATE; a wrong length must be class crc.
Plan: implement pg_codec.c, then supervision.c, run `check`, then one `run-twin` to see the real segments. No hints unless the twin behaves unlike real hardware.
Feeling: confidence 4/5, frustration 1/5. The spec is complete; main risk is subtle boundary semantics in the hidden suite.

## Block 1, after check (~min 29)
Wrote `pg_codec.c` (CRC-32 with LE conn id, three PDU builders/checkers, `pg_classify`) and `supervision.c` (sync/expect, 30 ms watchdog, error counters, passivation, reset-edge reintegration after 2 valid telegrams).
`check`: SUMMARY pass=24 fail=0. The sample suite does not cover the exact worked vector or the reset-edge/reintegration edge cases, so I want the full twin to exercise F1-F11, the reintegration probe and XL1-XL6.
Typing: 116 lines this block (29 min cost as it stands, under the 160 allowance).
Next: `run-twin` with the seed unset to see all three segments and the check details.

## Block 1, after run-twin (~min 33)
Result: first full run passed everything: `LAB_RESULT scenario=pressguard variant=level2 passed=1 score=100/100 checks=17/17`, seed 290006728. Native suite: 167 passed, 0 failed, and the on-board answers matched the host. Segments P/N/E ran to plan.
Notable numbers: O2 controller share 7.0 ms both channels (under 20 ms; ~2 scan periods plus OUTPUT slot as predicted), ram stopped at 101.25 mm with 36 ms margin to the hand. F8 timeout valve-off +32 ms (bound 58). X1 A valve-off +28 ms (bound 45). V1 LOCKOUT +40 ms (bound 54).
Mentor notes / realism:
- The intercept of the given model and the twin is clean; no hint needed. The task is spec-reading heavy, not algorithmically hard. The traps for students are boundary semantics (30 ms exact watchdog, 50 ms exact discrepancy, 51 ms faults), "first good-CRC telegram after error resyncs" (so a dropped telegram gives one sequence error, a swapped pair gives two over the following telegram), and reintegration only on RESET falling edge after two valid telegrams.
- Hidden native suite is 167 checks vs 24 sample checks; the sample suite does not test `pg_crc32_conn(0, "123456789") == 0x22896B0A`, the worked example bytes, or the lost reset edge. Students who only satisfy the sample suite may miss those.
- Small realism/API observations: the spec's `pg_classify` signature has no PDU type, so the length must identify INPUT/OUTPUT/XSTATE; the validator detail for `curtain-share` prints "value off" where it means "valve off"; twin logs show the trusted nodes working as described. Nothing that changes safety semantics.
Feeling: confidence 5/5, frustration 1/5. No hints used, no blockers.
Next: session passed; write feedback if asked.
BLOCK DONE

