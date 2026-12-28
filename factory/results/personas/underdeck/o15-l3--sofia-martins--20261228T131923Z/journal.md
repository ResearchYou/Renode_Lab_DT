# Journal of Sofia Martins

## Block 1 (~min 0-20)
Reading: problem.md, fusion.h, control.c, health.c, hub.c, tests/test_sample.c.

What I understood in my own words:
- I only write firmware/src/fusion.c. control.c and health.c are given and "work".
- Altitude z (m above platform, up +), vertical speed vz (m/s).
- Sensors: accelerometer 500 Hz, signed mm/s^2 including gravity, ~9810 at rest.
  Barometer 50 Hz, raw in 1/16 Pa, noise 4 Pa (~0.34 m), 20 ms late. Rangefinder
  25 Hz, mm, valid only 50..4000 mm inclusive; distance to water = altitude here
  (the problem says altitude is above the platform, and the check compares range
  with altitude, so I take z_range_m = range_mm / 1000).
- Calibration while disarmed: bias_ms2 = mean accel (m/s^2) - 9.81; p0_pa = mean
  pressure in Pa = mean(raw * 0.0625). Then z=0, vz=0, calibrated=1.
- Barometer altitude: z_b = (p0_pa - p_pa) / 11.9  (pressure falls 11.9 Pa per m).
  baro_offset = what baro shows above true altitude, so z_b - baro_offset ~ z_true.
  Learn baro_offset only while a valid rangefinder sample is at most 0.06 s old.
  Freeze it otherwise (especially above 4 m where range is invalid).

Equations I wrote down (two-state Kalman, state x=[z, vz]):
  Prediction with measured acceleration a = acc_mms2*0.001 - 9.81 - bias:
    z  <- z + vz*dt + 0.5*a*dt^2
    vz <- vz + a*dt
    F = [[1, dt],[0,1]], P <- F P F^T + Q
  Measurement (barometer, delayed T = 20 ms = FUSION_BARO_DELAY_STEPS*dt):
    baro measures z(t-T) = z(t) - vz(t)*T, so H = [1, -T]
    y = (z_b - baro_offset) - (z - vz*T), S = H P H^T + R, K = P H^T / S
    x <- x + K*y, P <- (I - K H) P
  Range measurement: H = [1, 0], y = range_m - z, R_range ~ (0.01 m)^2.
  Ignore accel samples with |a| > 25 m/s^2 (touch spike).

Words/things I had to guess or that are not defined in the statement:
- "two-state Kalman filter", "covariance" not in the Words table; I know the
  general Kalman equations from my probability/control courses, but the exact
  symbol meanings (p00, p01, p11) I infer from the comment "Symmetric 2x2
  covariance [z, vz]".
- What "baro_offset is what the barometer shows above the true altitude" means
  literally: if baro reads 2.3 m when true is 2.0 m, offset = +0.3 m.
- "20 ms late" and FUSION_BARO_DELAY_STEPS = 10 at 500 Hz (10*2 ms = 20 ms).
- "at most 0.06 s old (one rangefinder period is 0.04 s)" -> I track time since
  the last valid range sample in range_recent_s and only learn the offset if
  range_recent_s <= 0.06.
- "The accelerometer shows a spike of more than 25 m/s^2" -> is that the raw
  specific force or the acceleration after subtracting gravity and bias? I
  think after subtracting gravity and bias (a spike when touching the platform
  means true acceleration is huge); I will test |a| > 25.
- Host suite says "bias within 0.01 m/s^2 and platform pressure within 4 Pa" and
  loads of random-ish noise; double accumulators for the sums should be fine.

Plan (as suggested by problem.md):
1. calibration (this block)
2. predict
3. range
4. baro + offset
Then run `check` on the sample tests, then `run-twin`.

Writing calibration now.

