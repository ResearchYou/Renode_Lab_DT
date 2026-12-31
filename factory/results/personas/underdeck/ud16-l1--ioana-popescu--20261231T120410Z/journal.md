# Journal

## Block 1, start (min 0)
Read problem.md once top to bottom. Control.c is a stub. I'll write:
modes first, then outer P (altitude error -> vz_cmd), inner P+I (vz error -> throttle)
with a clamp on the integral so it does not wind up in the brownout, and a 50 us
per 2 ms rise limit on the pulse for the spin-up ramp. Not sure about the gains; I
guessed 2.0 and 0.5 with 0.55 feed-forward. Need to test with check/run-twin.

## Block 1, check 1–3 (~min 20-39)
Doing: wrote control.c, forgot math.h, then saw the pulse ramp fail: I had
allowed 50 us per 2 ms, but 100 us per 10 ms means only 20 us per 2 ms.
Expect: sample suite all green after fixing the ramp constant.
Result: PASS 15/15. Host checks are green.
Feeling: confidence 3/5, still nervous about the flight tuning (gains were guesses).
Next: run the twin and look at the flight checks.

## Block 2, run 1 (~min 41-45)
Doing: ran the twin without changing code. Expected some tuning problems.
Result: all 16 checks passed, 30/30 points! Both flights landed at ~45.6 s and 47.5 s,
climb speed 1.93 m/s, quiet throttle ~1.65 of 3.5.
Feeling: relieved and a bit surprised the guessed gains worked first time.
Confidence 5/5.
Next: session done, write feedback.
BLOCK DONE