# Journal of Darius Stan

## Block 1, start (~min 0)
Sat down late. Skimmed problem.md for examples, saw the test file has all the expected values. chain.c and bms.c look already filled in; proto.c has three empty functions: soc_update, limits_update, protect_update. The tests in test_proto.c basically spell out what each should do (source: firmware/tests/test_proto.c). No quick check command in this lab, only run-twin, so I'll write the three functions from the tests and run the twin.

## Block 1, run 1 (~min 1)
Doing: filled soc_update (coulomb counting, aged cell 6 double, OCV reset after 2 s rest), limits_update (charge table + latch, discharge table, zero on stale/invalid), protect_update (OV/UV/OT/COMMS flags, one-shot open under 50 A). Source: test_proto.c and problem.md TODO 5-7.
Expect: host tests mostly pass; scenario maybe precharge/limits stuff already wired.
Feeling: confidence 3/5, tired but this looks like the easy part.
Next: run-twin and read the verdict like Codeforces.
Result: 18/18 PASS, score 34/34 on the first submit. Weird, I expected compiler errors. The tests had all the numbers so it was mostly copying the thresholds and writing the two loops. Twin took 6 minutes to run.
Feeling: happy, confidence 5/5, still tired. Honestly too much text in problem.md, I only needed the TODO bit and the test file.
Next: nothing, it passed. Done.

BLOCK DONE