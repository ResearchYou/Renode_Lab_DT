# Journal of Darius Stan

## Block 1 (~min 0-20)
Doing: skimmed problem.md for the table and limits (source: problem.md "What the bridge asks for", "Your module"). First time seeing C files like this; health.c is mostly empty and health.h has the struct I must fill. Looked at test_sample.c to see what it calls (source: firmware/tests/test_sample.c). Wrote the new-sample, stuck (5 equal values in a row = 4 repeats, source: problem.md "Stuck barometer") and missing (0.5 s with no BARO_SEQ change, source: problem.md "Missing barometer") logic, plus the fault flags and a fixed descent command. Left jump detector and touchdown for next block.
Expect: not runnable yet as full solution, but compile should be fine; stuck/missing checks in the host suite might pass.
Feeling: confidence 2/5, frustration 2/5. C looks like Python if I squint, but the types/uint32 stuff is weird. Jump detection sounds like math, will try later.
Next: add touchdown and jump detector, then run `check`.
BLOCK DONE

## Block 2 (~min 20-40)
Doing: added touchdown (only in failsafe, z_est <= -0.015, source: problem.md "Touchdown") and a jump detector that averages the last 16 differences baro_alt - z_est and fires if the average is bigger than 0.8 m in either direction (source: problem.md "Jumped barometer"). Descent command is -0.35 m/s.
Expect: host suite mostly passes, maybe jump not tested there.
Feeling: confidence 3/5, frustration 2/5. The running average sounded like a sliding window problem from Codeforces, easy.
Result: `check` compiled clean and all 16 sample tests PASS (source: check output). Typing said 21 lines, 21 minutes, whatever.
Feeling: confidence 4/5, frustration 1/5. Actually kinda cool, it compiled first try.
Next: run the twin and read the verdict in output/report.html.
BLOCK DONE

## Block 3 (~min 41)
Doing: ran the twin, no code changes first.
Expect: some flight checks maybe fail, curious about the report.
Result: build + trusted-inputs green (2/30), host suite failed: "touchdown and disarm at -0.016 m ... 0" and "touchdown stays set". 13 flight checks not run because host suite red (source: run-twin output). Realized my touchdown line required baro_fault, but the spec only says "Only while in_failsafe is 1" (source: problem.md "Touchdown"). Removed the baro_fault condition.
Feeling: confidence 3/5, frustration 3/5. Annoying 4-minute wait for a one-line bug.
Next: run the twin again.
BLOCK DONE

## Block 4 (~min 61)
Doing: rerun twin after the touchdown fix.
Expect: host suite 52/52, then maybe some flight checks fail.
Result: 30/30, all 16 checks PASS! Stuck fault detected in 0.096 s, missing in 0.500 s, jump in 0.160 s. Landings 50.9, 51.8, 55.2 s, touchdown speed ~0.36 m/s (source: run-twin output).
Feeling: confidence 5/5, frustration 0/5. Holy crap it worked on the second run. The judge went green.
Next: done, write feedback.
BLOCK DONE