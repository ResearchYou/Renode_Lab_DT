# Journal of Darius Stan

## Block 1, run 1 (~min 0-4)
Doing: read problem.md quickly, mostly the checks table and the health.c bullet list (source: problem.md). Wrote the whole health.c in one go: new sample flag by comparing baro_seq, stuck when the same pressure repeats 4 times, missing when seq doesn't change for >0.50 s, latch baro_fault, new_fault only on the first step, descent -0.40 m/s, touchdown when in_failsafe and z_est <= -0.015.
Expect: no idea what the twin does, maybe some checks green. The host test said stuck within 300 ms, I counted 4 repeats so should be around 4 samples.
Result: run-twin came back 16/16, 30/30 points, first try! Both flights pass, host suite 48/48. Landing at 47.9 s and 56.2 s, touchdown speed 0.40 m/s.
Feeling: confidence 5/5, surprised 5/5. Cool sim tho, faster than Codeforces judging. The hints were useless, didn't need any.
Next: nothing, all green. Done.
BLOCK DONE

