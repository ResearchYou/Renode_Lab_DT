# Journal of Darius Stan

## Block 2, start (~min 49)
Still tired. Wrote alarms_update with simple ifs copied from the bit names, and control_chlorine translating the formula in problem.md almost literally (Python floats -> C float, now_us/1000000.0). Rounding with +0.5 cast because no math.h.
Feeling: confidence 3/5. The PI anti-windup "keep previous integrator" one line was confusing but I copied the condition.
Next: check.

## Block 2, after checks (~min 52)
Result: first check failed with "undeclared identifier" in control_init — I put the statics after the function using them. Moved all statics to the top, classic C ordering thing. Second check: ALL SAMPLE TESTS PASS!
Feeling: confidence 4/5, excited like getting AC on samples.
Next: run-twin, like submitting to the judge. Let's see the verdict.

## Block 2, before run 1
Doing: first twin run with all four functions implemented.
Expect: maybe fails on timing/PI details in the real plant.
Next: read report.

## Block 2, after run 1 (~min 60)
Result: 33/33 PASS on the first twin run! level-band, chlorine-band, dose-response, alarm-word all green. Cool, like first submit AC.
Feeling: confidence 5/5, relieved, still tired. The PI settled at 0.61 mg/L mean like the check wanted, dose rose 23 mL/h.
Next: done, session passed.
BLOCK DONE

## Block 1, start (~min 0)
Sat down, skimmed problem.md for examples and the TODO list in control.c. Like Codeforces: four functions, I can read the rules. Did level hysteresis with a static bool and turbidity latch with a timer; guessed C syntax for bool/uint64 from control.h.
Feeling: tired, confidence 2/5, frustration 2/5. C pointers still look weird but the stub already uses `->`, I just copied that.
Next: run check to see if it compiles and what the sample tests say.

## Block 1, after check (~min 5)
Result: compiles! test_control_level and test_interlock_turbidity PASS already. Chlorine and alarms still red (stubs, expected).
Feeling: confidence 3/5, frustration 1/5. "Submit and look at verdict" works.
Next: implement alarms_update (looks like simple ifs) and the chlorine PI formula from the statement.
BLOCK DONE

