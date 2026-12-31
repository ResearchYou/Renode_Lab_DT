# Journal of Ioana Popescu

## Block 1 (~min 0)
Read problem.md from top to bottom. The lab is about writing only `firmware/src/fusion.c`; control.c and health.c are already given. I am a bit nervous about the Kalman filter words, but the task says a complementary filter works too. I will follow the suggested order: calibration, then prediction, then rangefinder, then barometer.
Plan: fill in the calibration functions and `fusion_predict` first, then run `check`.

## Block 1, after check 1
Did: wrote calibration (sum/count for acc and baro), finish calibration, and predict ignoring the >25 m/s² impact spike, plus simple covariance update.
Expect: calibration and prediction tests pass, barometer test fails because update_baro is still empty.
Result: 14/15 pass. Bias, pressure, calibration and prediction are green. Only "the barometer pulls the estimate to its altitude" fails, exactly what I expected.
Feeling: confidence 3/5, anxiety 2/5. It was easier than I feared to make the averages work, but I am not sure yet about the filter gains.
Next: write `fusion_update_range` and `fusion_update_baro` and learn `baro_offset`.
## Block 2 (~min 25)
Doing: added `fusion_update_baro` and `fusion_update_range` using the Kalman gain from the header covariance; range valid only 50..4000 mm; learning `baro_offset` slowly while the rangefinder is fresh. I am guessing the noise numbers (0.12 for baro, 0.001 for range).
Expect: the last native test goes green. Not sure the flight will be stable yet.
Next: run `check`, then a twin run.

## Block 2, after check 2
Result: all 15 sample tests pass. The barometer test took the 2 m offset and settled correctly. I am surprised it worked first try, but the sample suite is small; the real flights will tell.
Feeling: confidence 3/5, still worried about the filter gains and the fault detection on the flights.
Next: run the twin.

## Block 3, before run 1
Doing: no code change since check 2 was green. Running the twin to see the real flight checks.
Expect: build and many flight checks pass, maybe hold accuracy or baro-fault has issues.

## Block 3, after run 1
Result: all 16 checks pass, 30/30 points. Both flights: fault detected (stuck 0.095 s, missing 0.500 s), both landed under 60 s, hold accuracy and windup checks green. I cannot believe it passed on the first twin run.
Feeling: confidence 5/5, relief 5/5. The Kalman filter numbers I guessed worked. Maybe the lab was generous, or the given control and health did most of the work.
Next: nothing left to fix; write feedback if asked.

BLOCK DONE

