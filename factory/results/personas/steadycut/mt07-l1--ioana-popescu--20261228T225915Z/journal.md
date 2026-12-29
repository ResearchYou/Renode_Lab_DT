# Journal of Ioana Popescu

## Block 1, start (~min 0)
Doing: read problem.md and the starter. The Hall order 5,1,3,2,6,4 is given; I'll copy the table and swap hi/lo for reverse. For rpm the examples look like 5000000 / max(period, since). PI keeps integ when hold, adds error otherwise; I'll clamp duty to 0..1000. In steadycut I'll use a 1 ms k_sleep loop, commutation in the Hall callback, and turn the bridge off on stop.
Expect: host tests pass first, then maybe the twin.
Feeling: confidence 3/5, a bit nervous about the PI gains.
Next: run check.
Result: check passes 16 of 16 on sc_pure.c. I first tried to write both files in one go but the block typing allowance only allowed 50 lines, so I put steadycut.c back to the stub for now and kept the pure functions.
Feeling: confidence 3/5, happy the pure tests pass, a bit annoyed at the typing budget.
Next: write steadycut.c in the next block and run the twin.

BLOCK DONE

## Block 2, start (~min 20)
Doing: wrote steadycut.c: 1 ms k_sleep tick, Hall callback commutates, speed from Hall period/since, PI (integ += err/20, duty = integ + err/10), stop turns bridge off. Copied the structure the statement suggests.
Expect: build ok, maybe no-start/commutation pass; gains might be off.
Feeling: confidence 2/5, not sure about the PI scale.
Next: typing-left then run-twin.
Result: build, host, idle, no-start, commutation and stop all PASS. speed-band failed 13.67 % worst error, overshoot failed 47.91 %. Looking at motor.log, at the reverse start (-1900 rpm at 6.92 s) the speed goes to -294 rad/s (~-2810 rpm), and the integral wound up while the duty was saturated at 1000. Same kind of overshoot is less visible on the 4600 start because the steady duty is near full scale.
Feeling: confidence 3/5, happy six checks already green; frustrated I hit the 50-line typing limit before I could change the PI.
Next: add anti-windup / feedforward duty (about target/8) and smaller gains in the next block.

BLOCK DONE

## Block 3, start (~min 60)
Doing: added feedforward target/8 and anti-windup: only integrate when not saturated, smaller Ki (err/50), clamp integ 0..500, Kp(err/25).
Expect: overshoot goes under 8 %, speed-band improves.
Feeling: confidence 3/5, hope the feedforward ratio is close enough.
Next: run-twin.
Result: speed-band PASS now, overshoot still 32.43 %. Looking at motor.log, at the raised command -4000 (3.63 s) the duty is at 10000 and the speed goes from -2400 to over -4000 rpm; the integral had already saturated at 500 and base 500 + integ 500 keeps full duty even at target.
Feeling: confidence 3/5, speed-band is green now so I only need to fix overshoot.
Next: stronger Kp (err/2), only integrate near the target (|err|<500) and much slower (err/1000).
Result: run 3 PASSED all checks, 16 of 16 points! overshoot check green, speed-band still green.
Feeling: confidence 5/5, relieved it was just integral windup and the feedforward/Kp fixed it.

BLOCK DONE