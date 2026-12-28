# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem statement, mostly the table and the checks. This is C, no pointers needed so far, just one function control_step. Skimmed control.c, health.c, sample test. Sounds like a PID from algorithms: outer loop gives speed from height error, inner loop gives motor from speed error. Wrote a first try: modes, simple P+P, small integral, ramp limit. No idea if the constants are good.
Expect: compiles, maybe some sample checks green.
Feeling: confidence 2/5, tired but this looks doable, just numbers.
Next: run check.
## Block 1, result (~min 40)
Did: check. Had to shorten the code first because I typed 46 lines (limit 40); deleted blank lines and joined some lines, then check ran.
Result: 15/15 sample PASS! Even the anti-windup and constant-disturbance ones. Surprised, mostly it was just a standard P-P with a tiny integral.
Feeling: confidence 4/5, happy, but suspicious the real twin is harder than the sample tests. Also slightly annoyed that hitting the typing limit costs 40 min instead of 20.
Next: run the twin to see the real flight checks.
BLOCK DONE

## Block 2, pre-run (~min 40)
Doing: sample tests all green, now press Run on the twin to see what actually happens.
Expect: maybe some flight checks red, hopefully not all.
Next: run-twin.
## Block 2, run 1 (~min 43)
Result: 15 of 16 checks green! Only "recovery from brownout" red, flight 1 mean altitude error -0.240 m at 31-32 s (limit 0.2), so it's still a bit below 6 m. Flight 2 passes. Everything else: takeoff, climb, hold, gust, buoy, failsafe landing all pass.
Feeling: confidence 4/5, excited, so close. Maybe the climb in recovery is just a bit slow.
Next: raise the altitude gain 1.0 -> 1.2 and max commanded climb 1.8 -> 2.0, and feed-forward 0.55 -> 0.58, run twin again.
## Block 2, run 2 (~min 46)
Did: changed 3 constants, ran the twin again.
Result: 16/16 checks PASS, 30/30 points! Brownout error -0.156 m (limit 0.2), climb speed 2.19 (limit 2.5), all else green. Different seed too, so it wasn't just lucky from the first one.
Feeling: confidence 5/5, relieved. This was way easier than expected; the whole thing is one C function and a bit of tuning.
Next: done, submit green. Maybe only worry is the brownout margin being a bit tight on another seed.
BLOCK DONE

