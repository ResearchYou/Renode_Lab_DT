# Journal of Andrei Ionescu

## Block 1, start (min 0)
Read all the starter headers and sources first. Only `fusion.c` is a stub; `control.c` and `health.c` look done, `hub.c` drives everything at 500 Hz. Skimmed the problem statement: two-state Kalman [z, vz], calibrate accel bias and baro pressure at rest, fuse baro and rangefinder, ignore accel spikes >25 m/s2, valid range 50..4000 mm, baro offset from fresh rangefinder. Wrote the whole `fusion.c` in one go (calibration, predict with 2x2 covariance, baro update with offset learning, range update). Classic STM32 confidence, no Zephyr needed for this module. Expecting host tests to mostly pass; baro delay of 20 ms ignored for now (optional per spec, only ~2 cm).
Next: run `check` to compile and run the sample tests before spending a twin run.

## Block 1, after check
Ouch: the harness counted 140 typed lines for my one-shot fusion.c, exactly the hard allowance, so this block costs 40 minutes. Note for next time: giant rewrites are expensive under this line counter, split edits across blocks or write less.
Result: check compiled clean with -Werror and all 15 sample tests pass on the first shot (calibration, prediction, baro pull, range, control, health). Not surprised, the math is straightforward STM32-style register/float code.
Feeling: confidence 4/5, annoyance 4/5 at my own tooling/line-count surprise.
Next: run-twin to see the actual flights and host suite; the sample suite is not the grader's trusted suite.

## Block 1, after run 1 (~min 45)
Result: build and grader-files checks pass, but the trusted host suite fails 47/48: altitude error above 5.5 m on the barometer has RMS 0.128 m, limit 0.10 m. Flight checks did not even run. The sample suite did not catch this because it has no noisy-barometer RMS test.
Diagnosis: my process noise FUSION_SIGMA_A=1.2 is way too high for a noisy barometer (0.34 m per sample), the Kalman gain follows the baro noise too closely above rangefinder range where only the baro is available. Need to lower sigma_a (and/or raise R_BARO) so the estimate smooths over ~a second while still tracking the gusts.
Feeling: confidence 3/5, frustration 3/5 — chain of school-style hidden test suites, and I burned my whole line allowance on the first write so I cannot even edit this block.
Next block: retune the filter gains, keep the edit small, re-run twin.

BLOCK DONE

## Block 2, run 2 (~min 42)
Doing: retuned process noise. For a 2-state position-only KF the steady-state altitude std scales with q^(1/4), and 0.128 m at sigma_a=1.2 needs roughly 0.35 to get under 0.10 m with margin. Lowered FUSION_SIGMA_A from 1.2 to 0.35 (source: my own host-suite failure 0.128 m vs 0.1 m).
Expect: host suite passes all 48, flight checks finally run.
Result: 16/16 checks, 30/30 points, verdict=pass. Host suite 48/48. Both flights hold altitude within a few cm RMS, reject gust/payload drop, recover from brownout, detect stuck (0.094 s) and missing (0.500 s) baro, and land at ~49 s with 0.34 m/s touchdown. My one-line gain retune was the whole difference.
Feeling: confidence 5/5, satisfaction high; tooling annoyance 4/5 (line-count budget is weird — I spent 40 min for one file write — and the dual sample/trusted host suites are redundant; real embedded workflow would have one CI test suite plus the HIL run).
Next: done, all checks pass.

BLOCK DONE

