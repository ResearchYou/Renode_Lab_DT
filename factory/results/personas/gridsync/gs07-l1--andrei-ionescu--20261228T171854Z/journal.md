# Journal of Andrei Ionescu

## Block 1, start (~min 1)
Started with the starter code, like always; then skimmed problem.md. Four small C modules: PTP parse/build (big-endian, correctionField is 1/65536 ns), exchange state machine, PI servo (first offset gets one step, after that rate only), quality flag.
Plan: write everything in one pass, run `check`, then `run-twin`. At least pmu.c handles the Zephyr side, so this is just C with an ugly custom protocol instead of a proper stack.
Feeling: confidence 4/5, annoyance 2/5 (another "read the binding spec, not IEEE 1588" protocol).
Next: code.
Update: wrote state.h, ptp_msg.c and exchange.c; servo/quality had to be reverted to starter to stay under the 140-line block allowance. Running `check` now; expect the sample Follow_Up, exchange and offset tests to pass and the build to compile. Servo/quality still return zeros/UNSYNC.

## Block 1, check 1
Result: exchange/offset samples pass, but all parse tests fail (got -1). Stupid bug: read the 2-byte length field with my 4-byte be32(), so byte 4 (domain) got folded in. Fixing to two bytes and rerunning check.
Feeling: confidence 3/5, annoyance 3/5 (silly typo, but at least the state machine passed first try).

## Block 1, check 2 (~end)
Changed: length check now uses only bytes 2-3.
Result: all 12 sample checks pass, 0 failed. Parse and exchange are fine now. Servo and quality are still the starter stubs, so a twin run would be pointless (clock never steps, quality never locks).
Feeling: confidence 3/5, irritation 2/5. I burned most of the block typing and then had to revert two files to fit the 140-line allowance; the block will cost ~35 minutes instead of 20. Tool is strict, but the compiler error was mine.
Next: next block write servo.c and quality.c, run `check`, then `run-twin`.
BLOCK DONE

## Block 2, start (~min 36)
Doing: adding the PI servo (step on first offset only, then Kp=2, Ki=1 at 8 Hz, integral clamp) and the quality hysteresis (LOCKED after 4 consecutive samples within 700 ns, drop on a larger offset).
Expect: check builds, then run-twin should acquire after the first step and hold under 1 us through the thermal stretch.
Feeling: confidence 3/5, still annoyed about the wasted allowance last block.
Update: check passes 12/12. Running `run-twin` now (run 1); expect it to build, simulate to 40 s, and I hope acquire ~1 s and stay LOCKED. If the thermal stretch bends the offset, I will see it in the report.

## Block 2, run 1 (~min 57)
Result: 11/11 checks pass, 56/56 host cases pass, verdict pass. Last node LOCKED at 6.30 s; quiet max error 0.042 us; thermal max 0.271 us; foreign-message max 0.162 us; LOCKED 100% from 15 s; max error while LOCKED 0.525 us; largest rate error 0.41 ppm; 7-8 requests/s. Done in one twin run.
Feeling: confidence 5/5, satisfaction 5/5. The PI (Kp=2, Ki=1) handled the 2 ppm warm-up without drama; my earlier annoyance at the tooling was mostly the strict typing allowance.
Next: session passed; write feedback.
BLOCK DONE