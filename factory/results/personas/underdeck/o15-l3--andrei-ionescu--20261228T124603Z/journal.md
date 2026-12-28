# Journal of Andrei Ionescu

## Block 1, start (min 0)
Looked at the firmware first: hub.c already wires a 500 Hz loop and the ISR, control.c and health.c look complete, fusion.c is all TODO stubs. Skimmed problem.md: I need a 2-state Kalman over altitude and vertical speed, calibration while disarmed, baro + range updates, baro disabled after health fault. The header already has covariance and delay-history fields, so I will fill in the intended Kalman filter properly instead of some hacky complementary filter. Zephyr/Renode is new to me but this is just pure C, same as any sensor-fusion exercise.

Doing: implement calibration (accumulate raw acc and baro, compute bias and p0 in finish), predict with gravity+bias subtracted and >25 m/s^2 spike rejection, barometer altitude update with 20 ms history and offset, rangefinder update with validity bounds and baro_offset learning while range is fresh.
Expect: native sample suite mostly green on first try, maybe tuning needed.
Feeling: confidence 4/5, curiosity 2/5.

## Block 1, after check (~min 30)
Did: wrote fusion.c with calibration sums, 2-state Kalman predict (gravity and bias removed, >25 m/s^2 spike ignored), delayed-barometer update using z_hist, range update with 50..4000 mm validity, baro_offset learned only when the range sample is at most 0.06 s old, and covariance update.
Result: native sample suite 15/15 PASS on the first compile. Wrote 105 typed lines this block, so the block cost 30 minutes instead of 20.
Feeling: confidence 4/5, satisfaction 4/5. The math is straightforward; the only Zephyr-specific thing is the hub registers and hub.c already hides those.
Next: run the twin to see the two flights and the report numbers. Curious whether the flight dynamics expose tuning issues (baro noise 0.34 m vs my R, and the delayed measurement).
BLOCK DONE

## Block 2, run 1 (min 30)
Doing: no code change, run the twin on the first version.
Expect: build and sample tests green; flight checks mostly pass if the Kalman tuning is sane, maybe hold accuracy or anti-windup is marginal.
Feeling: confidence 4/5, curiosity 3/5.

## Block 2, run 1 result (~min 32)
Result: build and trusted-inputs PASS, host suite 47/48. Only failure: altitude error above 5.5 m on the barometer RMS 0.119 m vs limit 0.10 m. Flights not run yet. So my barometer-only estimate is too noisy.
The main suspect is baro_offset: I filtered it with gain 0.10 per barometer sample, which leaves ~0.08 m of the barometer's 0.34 m noise frozen into the offset once the rangefinder drops out above 4 m. Also ACC_PROC_Q=0.02 is quite high for a calibrated accelerometer.
Feeling: annoyance 3/5, confidence 4/5. Easy tuning fix, not a design problem.

## Block 2, run 2 (min 32)
Doing: lowered baro_offset learning gain to 0.02, lowered ACC_PROC_Q from 0.02 to 0.005, fixed the history index off-by-one for the 10-step barometer delay.
Expect: host suite 48/48 now, then the flights actually run. Sample suite still 15/15 after the change.
Feeling: confidence 4/5, curiosity 4/5 about the flight report.

## Block 2, run 2 result (~min 35)
Result: host suite 48/48 PASS, 11/16 flight checks pass (19/30). Flights run. Remaining failures: anti-windup flight2 mean error 31-32 s = 0.200 m (limit 0.2, hair over), baro-fault flight1 sink speed -0.172 m/s, failsafe-landing flight1 (later 6.3 m/s touchdown), loop-timing flight1 97.07 %, quiet throttle TV 4.10 vs 3.5.
Read the report: flight 1 stuck fault happens at 37.887 s while true altitude is ~4.47 m; the stuck barometer value is 1.5-3 m off, and my filter swallowed 4 bad samples before health detected it, yanking vz strongly negative. Above 4 m the rangefinder is invalid, so with baro then disabled the bad vz stayed frozen, the failsafe controller kept climbing, the estimate drifted down and falsely declared touchdown at ~47 s -> motors off -> 6.3 m/s drop. Anti-windup drift is probably baro_offset being trained during the fast brownout descent while my filter lags/delay biases z.
Feeling: frustration 2/5, confidence 4/5: the trace explains everything.

## Block 2, run 3 (min 35)
Doing: reject barometer samples with |innovation| > 1.2 m (stuck jump is 1.5-3 m, normal noise << 1 m, sample test innovation 1.0 still passes), only train baro_offset when |vz| < 0.5 m/s and range is fresh, and lower ACC_PROC_Q to 0.002 to smooth the throttle.
Expect: stuck fault no longer corrupts vz, failsafe descends cleanly; bias and throttle TV improve. Sample suite 15/15.
Feeling: confidence 4/5, curiosity 4/5.

## Block 2, run 3 result (~min 38)
Result: 30/30 PASS, 16/16 checks, verdict pass. All five previous failures fixed. Failsafe now detects stuck in 0.094 s and lands at 0.339 m/s; missing lands at 0.360 m/s. Host 48/48. Quiet throttle TV 3.02 vs 3.5, hold RMS worst 0.071 vs 0.1, mean error worst 0.119 vs 0.2, anti-windup error -0.097 vs 0.2.
Feeling: confidence 5/5, relief 4/5. The innovation gate and not training the offset during fast vertical motion were the real fixes, not just tuning.

## Block 2, run 4 (min 38)
Doing: no code change, one more twin run to make sure this was not just a lucky seed draw (margins on hold RMS and throttle TV are not huge).
Expect: another pass or at worst a marginal hold-accuracy/throttle-smoothness number to look at.
Feeling: confidence 4/5, a bit of perfectionism 2/5.

## Block 2, run 4 result (~min 42)
Result: second fresh draw also 30/30 PASS, 16/16 checks. Worst hold RMS 0.082 vs 0.1, worst mean error 0.080 vs 0.2, throttle TV 3.08 vs 3.5, failsafe landings at 0.335/0.346 m/s. Not seed luck.
Feeling: confidence 5/5, satisfaction 5/5. Done in well under the planned 180 minutes, no hints used. The Zephyr/Renode setup turned out to be a non-issue because all the actual work was in pure C fusion.c; only the register-based hub and IRQ wiring was new to me, and that was already provided. Would have liked a way to run the module unit tests and the twin from the command line without this split, but the workflow was fine.
BLOCK DONE

