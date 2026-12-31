# Journal of Ioana Popescu

## Block 1 (~min 8)
Did: read problem.md once top to bottom, then health.h and test_sample.c. Wrote the whole health_step: new-sample flag, stuck counter (fault at 4 repeats), missing timer (>0.50 s), latched fault, descent -0.40 m/s (slower -0.28 below 0.6 m), touchdown below -0.015 m only in failsafe.
Expect: sample health tests pass; maybe stuck timing off.
Feeling: confidence 3/5, nervous 3/5 about the exact "4 more times" wording.
Result: check passed 15/15 in one go! Compiler gave no warnings.
Feeling: confidence 4/5, relieved. Typed 39 lines, so this block costs 31 min.
Next: run the twin in the next block to see the flight checks.
## Block 2 (~min 32)
Did: unchanged code. About to press Run.
Expect: build and sample tests green; flight checks will show if descent/touchdown timing is okay.
Feeling: confidence 3/5, anxious 2/5 about failsafe landing speed and timing.
Next: run-twin.
Result: run-twin passed 16/16 checks, 30/30 points! Both flights landed in about 48-49 s, touchdown speed 0.28 m/s, all checks green on the first run.
Feeling: confidence 5/5, very relieved and a bit surprised it worked first try. The -0.28 m/s near the ground probably saved the touchdown speed.
Next: done, session complete.
BLOCK DONE

