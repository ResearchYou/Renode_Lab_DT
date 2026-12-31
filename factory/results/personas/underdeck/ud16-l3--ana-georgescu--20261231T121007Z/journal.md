# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md fully once and skimmed the headers, hub.c, control.c, health.c, test_sample.c.
Plan: implement fusion.c as a 2-state Kalman filter (accel prediction, baro/range correction, baro offset learned from in-range rangefinder, barometer disabled on fault). control.c and health.c are given and look sane; health's 0.50 s missing timeout sits between the harmless 0.46 s pause and the 0.39..0.67 s detection window. Leaving them alone for now.
Note for mentors: hardware notes are realistic enough (nRF91-like delays, pressure noise, stuck/missing seq distinction), though 20 ms baro latency and 0.46 s pauses are textbook and careful. First check the host sample suite with the new fusion.c.
Check 1: forgot to include quad_hub.h in fusion.c (sample host compile has the header in include path); fixed the include. Check 2: all 15 sample checks pass. Note: first draft cost 137 typed lines, over the 80-line pace, so this block is charged ~34 min. Running the twin next to see the flight report.
Run 1: 14/16 checks, 26/30. Failures: hold-accuracy mean error -0.202 m in 13-14 s (limit ±0.20) and quiet throttle TV 3.775/3.701 (limit 3.5), both on baro-only flight. Diagnosis: barometer-only estimate too noisy (acc process noise q=0.004 too high) and baro_offset learned from raw noisy/lagged baro during climb.
Fix: lowered q to 0.0008, low-passed baro altitude for offset learning and compensated the 20 ms baro + 0.09 s LP lag with vz. Host sample suite still 15/15.
Run 2: 16/16, 30/30, PASS. Quiet-window RMS 0.003-0.059 m, mean errors within ±0.13 m, throttle TV 2.25-2.36, both faults detected in time, landings ~49-51 s at 0.35 m/s.
Mentor notes: the starter control.c/health.c were sound; the whole difficulty is sensor weighting in fusion.c (trust range near the water, offset-correct baro above 4 m, drop baro immediately on fault). Students will struggle with the harmless 0.46 s baro pauses vs a real missing fault and with baro-only noise feeding the velocity loop. Real hardware comment: a stuck barometer is rarely bit-identical pressure for 4 samples in the presence of sensor noise; in real hardware pressure noise dithers the value, so detection would need a residual/variance test, not equality. Twin bias/noise is realistic.

BLOCK DONE

