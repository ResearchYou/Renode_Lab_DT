# ud17 study: is a pressure jump a good third fault at level 2?

**Answer: yes, but only for J = 2.9-3.0 m.**  A fair zero-false-alarm threshold exists for
all J, but the slow barometer's repeated values inflate the 20,000-flight zero-alarm
threshold to 0.6-2.1 m, while the filter absorbs a jump into `z_est` in ~1.5 s; below ~2.9 m
a jump is missed or late (99.9 % tail 8-10 s for J<=1.5).  For J=2.9-3.0 four detector
families catch it within 0.12 s with 25 % of every limit.

## Method and interface
Work is in `tools/study/ud17/` (`fw/` copy of reference firmware, `hostfly_jump.c`,
`configs/`, `analyze_results.py`); `firmware/`, `reference/`, `trusted/` untouched.
`hub.c` logs `baro_alt = (p0_pa - baro_p*0.0625)/11.9`, `corrected = baro_alt - baro_offset`,
and `r = corrected - z_est` before `fusion_update_baro`; `health.c` calls a detector hook.
In health.c as given `p0` and `baro_offset` are not visible: `p0_pa` is learned from the 1 s
disarmed platform calibration in `fusion.c`, `baro_offset` from the barometer-minus-
rangefinder average while the rangefinder is valid.  Smallest honest interface change: one
extra `health_step` input, the barometer altitude as fusion computes it (one float).
`hostfly_jump.c` draws the jump from `seed ^ 0x4A554D50`: time 30.5-52 s (20 ms grid), sign
drawn, pressure offset J metres; the slow barometer from 30 s ends at the fault (healthy
50 Hz rate afterwards, like a stuck sensor's rate).  Fixed seeds: step 1 1000000.. (none),
2000000.. (stuck), 3000000.. (missing); detector survey 4000000..4019999; jumps
5000000..5000499; forced landing grid 6000000..6000199; fresh check 9000000..9000999;
proposal landing 9300000..9301999.  Raw data and summaries: `~/lab-scratch/ud17/results/`.

## Step 1: residual, 6,000 flights (results/step1.txt)
2,000 each none (60 s), stuck to fault, missing to fault.  sd/max in m, lag-1 last.

| phase (s) | none mean | none sd | none max | none lag1 | stuck sd/max | missing sd/max |
|---|---:|---:|---:|---:|---:|---:|
| platform 1-8 | -0.004 | 0.340 | 1.765 | -0.002 | 0.340/1.674 | 0.339/1.665 |
| climb 8-14 | -0.015 | 0.337 | 1.671 | 0.011 | 0.337/1.623 | 0.338/1.610 |
| train 14-17 | 0.001 | 0.338 | 1.486 | -0.007 | 0.338/1.504 | 0.338/1.520 |
| hold 17-20 | 0.000 | 0.338 | 1.673 | -0.003 | 0.339/1.590 | 0.338/1.655 |
| buoy 20-22 | -0.001 | 0.338 | 1.639 | -0.001 | 0.337/1.498 | 0.338/1.594 |
| hold 22-26 | -0.001 | 0.338 | 1.605 | 0.001 | 0.338/1.637 | 0.339/1.483 |
| brownout 26-27.5 | +0.045 | 0.339 | 1.557 | 0.003 | 0.339/1.512 | 0.339/1.637 |
| recovery 27.5-30 | -0.023 | 0.338 | 1.785 | 0.005 | 0.338/1.673 | 0.338/1.779 |
| slow 30-fault/60 | -0.066 | 0.342 | 1.608 | 0.759 | 0.339/1.665 | 0.339/1.560 |
| drift 32-fault/60 | -0.070 | 0.342 | 1.608 | 0.759 | 0.339/1.491 | 0.340/1.560 |

Pre-30 s the residual is white (sd 0.338 m, lag-1 0); the slow barometer's four repeats
make it correlated (+0.75) and biased (-66 mm) after 30 s.

## Prediction against measurement (results/prediction_vs_measurement.txt)

| quantity | predicted | measured |
|---|---:|---:|
| residual sd pre-30 / slow | 0.342 / 0.30-0.34 m | 0.337-0.340 / 0.342 m |
| residual lag-1 pre / slow | 0 / -0.2..0 | 0.00 / +0.759 |
| single t0 / t25 | 2.00 / 2.50 m | 2.069 / 2.587 m |
| mean10 t0 / t25 | 0.60 / 0.75 m | 1.216 / 1.521 m |
| mean50 t0 / t25 | 0.26 / 0.32 m | 0.616 / 0.770 m |
| CUSUM k=.34 t0 | 5.1 m score | 18.58 m score |
| delay J=3 single / mean10 / CUSUM | .02 / .20 / .06 s | .00 /.08 / .14 s med |

Prediction missed the slow-barometer correlation inflating thresholds and predicted
meanN delay as N samples (the window is already full before the jump).

## Step 3: detectors (20,000 no-fault flights; results/step3_false_alarms.txt, step3_delays.txt)
C detectors in `hostfly_jump.c`: (a) one sample, (b) mean of last N, (c) N in a row same
sign beyond threshold, (d) two-sided CUSUM (kref metres).  False alarm = any alarm in
20,000 no-fault flights (slow barometer, train, brownout, drift included); t0 = largest
statistic (0 false alarms), t25 = 1.25 t0 (25 % margin); 500 jumps/J, same seeds.

| detector | t0 (m) | t25 (m) | FA/20k t25 | J=2.9 delay med/p99.9 | J=3 delay med/p99.9 |
|---|---:|---:|---:|---:|---:|
| a single | 2.070 | 2.587 | 0 | 0.00/0.07 | 0.00/0.04 |
| b mean6 | 1.422 | 1.777 | 0 | 0.06/0.08 | 0.06/0.08 |
| b mean8 | 1.331 | 1.664 | 0 | 0.08/0.10 | 0.08/0.10 |
| b mean10 | 1.217 | 1.521 | 0 | 0.10/0.12 | 0.10/0.12 |
| b mean50 | 0.616 | 0.770 | 0 | 0.26/0.41 | 0.26/0.39 |
| c run6 | 1.263 | 1.579 | 0 | 0.10/0.10 | 0.10/0.10 |
| c run50 | 0.309 | 0.386 | 0 | 0.98/2.96 | 0.98/2.95 |
| d CUSUM k=0.34 | 18.58 | 23.23 | 0 | 0.18/0.24 | 0.16/0.22 |
| d CUSUM k=0.68 | 6.316 | 7.895 | 0 | 0.06/0.08 | 0.06/0.08 |

Usable region: J=2.9-3.0 m, t25 thresholds, D=0.20 s (bounded by landing); mean6/8/10,
run6 and both CUSUMs meet D with >25 % margin, single only at J>=2.9.  Wrong designs:
single 3 sigma (1.02 m) false-alarms on 19,694/20,000 (98.5 %); mean4 0.8 m on 18,336/20,000
(91.7 %); mean50 too slow (median 0.26 s); no detector 0.

## Step 4: what the jump does to the flight (results/step4_grid.txt)
Forced delay grid 200/cell with reference descent (-0.42/-0.34) and reference `fusion.c`:
failsafe-landing passes 100 % at D=0 all J, 100 % at D<=0.2 J<=2, 98 % at D=0.2 J=3, 69-95 %
at D=0.4-4.0 (negative jumps absorb velocity error: true sink <0.2 m/s or premature
touchdown/free-fall); rate-limits 100 %; anti-windup fails only on jump<32 s (30.5-32 s is
already landing), so keep it judged on the missing flight.  z_est error at detection grows
with J*delay (mean 0.02 m at D=0, 0.08 at J=2 D=0.1, 0.35 at J=3 D=0.4, 0.60 at J=3 D=1.0).
Proposal 2,000 flights (seeds 9300000..9301999): failsafe-landing 2000/2000, rate-limits
2000/2000, 0 early, delay median 0.060 / p99.9 0.080 / max 0.100 s, desc_min 0.271,
desc_max 0.597, touchdown max 0.366, bounce 0, sink after claim min 0.284 m/s;
|z_est-true| at fault median 0.005 / p99.9 0.564 / max 0.689 m, at landing max 0.017 m.

## Step 5: proposal (results/step5_fresh.txt)
J drawn 2.9-3.0 m, time 30.5-52 s, sign drawn, slow barometer ends at fault; largest delay
D=0.20 s from jump to new_fault/FAILSAFE_LAND; 0 false alarms in a flight (threshold >=1.25
x largest residual statistic in 20,000 no-fault flights).  Fresh 1,000 seeds
9000000..9000999, J drawn 2.9-3.0, pass = no alarm before jump, delay <=0.15 s (25 % of D),
failsafe-landing and rate-limits pass, plus separate 1,000 fresh no-fault false alarms:

| design | pass/1000 | no-fault FA/1000 | note |
|---|---:|---:|---|
| a single t25 2.587 m | 1000 | 0 | |
| b mean6 t25 1.777 m | 1000 | 0 | |
| b mean8 t25 1.664 m | 1000 | 0 | |
| c run6 t25 1.579 m | 999 | 0 | one delay 0.20 s; 1000 at D=0.20 |
| d CUSUM k=.68 h=7.895 | 1000 | 0 | |
| single 3 sigma 1.02 m | 22 | 988 | 97.8 % alarm early |
| mean50 t25 0.770 m | 7 | 0 | 89 % >D=0.20 |
| no detector | 0 | 0 | |
| mean4 0.6 m | 75 | 1000 | 92.5 % alarm early |

Statement sentences: third jump flight (J 2.9-3.0 m, time 30.5-52 s, sign drawn, noise
4 Pa = 0.34 m/sample already given), slow barometer 30 s to fault, flag within 0.20 s and
never before the fault, false alarm in a flight fails; interface: health_step also receives
the barometer altitude fusion computes (one float, `(p0_pa - baro_p*0.0625)/11.9 -
baro_offset`).  Reference needs ~12-18 typed lines in health.c (level 2: 59 -> ~72-77).
Checks losing meaning: `baro-fault` gains jump clause; `anti-windup` stays judged on the
missing flight; `rate-limits` sink window already stops at fault; earlier windows precede
30.5 s.

## Step 6: cost and recommendation (results/step6_cost.txt; docs/MEASUREMENTS.md)
One 56 s reference flight = 55.2-55.3 s processor (o9); o8 50 s flights 52.7-53.8 s ahead /
84.2-86.8 s held back, two-flight evaluation 79 s ahead / 132 s held back.  Third flight
costs ~+55 s processor (+50 %, ~165 s) and +30-50 s wall; 300 s per-flight budget unchanged.
One flight cannot cleanly carry jump plus stuck/missing: after the jump is flagged
`baro_fault` latches and fusion disables the barometer, so the second detector cannot run.
Recommend a separate third flight (jump only, own seed), keeping the two existing flights.