Done: wrote fusion_calibrate_acc, fusion_calibrate_baro and
fusion_finish_calibration (and added #include "quad_hub.h" for the scales).
I also initialised the covariance to a small value (1e-4) because on the
platform z and vz are known to be 0 after calibration; the filter will open up
with the process noise during flight. Set range_recent_s to a large value so
no offset is learned before the first valid range sample.
Result: not compiled/tested yet, predict/range/baro are still stubs so the
sample suite would fail them anyway.
Feeling: confidence 3/5, frustration 2/5. The maths is clear, but I am not
sure about the tuning constants (Q and R) and the wording of "ignore such a
sample".
Next: fusion_predict with the spike guard and covariance propagation.

## Block 2 (~min 20-40)
Doing: wrote fusion_predict: a = acc*0.001 - 9.81 - bias, spike guard |a| > 25
-> coast (a = 0), z/vz integration, and the 2x2 covariance prediction with
process noise Q = S*[[dt^3/3, dt^2/2],[dt^2/2, dt]], S = 0.001 m^2/s^3.
Also range_recent_s += dt every step.
Result: not run yet. I am unsure about S: my quick Riccati estimate says with
barometer noise 0.34 m at 50 Hz, S = 0.001 should give a position std around
0.04-0.05 m and a time constant around a second. I will check against the
sample test numbers once range/baro are in.
Feeling: confidence 3/5, frustration 2/5. The Kalman algebra is fine; tuning
is the part I cannot verify by hand.
Next: fusion_update_range (and start the baro offset learning).

## Block 3 (~min 40-60)
Doing: wrote fusion_update_range. Accepts only 50 <= range_mm <= 4000
(unsigned comparison rejects 0xFFFFFFFF too), resets range_recent_s = 0,
treats range_mm/1000 as z measurement, H = [1, 0], R = 4e-4 (std 2 cm,
conservative for the 10 mm sensor noise). Standard scalar Kalman update on
z, vz and the 2x2 covariance; floored p00/p11 at 1e-8 to avoid negatives.
Result: not run yet. I used R = 4e-4 instead of (0.01)^2 because I worry a
too-small R will make the estimate chase single noisy rangefinder samples;
the host limit is 0.05 m RMS so I can tighten it later if needed.
Feeling: confidence 3/5, frustration 2/5. Still cannot check numbers until
update_baro exists.
Next: update_baro with 20 ms delay compensation and baro_offset learning.

## Block 4 (~min 60-84)
Doing: wrote fusion_update_baro: p_pa = raw*0.0625, z_b = (p0 - p_pa)/11.9.
If range_recent_s <= 0.06, learn baro_offset with alpha = 0.05 toward
z_b - z (z is locked to range while it is fresh). Measurement uses H=[1,-T]
with T = 10*0.002 = 0.02 s, R = 0.12 m^2. Standard Kalman update.
Ran `check`: all 15 sample tests PASS (SUMMARY pass=15 fail=0).
Result: the host sample suite is green. That does not prove the flight
checks (RMS limits, faults, landing) will pass.
Feeling: confidence 3/5, frustration 1/5. Relieved the algebra compiles and
the sample tests pass, but the numbers in the sample test are gentle (only
±0.3 m on baro pull).
Next: first `run-twin` to see the real report.
EXPECT before run: build ok, native tests ok, but I would not be surprised if
some flight check fails (maybe baro-fault timing or the landing accuracy);
I especially want to see hold-accuracy, anti-windup and failsafe-landing.

Run 1 (seeds 958907471/958907472): PASS 30/30 points, 16/16 checks.
Key numbers: host suite 48/48; hold RMS 0.026-0.043 m (limit 0.1);
gust max 0.128-0.183 m (limit 0.6); payload drop max 0.087-0.108 m (limit 0.4);
brownout overshoot 0.047 m and 31-32 s mean error -0.151 m (limit +-0.2);
stuck fault to FAILSAFE_LAND 0.095 s (limit 0.14); missing fault 0.500 s
(limit 0.39-0.67); landings at 52.791 s and 50.361 s (limit 60 s);
touchdown speed 0.347/0.351 m/s (limit 0.5); bounce 0; quiet throttle
2.422/2.382 (limit 3.5); median loop latency 35 us (limit 300 us).
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it passed on
the first run. The two parts I was least sure about (S=0.001 and
R_range=4e-4) were fine, and the mean altitude error at 13-14 s (-0.125 m,
limit ±0.2) is the closest margin besides anti-windup (-0.151 m).
Next: write feedback.json as the harness asks.
BLOCK DONE