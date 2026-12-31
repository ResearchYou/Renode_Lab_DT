# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read the problem and the control.c stub, skimmed test_sample.c. It's 2 a.m., I just want green checks. Wrote control.c in one go: mode machine, cascade outer P altitude->vz (clamped), inner PI vz->throttle with feedforward 0.5, conditional anti-windup, 100us/10ms pulse ramp. Source: problem.md "What control_step must do" and the sample test in firmware/tests/test_sample.c.
Expect: maybe some host test failures, tuning needed.
Result: native sample suite 15/15 PASS on the first try. But I typed 94 lines, block allowance says it costs 37.6 min — ouch, need to type less.
Next: run the twin to see the real flight checks. Source: sample tests only test a simple plant; real flight has baro faults/gusts.
Result: 30/30 checks pass on the first twin run! Both flights land in FAILSAFE around 49s and 47s, no windup overshoot, quiet throttle 1.42 of 3.5. Honestly surprised it just worked — the PI with conditional integration and 0.5 feedforward held everything.
Feeling: confidence 5/5, happy, tired. Fastest green checks I've gotten tonight.
Next: done, session passed.
BLOCK DONE