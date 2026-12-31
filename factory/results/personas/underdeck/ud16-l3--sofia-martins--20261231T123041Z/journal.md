# Journal of Sofia Martins

## Block 1, check 1 (~min 0-25)
Reading: problem.md and headers. I understand the maths: accelerometer gives specific force, so a = acc*0.001 - 9.81 - bias; then z += vz*dt + 0.5*a*dt^2, vz += a*dt. Barometer pressure falls 11.9 Pa per metre, so z_baro = (p0 - p)/11.9. Not defined explicitly in the statement: "twin", "brownout" (I guess motors lose thrust for 1.5 s), "downdraft", "RMS" is in Words. The "financial" abbreviations like BARO_SEQ/BARO_P are clear from the table; "p0" is in fusion.h.
Equations written down before coding:
- bias = mean(acc_mms2)*0.001 - 9.81
- p0_pa = mean(baro_raw/16)
- range z_meas = range_mm*0.001 (only 50..4000 inclusive)
- baro z_meas = (p0 - p_pa)/11.9 - baro_offset
- covariance predict: P00 += dt*(2*P01 + dt*P11), P01 += dt*P11, P11 += q.
Doing: implemented calibration (sums + finish) and predict with Kalman covariance and spike ignore (>25 m/s²). Left baro and range updates as stubs for now.
Result: check 14 pass / 1 fail; calibration and pure-acceleration prediction pass. The only fail is "the barometer pulls the estimate to its altitude", which is expected because update_baro is still empty.
Feeling: confidence 3/5, frustration 1/5. Careful about the typing pace: 38 lines already cost 25.3 minutes, slower than the 30-line pace.
Next: implement fusion_update_baro and fusion_update_range with the Kalman correction and baro_offset learning. Note the 20 ms barometer delay is optional per the statement.
## Block 2, check 2 (~min 25-49)
Doing: added Kalman measurement update (same P update formulas), fusion_update_baro with z_baro = (p0 - p)/11.9, R=0.1156 (0.34 m squared), fusion_update_range accepting 50..4000 inclusive, R=0.01^2, and baro_offset low-pass with alpha 0.02 only while range is valid (last valid <= 0.06 s). Used a static last_baro_alt reset in init.
Result: check 15/15 PASS.
Feeling: confidence 4/5, frustration 1/5. The sample suite is green, but the grading suite has tighter RMS numbers (0.05 m with rangefinder, 0.10 m on barometer) that the sample suite does not test. Also 36 lines took 24 minutes again, so I am slower than the nominal pace.
Before run: expecting the flights to show whether the filter is stiff enough and whether the faults are handled without false triggers. Running the twin now.
After run-twin (run 1): PASS 16/16, 30/30 points, host suite 48/48. Both flights land in time (47.8 s and 56.8 s); barometer fault detected in 0.086 s (stuck) and 0.500 s (missing); altitude RMS in quiet windows 0.005-0.033 m; touchdown 0.33-0.35 m/s; throttle total variation 2.10/2.04. Everything is green on the first flight run.
Feeling: confidence 5/5, frustration 0/5. Surprised the first run passed every flight check, especially the brownout overshoot 0.050 m and the landing without the barometer. The Kalman gain with the measured noise (0.34 m barometer, 0.01 m rangefinder) worked without extra tuning; the baro_offset low-pass was enough. I would still note in feedback that "brownout", "downdraft" and "twin" are not defined in the Words table, and that the 20 ms delay was described as optional which made me wonder if the check needed it.
BLOCK DONE

