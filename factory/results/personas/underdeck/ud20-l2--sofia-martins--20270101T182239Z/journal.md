# Journal of Sofia Martins

## Block 1 (~min 0)
Doing: read problem.md, health.h and the sample tests. Writing down what the module must do before coding.
- I only write `firmware/src/health.c`. The notes say `control.c` and `fusion.c` are given and work.
- The step receives `baro_alt` (pressure converted to metres, offset removed), `z_est` and `vz_est` (fused estimate), plus `baro_seq` and `baro_p`.
- Definitions I had to look up: "latched" = stays at 1, does not reset; "bias" and "windup" are in the Words table; "RMS" is in the table. Undefined abbreviation: "TA" in the hint line (I suppose teaching assistant), "IRQ" not in the problem. "1/16 Pa" is just the register scale.
- New sample: `new_baro_sample = 1` on the step `baro_seq` changed.
- Stuck: 5 equal values in a row = first value + 4 repeats (`HEALTH_STUCK_SAMPLES = 4`). 4 equal values = 3 repeats is not a fault. The header comment "consecutive equal new values" is ambiguous about whether it means 4 or 5 values, but problem.md line 82 says five equal values, four repeats are not a fault, so I use 5 equal values.
- Missing: no change of `BARO_SEQ` for more than 0.50 s. A 0.46 s pause is not a fault, so the margin is only 0.04 s.
- Jump: samples still change but all are 1.25 to 1.75 m off, up or down. Noise sigma is 0.34 m per sample. If I average N samples, sigma of the mean is 0.34/sqrt(N). With N=6, sigma_mean = 0.139 m; a threshold of 0.75 m is 5.4 sigma (very unlikely false alarm in 3000 samples) and the delay is 6*0.02 = 0.12 s, well under 0.50 s. I will use the recent mean of `baro_alt - z_est`.

Writing the first part now: new sample, stuck and missing detectors.

Expect: will not compile until the next block; no run yet.
Feeling: confidence 3/5 (maths clear), frustration 2/5 (the stuck wording needed rereading).
Next: finish the step, add jump detector and outputs; then add a noisy jump test to the sample suite before flying.
End of block: wrote the new-sample, stuck and missing logic (28 typed lines, inside the 30-line pace). Not compiled yet.

BLOCK DONE

## Block 2 (~min 20)
Doing: finished the jump detector (mean of last 6 innovations `baro_alt - z_est`, threshold 0.75 m), latched fault flags (`new_fault` only on the first step, `baro_fault` stays), descent command -0.30 m/s while failed, and touchdown/disarm at `z_est <= -0.015` only when `in_failsafe` is 1.
Expect: sample host tests compile and pass; there is no jump test in the sample suite yet, so check won't prove the jump detector.
Feeling: confidence 3/5. I am not sure the descent speed -0.30 gives enough time from 6 m at 36 s (problem says 0.26 m/s only just arrives; with the 0.1 m/s overshoot I expect about 0.40 m/s, 6/0.4 = 15 s, landing about 51 s). I will check the flight report later.
Next: run `check`, then add a noisy jump test before using a twin run.
Result: first `check` failed to compile: unused parameter `vz_est` with `-Werror` (I had not used it yet). Added `(void)vz_est;` (source: compiler error). Second `check`: PASS 16, FAIL 0.
Feeling: confidence 4/5 on the host suite, still 3/5 on the jump and the landing time because the sample suite has no jump and no flight. Frustration 1/5 (compiler message was clear).
Next: add a noisy jump test (and a slow-barometer no-fault test) in block 3, then run the twin.

## Block 3 (~min 40)
Doing: added `sample_health_jump` to `firmware/tests/test_sample.c`: jumps of +1.5 m and -1.5 m with 0.34 m Gaussian noise, plus 60 s healthy noise and 20 s slow barometer (each value 4 times).
Expect: `check` passes all 18 checks, including the jump within 0.50 s (our 6-sample window should fire after 0.10-0.12 s).
Result: PASS 18, FAIL 0. Jump checks pass.
Feeling: confidence 4/5. The host tests are green, time to see the real flight report.
Next: run the twin with my current firmware (run 1).
Run 1 result: build and trusted-inputs pass, but the grader's host suite fails 1 of 52: "no fault in the slow barometer pattern of four repeats (1 none): 1". 51 pass, so the jump tests, healthy 60 s and the other host tests pass. Flights not run because the host suite is red.
Feeling: frustration 4/5. My own slow test passed, but the grader's slow pattern raised one false fault. Confidence 2/5 on the slow pattern.
Hints used: hint 3 says after A,A,A,A the counter holds three repeats and after five values it is a fault; hint 2 says the stuck detector counts samples and only a different value resets it, while the missing detector counts time and a new sample resets the clock. My code matches both hints, so the false alarm is probably from the jump detector on the paused/repeated pattern or from a pause timing I did not model. I will add a slow pattern with 0.46 s pauses to the sample suite and see which detector fires.

## Block 4 (~min 65)
Doing: thought about the false slow-pattern fault. I also read hint 8: a repeated value has no new noise in it; a mean over repeated copies is noisier than 0.34/sqrt(n), and my detector should ignore a value it has already seen. I changed the jump detector so only a *fresh* value (baro_p different from the previous) enters the 6-sample window; repeats only feed the stuck counter. I also fixed my slow test to hold baro_alt with the repeated value, and added a 0.46 s gap test.
Expect: `check` passes all 19 tests; the grader's slow-barometer no-fault test should now pass because the window has 6 independent noise samples.
Feeling: confidence 3/5. Hint 8 explains the extra scatter (with 4 repeats my 6-sample mean had roughly 1.5 independent values, std about 0.28 m, so 0.75 m was only 2.7 sigma).
Next: `check`, then run twin run 2.
Result: `check` PASS 18 fail 0. Run 2 (seed 1988827559): 30/30 points, 16/16 checks PASS. Host suite 52/52. All three flights land (52.2 s, 52.7 s, 54.5 s), fault times 0.500 s missing, 0.081 s stuck, 0.080 s jump, touchdown about 0.30 m/s, bounce 0.
Feeling: very relieved, confidence 5/5. Hint 8 was the key: repeated barometer values are not independent samples for the jump average.
Next: write feedback.