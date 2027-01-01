# Journal of Andrei Ionescu

## Block 1 (~min 0-34)
Read the starter code first (hub.c, fusion.c, control.c, health.c and headers). health.c is just a stub, the rest looks like a normal 2-state Kalman + cascade controller, nothing exotic. Skimmed problem.md after that; the only real work is health.c (stuck / missing / jump baro, failsafe descent, touchdown). No Zephyr or devicetree needed, which is fine by me.
Doing: wrote health.c in one go: new-sample flag, missing timer 0.5 s, stuck counter (4 repeats after first value = 5 equal), and a 12-sample sliding mean of (baro_alt - z_est) with 0.60 m threshold and dedup of repeated slow-baro values for the jump. Descent -0.35 m/s, -0.25 m/s below 0.5 m, touchdown below -0.015 m only in failsafe. Added a noisy jump test (up and down) to the sample suite because the sample suite had none (source: problem.md "Host suite").
Expect: sample tests green; not sure the jump threshold survives the real fusion pulling z_est during the jump.
Result: check 1: 16/16 PASS. check 2 with my jump test: 18/18 PASS, no false fault in 60 s of healthy noise, ±1.5 m jump caught inside 0.5 s on the standalone test.
Feeling: confidence 4/5, frustration 1/5. Annoyed at myself: typed 119 lines in the block (two check runs plus the extra test), the harness says the block costs 34 min instead of 20. Need to watch the typing pace; this is not Keil where nobody counts keystrokes.
Next: run the twin and look at the three flights (stuck, missing, jump) and especially the failsafe descent/touchdown margins.

BLOCK DONE

## Block 1b / Block 2 (~min 34)
Doing: no code changes since check 2; running the twin on the three flights (stuck, missing, jump) with the current health.c.
Expect: 16 checks green if the jump detector does not false-trigger during takeoff/brownout and the -0.35 m/s descent lands in time with touchdown under 0.5 m/s.
Result: first twin run, 16/16 checks, 30/30 points. Stuck fault detected in 0.091 s (limit 0.14), missing in 0.500 s, jump in 0.080 s (limit 0.50). Landings at 51.9, 52.2 and 57.8 s, touchdown speeds 0.25-0.26 m/s, no bounce. No false faults on the slow barometer or the healthy noise. Host suite 52/52.
Feeling: confidence 5/5, very satisfied — 30/30 on the first flight. The lab is clean, though the "sample tests require check" and tiny typing budget caught me off guard; in industry the CI runs the unit tests on every push for free.
Next: nothing, the task passed; ready to write feedback.

BLOCK DONE