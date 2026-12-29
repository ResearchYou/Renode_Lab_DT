# Journal of Andrei Ionescu

## Block 1, start (~min 2)
Read the starter code first, then skimmed the problem statement (source: problem.md sections on TODO 4, 6, 7 and the headers). Level 1 is just three modules: twohand, valvemon, crossmon. Wrote all three in one go: two-hand 500 ms window with latches and anti-tie-down, valve monitor 30 ms disagreement latch with reset-edge clear, cross-monitor XSTATE build/rx/seq plus 20 ms conflict and silence timers.
Next: run the sample suite with check.

## Block 1, check and run (~min 34)
Doing: ran `check` on the sample suite.
Result: all 24 sample checks pass, hidden host suite on the twin 31/31 pass.
Feeling: confidence 5/5. Straightforward once I read the headers; the Zephyr/devicetree side was already given, so no surprises there.
Next: run the twin.

## Block 1, run 1 (~min 38)
Doing: ran `run-twin`.
Result: 17/17 checks pass, 100/100 points, PG_SEED=537091763. P: 7 strokes, O2 stop margin 36 ms, controller share 7.0 ms; N/E fault reactions all inside bounds; XL1-XL6 ignored cleanly; V1 LOCKOUT in 32 ms.
Feeling: confidence 5/5. First run and it's green; nothing to debug. Toolchain still feels like a black box compared to Keil, but the logs were readable enough.
Next: done, unless the grader asks for feedback.

BLOCK DONE

