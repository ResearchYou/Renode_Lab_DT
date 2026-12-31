# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: hub.c wires fusion, health and control every 2 ms; only health.c is a stub. Skimmed problem.md after. Looks like a straightforward detector + latch + touchdown state machine, ~80 lines, nothing exotic. Wrote all of health.c in one go: new-sample flag, 4-repeat stuck detector, 0.50 s missing timeout, latched fault with one-shot new_fault, constant descent -0.40 m/s, touchdown below -0.015 m only in failsafe. Skipped the recommended step-by-step and went straight to check.
Expect: sample host tests green on health.
Result: first check failed on -Werror unused parameter (vz_est), added (void)vz_est. Second check: 15/15 PASS.
Feeling: confidence 4/5. Annoying that a stub parameter triggers -Werror, but fine.
Next: run-twin to see the two flights.

## Block 1, run 1 (~min 6)
Doing: ran the untouched health.c implementation on the twin.
Expect: probably close; maybe descent speed needs tuning.
Result: 30/30, 16/16 checks PASS on both flights on the first run. Stuck fault detected in 0.095 s, missing in 0.500 s (limit 0.39-0.67), landing at 47.6 s and 47.2 s, touchdown speed 0.41 m/s, no bounce. Trusted host suite 48/48.
Feeling: confidence 5/5, mildly surprised it went through clean; the only friction was the -Werror unused parameter on the stub. Zephyr exposure was minimal, basically plain C.
Next: none, passed. Write feedback.

BLOCK DONE

