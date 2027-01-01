# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the headers. Equations I wrote down:
- baro altitude: z = (p0 - p) / 11.9
- prediction: z += vz*dt + 0.5*a*dt^2, vz += a*dt, a = acc - 9.81 - bias
- Kalman covariance P with F=[[1,dt],[0,1]], measurement variance R_baro=0.34^2, R_range=0.01^2
Wording I am unsure about: the problem says altitude is above the platform, but the rangefinder "looks down at the water" and is valid 50..4000 mm. I am assuming the water reference and the platform are the same z=0, and I will check this in the run report. Also "baro_offset is what the barometer shows above the true altitude" matches baro_alt - offset = true z.
Typed too much at once at first (135 lines!) and the harness said the block allowance was 60, so I reverted and am adding the code in smaller pieces.

Doing: implemented calibration (acc bias, p0), covariance helper and predict with 25 m/s^2 spike rejection.
Expect: still fails host tests because baro/range updates are TODO; next block finishes them.
Feeling: confidence 3/5, a bit stressed by the typing limit. Next: implement fusion_update_baro, fusion_update_range and offset learning, then run check.

## Block 2, check (~min 32)
Doing: finished fusion_update_baro (with offset learning while rangefinder fresh) and fusion_update_range (valid 50..4000 mm only).
Expect: build clean, sample host suite green.
Result: check passed 16/16 sample tests.
Feeling: confidence 4/5, relieved the native suite is green; still nervous about the simulated flights and the barometer fault timing.
Next: run the twin once and read the full report.

## Block 2, run 1 (~min 35)
Doing: first run-twin with the complete fusion filter.
Expect: build and host suite green; see which flight checks pass and whether the baro fault is detected in time.
Result: 29/30 points, 15/16 checks. Only Quiet throttle fails: throttle total variation 4.133 and 4.118 vs limit 3.5. Everything else passes, including fault detection and landing.
Feeling: confidence 4/5, slightly annoyed that it is one check away. The equations say the velocity estimate is noisy from barometer corrections, so the throttle jitters.
Next: lower the filter process-noise q from 0.005 to 0.001 so the velocity estimate is smoother, then run again.

## Block 2, run 2 (~min 40)
Doing: changed FUSION_Q_ACC from 0.005 to 0.001 to smooth z and vz.
Expect: quiet-throttle total variation drops under 3.5; watch anti-windup and hold accuracy do not regress.
Result: 30/30 points, 16/16 checks pass. Quiet throttle total variation dropped to 2.556 and 2.477 (limit 3.5); all other checks still pass, with different random seeds.
Feeling: confidence 5/5, very happy. The key insight was that the barometer noise was entering the velocity estimate too strongly through the Kalman gain; lowering q made the altitude loop quieter without hurting tracking.
Next: session done, write feedback.
BLOCK DONE