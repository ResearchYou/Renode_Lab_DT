# Journal of Ioana Popescu

## Block 1, run 1 (~min 5)
Doing: ran the untouched starter like the problem says, to see what fails.
Result: 4 checks fail: level-band, dose-response, turbidity-interlock, alarm-word. Tank went dry (0 mm) because pump stayed at 60 % too weak.
Feeling: confidence 2/5, frustration 2/5. At least the bus stuff already works.
Next: implement control_level first with a static pump state and hysteresis.

## Block 1, run 2 (~min 15)
Doing: added static pump_on; on below 1200, off above 1800, off on VFD fault, 70 % when on.
Expect: level-band goes green and pump-cycling still ok.
Result: level-band PASS, level 1152..1474 mm, 0 out of band, 2 pump starts. Other four still fail.
Feeling: confidence 3/5, frustration 2/5. Good, hysteresis worked first try.
Next: implement interlock_turbidity and alarms_update (bits 1-4, state, sched_alarm_changed).

## Block 2, run 3 (~min 38)
Doing: implemented turbidity latch: close above 400, reopen only after 2 s continuously below 200, timer reset on invalid or >=200. Implemented alarms_update keeping sched bits, setting bits 1-5 and state 2/3/1, calling sched_alarm_changed on change.
Expect: turbidity-interlock and alarm-word green; chlorine still failing.
Result: turbidity-interlock PASS (close 139 ms, reopen 26.03 s), alarm-word PASS, chlorine-band PASS even with constant 180. Only dose-response fails now (rise 0, still 180).
Feeling: confidence 4/5, frustration 2/5. Surprised chlorine band passes with constant dose, but the check wants the PI to react at t=17 s.
Next: implement control_chlorine PI with failsafe path and anti-windup.

## Block 3, run 4 (~min 100)
Doing: implemented chlorine PI: integrator starts at 190, error in mg/L, dt from now_us, conditional anti-windup at 0/400, invalid -> integrator=180, dt reset so first valid call has dt=0.
Expect: dose-response green, chlorine-band still green, failsafe still green.
Result: 33/33 PASS! dose 190 before 17 s, peak 215 mL/h after (rise 25, need 20), chlorine-band 100%, failsafe 0/15 off after 10 s.
Feeling: confidence 5/5, frustration 1/5. Very relieved it passed at minute ~100 with time left. The PI was less scary than I thought once I wrote the error in mg/L and remembered the dt=0 first valid call.
Next: nothing left, done.

BLOCK DONE

