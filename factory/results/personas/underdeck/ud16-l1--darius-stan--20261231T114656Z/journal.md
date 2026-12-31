# Journal of Darius Stan

## Block 1 (~min 0)
Sat down, skimmed problem.md for the check table (source: problem.md "The checks"). OK so I write control.c only. It says cascade: alt error -> vz command -> throttle, plus modes, limits, integral/anti-windup, ramp. Sounds like a PID from Codeforces, just with C floats. Opened control.c, it's basically empty with a TODO. Going to write the whole thing in one go: modes first, then two ifs for the loops. Feed-forward 0.60 guessed from the hover math. Stuck point: not sure what the real battery/hover throttle is, I'll tune after the host tests.
Result: wrote it too long first (83 lines, over the 40 limit), squashed it into 34 lines. check: 14/15 pass, the disarmed pulse was 0 because I forgot out->pulse_us in the early return. Fixed, now 15/15 PASS. Feeling: confident 4/5. C is not that scary when it's just ifs and floats.
Next: run the twin to see the real flights.
Result: 47/48 trusted host checks pass, FAIL "altitude error after the step: 0.0701 m (limit 0.05)". Flights not run yet because host suite red. Damn, so close but the twin won't even fly. The integral gain 0.8 is probably too slow to eat the last error.
Feeling: frustrated 3/5, confidence 3/5. At least it builds and everything else is green.
Next: raise the integral gain (and maybe the speed gain) and resubmit next block.

## Block 2 (~min 34)
Doing: bumped kp_v 0.35 -> 0.50 and integral gain 0.8 -> 2.0 to kill the 0.07 m step residual (source: run-01 verdict).
Expect: trusted host suite 48/48, then flights actually run.
Result: first bump barely moved the 0.068 m error. Then I realized the outer loop was too slow, so I raised the altitude gain 0.6 -> 1.0 and the speed gain 0.35 -> 0.8. Boom: host 48/48 PASS and 15/16 twin checks! Only anti-windup fails on flight 2: mean altitude error in 31-32 s is -0.239 m (limit ±0.2). So after the brownout it's still climbing back too slowly.
Feeling: excited 4/5, one check away from 30/30.
Next: raise altitude gain to 1.6 and speed gain to 1.0 to recover faster.
Result: ran twin again: 30/30 PASS, all 16 checks green, verdict=pass! Anti-windup now -0.077 m (limit ±0.2), throttle smoothness 3.10/3.32 under 3.5. Done in 2 blocks, 5 runs, 0 hints.
Feeling: relieved 5/5, kind of proud for a first C file. Still think the problem text is way too long.
Next: write feedback and go sleep.

BLOCK DONE

BLOCK DONE

