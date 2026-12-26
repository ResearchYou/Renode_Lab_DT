# Journal of Andrei Ionescu

## Block 1, start (~min 3)
Read all the starter files first; Zephyr style is new to me (no CubeMX, no HAL names). Problem statement says FIR is q15 sum, notch has feedback, engine needs a kernel object to sleep. I wrote all four pieces at once: q15_sat, FIR with 62-sample history in int64, notch with Q24 coefficients and Q15 feedback state in int64, engine with semaphore + half mask. Expect native tests maybe pass; I'm not sure the Q24/Q15 precision is enough for the 50 Hz notch. Running `check` before burning a twin run.

## Block 1, run 1 (~min 24)
Result: build PASS, trusted PASS, but native host suite FAIL: 93/95. Only notch-beyond-16-bits fails, by ~4 steps at values around 43000-58000 (exact 43121.09, got 43117). q15_sat and FIR all pass.
Feeling: confidence 3/5, annoyance 3/5 — no quick `check` in this lab, so the host failure cost a full twin run. Coefficient precision Q24 was apparently too coarse when the FIR feeds values up to 63958 into the notch. Going to Q28 (still fits int64 with YF=15) and rounding the Q28 shift.
Next: edit notch.c to Q28 + round, rerun.

## Block 1, run 2 (~min 45)
Doing: notch coefficients Q24 -> Q28 and round the Q28 shift instead of truncating.
Expect: host suite 95/95, then hardware checks should run.
Result: 11/11 checks PASS, 21/21 points. Host 95/95. Run-completes, stream-order, block-deadline (slowest 5.33 ms), filter-accuracy -97.9 dBFS, whine -94.5 dBFS, hum -56.3 dBFS, idle-noise -180 dBFS, loud-passage -100.3 dBFS.
Feeling: confidence 5/5, satisfied. Finished in two runs without hints, though I did write everything in one shot and wasted the first run on coefficient width.
Next: session done. Notes for the lab: no `check` command made iteration slower than Keil/CubeIDE; Zephyr k_sem/IRQ_CONNECT are fine once you see the starter. Also the grader's own `run-twin` error message pinpointed the notch precision fast.

BLOCK DONE

