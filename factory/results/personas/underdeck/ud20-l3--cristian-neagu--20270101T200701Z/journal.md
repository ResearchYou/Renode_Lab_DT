# Journal of Cristian Neagu

## Block 1 (~min 3)
Skimmed problem.md and the starter fusion.c. fusion.c is totally empty, so I have to write the whole thing. control.c and health.c look done. I know Kalman-ish code from Go side projects, never tuned one for a drone. Wrote calibration (mean acc minus 9.81, mean pressure), a 2-state Kalman predict with accelerometer, baro update with R=0.12, range update with R=0.0004, and learn baro_offset from range. Kept it compact (~100 lines).

## Block 1, check 1 (~min 20)
Result: 15/16 pass, only "altitude error at 6 m on the noisy barometer is at most 0.10 m (RMS)" is red. Everything else including calibration, control and health sample tests green.
Feeling: confidence 3/5, frustration 2/5. Not bad for a first shot. I probably tuned too loose (q=2e-4, baro R=0.12).
Next: tighten the filter, q=2e-5 and baro R=0.06, run check again. (source: problem.md says filter gains are mine to choose)

## Block 1, check 2 (~min 38)
Result: still same single FAIL. Realized my process-noise q was multiplied by dt*dt so p11 barely grew, filter too sluggish to reach 6 m by t=12. Fixed to proper q*dt with q=1e-3.
Expect: high barometer RMS goes green.
Next: check again, then if green run the twin.

## Block 1, check 3 and run 1 (~min 42)
Result: host suite 16/16 PASS. Ran twin: 15/16 flight checks pass, 27/30 points. Only red: failsafe landing flight 1 fastest descent 0.813 m/s at 32.281 s, limit 0.8 m/s. Everything else green including fault detection and landing by 60 s.
Feeling: confidence 4/5, frustration 3/5. Annoying 1.3 cm/s over the line, and it is in health.c's descent command, not my filter. Lowered DESCENT_HIGH_VZ from -0.42 to -0.38.
Next: block 2, run twin again.

## Block 2, run 2 (~min 42)
Result: all 16 flight checks PASS, 30/30 points, verdict pass. Both flights landed ~54 s, touchdown ~0.34 m/s, fastest failsafe descent ~0.42 m/s.
Feeling: confidence 5/5, relief. Done, going for pizza.
BLOCK DONE