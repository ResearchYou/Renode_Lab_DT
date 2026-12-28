# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom. Understood: I write firmware/src/fusion.c; control.c and health.c are given. Fusion needs calibration, predict, baro update, range update. The numbers for the flight checks are strict (±0.20 m, landing by 60 s). I have used gcc and gdb but never a Kalman filter; the header has fields p00,p01,p11 for one, so I will try to fill it in carefully.
Plan: calibration first, then predict, then rangefinder, then barometer (like the "How to work" section says). I will write a bit at a time and compile with the sample suite.
Feeling: slightly nervous, confidence 2/5.

## Block 1, check 1 (~min 25)
Did: wrote fusion_init, calibrate_acc, calibrate_baro, finish_calibration. Added stubs for predict/update so it compiles.
Result: 13 pass, 2 fail. Calibration checks pass, predict and baro still FAIL as expected.
Feeling: relieved calibration works, confidence 3/5.
Next: write fusion_predict (ignore >25 m/s2 spike) and baro update.

## Block 2, check 2 (~min 64)
Did: wrote kf_update, fusion_predict (ignores acc > 25 m/s2 as "spike" per problem.md), fusion_update_baro with offset learned when range_recent_s <= 0.06 s, and fusion_update_range for 50..4000 mm.
Result: all 15 sample tests PASS. I went over the hard allowance by 2 lines first, so I compressed the covariance update to fit.
Feeling: good, confidence 4/5. Still not sure the filter gains (q=0.10, R_baro=0.15, R_range=0.0004) are right for the real flights.
Next: run the twin and look at the report.

## Block 3, run 1 (~min 85)
First run passes 13/16. Fails: quiet throttle TV 8.99/9.21 (limit 3.5), hold RMS flight 2 0.110 (limit 0.10), largest sink speed 1.675/1.585 (limit 1.2). The report suggests my altitude estimate is too noisy (throttle wiggles all the time) and maybe too twitchy around the sink.
Did: made barometer trust weaker and filter smoother: q 0.10 -> 0.01, R_baro 0.15 -> 1.5, R_range 0.0004 -> 0.001.
Expect: much less throttle variation and hold RMS under 0.10.
Feeling: confidence 3/5, a bit worried the sink speed is a control-loop thing I don't understand well.

## Block 3, run 2 (~min 90)
Result: ALL 16 checks PASS, 30/30 points! hold RMS dropped to 0.004-0.039 m, throttle TV 2.25/2.32, sink speed 0.85 max. The seed was different from run 1 (the report warns numbers can change with the draw), but everything passed with good margin.
Feeling: very relieved and happy, confidence 5/5. I should explain in feedback that the key was making the Kalman filter trust the barometer much less (R_baro 1.5, q 0.01) so the throttle is not noisy.

BLOCK DONE

