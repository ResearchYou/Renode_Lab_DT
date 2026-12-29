# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem, looked at the examples. Wrote commutation table from the forward sequence 5,1,3,2,6,4 and rpm = 5e6/period. App: 1ms sleep loop, Hall callback commutates, command 0 turns bridge off. Wrote it too big first (153 lines!) so squashed it down to fit the 40-line limit.
Expect: host tests green, maybe commutation/speed need tuning.
Result: check passed 16/16. 37 typed lines this block, expensive (37 min) but fits.
Feeling: confidence 3/5, tired. Let's submit to the twin.
Next: run-twin.
Result: twin gave 11/16. Part commutation, stop, idle pass. Speed-band and overshoot fail: motor never spun for first command -4700, log shows B 3 0 0 0 (duty 0). I multiplied error signs weird for reverse — looks like I passed signed target to PI and it went negative and clamped to 0. Feels dumb. Also overshoot 38% at 6.9s when it finally ran.
Feeling: confidence 2/5, frustration 3/5. Tired, but the log shows the bug.
Next block: fix PI to use positive magnitudes for both target and measured rpm.

## Block 2, start (~min 37)
Looked at motor.log with grep: only command 2600 at 6.823 s spun (reverse was broken), and it jumped to ~3150 rpm in 80 ms then swung wildly because the integral saturated to 1000 duty and stayed there. So slew rate is fast. Fixing signs to use positive magnitudes, and replacing the pure integrator with feedforward + proportional + slow integral.
Expect: reverse starts, overshoot gone, speed settles in band.
Result: replaced controller with feedforward tgt/4.8 + P/4 + slow integral /4096, anti-windup. Submitting.
Result2: 8/16. Commutation broke (1094us wrong pattern) — I bet a Hall edge fires between my 1ms tick reading sc_hall() and calling sc_bridge, so I need irq_lock there. Speed 17.4% error and 21.6% overshoot: from log duty ~460 permille held 3622 rpm on a 3000 command, so full-duty speed is ~6900 rpm, not 4800. My feedforward tgt/4.8 was too high; should be /6.9.
Feeling: confidence 2/5, but the log numbers make sense. Two clear fixes.
Next: irq_lock around tick commutation, feedforward /6900.

## Block 3 (~min 57)
Changed feedforward to tgt/6900 and wrapped the tick's hall read + bridge write in irq_lock so a Hall edge cannot change the code in between.
Expect: commutation green again, overshoot under 8%, speed error under 10%.
Result: 14/16! Only overshoot fails, 8.18% vs 8.0%. So close. Log shows speed peaks a bit high on the reverse start -2600. Reduced P from e/4 to e/6 for damping.
Expect: overshoot under 8, speed still in band.
Result: submitting run 2 of block.
Result2: overshoot fixed (7.29%) and speed-band broke: 12.4% error after the load step 11->28, because P/6 gives too little duty and integral /4096 too slow. Fix: only integrate when |error|<500 rpm so ramp-up doesn't wind it up, and double integral gain to /2048 for load recovery.
Feeling: confidence 4/5, it's just tuning now.
Result: submitting run 3 of block.
Result3: 16/16 PASS! All checks green. The |error|<500 integral gate plus /2048 did it. Feels good, honestly didn't think the motor stuff would work.
Feeling: confidence 5/5, tired but happy. Done.

BLOCK DONE