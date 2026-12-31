# ud17 prediction (written before any flight measurement)

Question: can a pressure jump of J = 0.4 to 3 m, constant from a drawn time in 30.5 to 52 s
with drawn sign (rest of the plant unchanged, slow barometer from 30 s, drift from 32 s and the
two harmless hiccups included), be a fair and useful third fault at level 2?

This file is the prediction of steps 1 and 2 only. It is not edited after measurements start.

## Interface and residual

In `firmware/src/health.c` today the barometer enters as the raw register `baro_p` (1/16 Pa,
`BARO_SEQ` separately) and the fused altitude `z_est`. The reference pressure `p0` is not in
`health.c` at all: `fusion.c` learns it from the disarmed platform samples (`baro_calib_sum`
-> `p0_pa`), and learns an extra ground-reference correction `baro_offset` from the
barometer-minus-rangefinder error while the rangefinder is valid (500-sample average), then
freezes both. The smallest honest interface change is one extra float input to `health_step`:
the barometer altitude as `fusion` computes it, `baro_alt = (p0_pa - baro_p*0.0625)/11.9`
(optionally minus `baro_offset`). Nothing else in `health` knows `p0`, and passing `p0` plus
`baro_offset` separately is two numbers for one physical quantity.

Predicted residual r = (baro_alt - baro_offset) - z_est measured just before
`fusion_update_baro`, at 50 Hz. With the reference Kalman filter the barometer innovation
variance is S = P_pred + R, R = (4 Pa / 11.9 Pa/m)^2 = 0.1156 m^2, P_pred ~ 0.00135 m^2
over the 20 ms between updates, so the innovation standard deviation is ~0.342 m, i.e. the
barometer noise itself (0.34 m a sample). Because the filter gain on position is only ~0.012
per sample, z_est barely follows the barometer over one sample: consecutive residuals are
predicted to be nearly uncorrelated (lag-1 correlation ~0) outside the slow-barometer bursts.
A constant jump J is predicted to decay in the residual with the filter's ~2 s position
response, so it is visible for several seconds rather than one sample.

Predicted step-1 table (per phase, per flight, r in metres):

| Phase | mean | sd | largest | corr(k,k+1) |
|---|---:|---:|---:|---:|
| platform (armed 1-8 s) | 0.00 | 0.34 | 1.0-1.2 | 0.0 |
| climb (8-14) | 0.00 | 0.34 | 1.0-1.2 | 0.0 |
| train (14-17) | 0.00 | 0.34 | 1.0-1.2 | 0.0 |
| hold (17-26) | 0.00 | 0.34 | 1.0-1.2 | 0.0 |
| brownout (26-27.5) | -0.02 | 0.34 | 1.0-1.2 | 0.0 |
| buoy (20) | 0.00 | 0.34 | 1.0-1.2 | 0.0 |
| slow barometer (30-fault) | 0.00 | 0.30-0.34 | 1.0-1.2 | -0.2 to 0.0 |
| drift from 32 s | <0.02 | 0.34 | 1.0-1.2 | 0.0 |

(`phase` windows are those logged by the harness; the exact phase boundaries are in
`tools/study/ud17/README` or the report.)

## Predicted thresholds and delays

Flights are armed for ~59 s at 50 Hz, ~2950 new barometer samples. Zero false alarms in
20,000 flights is ~5.9e7 samples, so a two-sided Gaussian single-sample tail needs
z ~ 5.6-6.0 sigma. Predicted zero-false-alarm threshold t0 and the threshold with a 25 %
false-alarm margin t25 = 1.25 t0, with the predicted median delay (samples x 0.02 s) for a
jump well above threshold (delay saturates at the window length if J stays above threshold
for that long; a jump near threshold is missed or late):

| Detector | Parameter | t0 (m) | t25 (m) | predicted delay at J=3 m | predicted delay at J=0.4 m |
|---|---|---:|---:|---:|---:|
| a single sample | 1 | 2.0 | 2.5 | 0.02 s | mostly missed (J<t0) |
| b mean of N | N=4 | 0.98 | 1.23 | 0.08 s | missed (J<0.98) |
| b mean of N | N=8 | 0.68 | 0.85 | 0.16 s | missed (J<0.68) |
| b mean of N | N=10 | 0.60 | 0.75 | 0.20 s | missed (J<0.60) |
| b mean of N | N=20 | 0.41 | 0.51 | 0.40 s | missed (J<0.41) |
| b mean of N | N=50 | 0.26 | 0.32 | 1.00 s | 1.00 s |
| c N in a row, same sign | N=4 | 0.80 | 1.00 | 0.08 s | missed (J<0.80) |
| c N in a row, same sign | N=10 | 0.35 | 0.44 | 0.20 s | 0.20 s if J>0.44 |
| c N in a row, same sign | N=20 | 0.09 | 0.11 | 0.40 s | 0.40 s |
| c N in a row, same sign | N=50 | ~0 | ~0 | 1.00 s | 1.00 s |
| d CUSUM, k=0.5 sigma=0.17 m | h ~ 15 sigma ~ 5.1 m score | 5.1 | 6.4 | 0.05-0.08 s | 0.4-0.5 s |

All of the Gaussian numbers above are the prediction; the exact correlated/rolling-max
thresholds and the delay 99.9 % points will be measured in steps 1-3. The prediction is:
- the usable region is the low-J corner where N-in-a-row (N=10-30) or CUSUM with a centroid
  around 0.5-1 sigma catch J >= 0.4 m in 0.2-0.5 s at thresholds keeping 25 % of the
  false-alarm margin, while a single sample at 3 sigma (1.0 m) fails on almost every flight
  and a window of N=50 is too slow (1 s) for a tight delay D;
- whether the task exists at all depends on step 4: a jump detected after a few samples is
  predicted to pull z_est by a fraction of J (the filter gain is ~0.012 per barometer sample,
  so 0.1-0.5 s of wrong samples absorbs roughly 0.05-0.4 of J), and the negative-sign
  offset can make touchdown fire early (z_est <= -0.015 m while the drone is still above the
  platform by ~that fraction of J, then motors off). The prediction is that the smallest
  J will be limited not by detection but by this landing error and by the 0.5 m/s touchdown
  limit; if so the proposal must give the J range where both detection and landing keep 25 %
  of their limits, or say no.