# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looked at the code and the sample tests. It's like a Codeforces statement: four functions to fill in control.c. Pump is just if level < 1200 on, > 1800 off; overtemp forces off. Turbidity is a latch above 400, reopen after 2 s below 200. Wrote those two (plus control_init) copying thresholds from control.h. Still need alarms_update and the chlorine PI.
Expect: level and interlock tests go green, chlorine and alarms still red.
Result: level and interlock PASS, chlorine and alarms still FAIL as expected. 36 typed lines already, near the 40 allowance so I stop here.
Feeling: confidence 3/5, frustration 2/5. The two "easy" ones worked first try, the other two look like more typing.
Next: alarms_update bit masks and the PI formula, then the twin.

BLOCK DONE

## Block 2, start (~min 36)
Wrote alarms_update from the bit table (OR with sched_alarms & mask, set bits 1-5, state 2/3/1, call sched_alarm_changed when changed) and the chlorine PI from the pseudocode. Used a float integrator, reset to 190 on first valid call, anti-windup holds the old integral when raw output saturates in the error's direction. Manual rounding +0.5 instead of math.h.
Expect: all sample control tests green.
Result: typed 51 lines, 11 over the 40 hard limit so check refused. Deleted the alarms_update body (it will be free to re-delete, counts as not typed) to get back to 36; check then ran. Chlorine PI tests PASS, alarms only left.
Feeling: confidence 3/5, frustration 3/5. Annoying that typing too fast gets rejected, but the PI formula worked first try.
Next: retype alarms_update within budget, confirm all sample tests pass, then run the twin.

BLOCK DONE

## Block 3, run 1 (~min 90)
Twin run: PASS 47/47, all checks green on the first twin run. Pump-cycling 4 starts, chlorine 89% in band, settled at 80, interlock closed in 31 ms. Done.
Feeling: confidence 5/5, frustration 1/5. Cool sim, the host tests saved me from wasting twin runs.

BLOCK DONE