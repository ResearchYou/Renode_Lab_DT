# Journal of Cristian Neagu

## Block 1, start (~min 5)
Skimmed problem.md: only fusion.c is empty, control.c and health.c look already done. I know Kalman-ish filtering from Go/TS side projects, not embedded. Wrote calibration, predict, baro and range updates in fusion.c (source: problem.md "Your module"). Expect some host-suite checks red, probably tuning/RMS.
Result: check went 15/15 PASS first try. Nice. Ouch, typing counter says 98 lines so this block is charging 39.2 min, I need to write less next block.
Next: run the twin to see if it actually flies both cases.
Result: run-01: build and trusted-inputs green, host suite 47/48, only red is "altitude error above 5.5 m on the barometer (RMS): 0.1272 m (limit 0.1)". Flight checks didn't run. My filter is letting too much baro noise through, lower the accel process-noise sigma from 0.7.
Feeling: confidence 4/5, frustration 2/5. Annoying that one host number blocks all flight checks, but looks like a one-line tune.
BLOCK DONE

## Block 2, run 2 (~min 42)
Changed process-noise sigma 0.7 -> 0.25 in fusion_predict to smooth barometer altitude above 5.5 m (source: run-01 report RMS 0.1272 > 0.1).
Expect hidden host suite to pass; hopefully flights still react to gust and payload drop without lag.
Running the twin now.
Result: run-02 25/30, host suite green, flights mostly pass. Red: quiet throttle TV 10.0/10.6 vs 3.5; 25-26 s mean error -0.202 vs 0.2; sink speed 1.223 vs 1.2. Estimate is still jittery and the controller copies that into throttle. Tried hint 1 (generic calibration) and hint 3 (altitude correction also corrects speed, Kalman gains from noise figures). Lowered sigma hard to 0.05 to smooth z/vz.
Expect host still green, throttle TV down, maybe slower baro response. Running twin again.
Result: run-03 29/30! Only quiet throttle red: 3.507 vs 3.5 on flight 1, other flight passes. Everything else green including landing and fault timing. Lowered sigma once more 0.05 -> 0.02 for margin; this is the last run I can do this block.
Feeling: confidence 5/5, frustration 2/5. Missed by 0.007, classic.
Next: rerun twin.
Result: run-04 all 16 checks PASS, 30/30, host 48/48. Quiet throttle TV 1.968 and 1.885 vs 3.5. Both fault cases landed in time.
Feeling: confidence 5/5, frustration 0/5. Done, leaderboard points secured.
BLOCK DONE

