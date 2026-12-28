# Journal — Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (hub.c, fusion.c, control.c, motors.c) — standard little RTOS project, fusion is a 2-state Kalman, control is cascade P/PI with feed-forward. Then read problem.md. My job is only health.c, ~80 lines: stuck baro = 4 repeats after first read (so 5 identical new samples), missing = BARO_SEQ frozen > 0.50 s (not the 0.46 s pause), latch fault, descent command, touchdown only in failsafe at z <= -0.015.

Not used to Renode/Zephyr, but health.c is pure C and the sample tests run natively, so no HAL nonsense here. Wrote the whole health.c in one go: new-sample first, then stuck/missing detection, latched flags, -0.30 m/s descent (real sink ~0.40, well inside 0.2..0.8 and well under the 0.5 touchdown limit; from 6 m it still lands with ~9 s to spare), touchdown latched with disarm.

Expect: sample tests green on health, fusion/control unchanged so their checks should stay green too. Let's run check.
Result: check failed first on -Werror unused variable `new_sample` (my own leftover), removed it. Second check: 15/15 PASS, including the 48-check grader host suite in the twin.
Run 1 (seed 918599493): 30/30 points, 16/16 checks PASS on the first flight pair. Missing flight: detected 0.500 s after last sample, landed 57.42 s, touchdown 0.298 m/s. Stuck flight: detected 0.086 s after the 4th repeat, landed 52.01 s, touchdown 0.313 m/s. -0.30 m/s command gave ~0.30 m/s real sink and no bounce.
Feeling: confidence 5/5, satisfaction 5/5. Done in one block, 49 typed lines, one twin run. Mostly a pure-C logic exercise though; Zephyr/Renode were already wired in hub.c so I did not really touch either. That is my only complaint: the lab is called Zephyr/Renode but the actual work is a plain C state machine, and the grader's farm of checks is fine but the sample suite being editable is a bit pointless. Still, 30/30 first try.

BLOCK DONE