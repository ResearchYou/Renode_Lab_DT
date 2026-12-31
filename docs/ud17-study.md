# ud17 study: is a pressure jump a good third fault at level 2?

**Answer (part 1, all samples): yes from J = 2.5 m for the window and CUSUM detectors;
only the single sample with 25 % margin needs J >= 2.9 m.**  With all samples the slow
barometer's repeats inflate the 20,000-flight zero-alarm thresholds to 0.6-2.1 m, while the
filter absorbs a jump into `z_est` in ~1.5 s.  At J=2.5 mean6/8/10/12 and CUSUM k=.68 have
a 99.9 % delay of 0.10-0.18 s with 25 % margin (and mean12/16/CUSUM k=.34/.68 still do at
J=2.9-3.0); what fails below 2.9 is the single sample with 25 % margin.  J=3.0 was the end
of the sweep, not a limit found.  Part 2 below shows that skipping repeated values restores
white residuals and lowers the thresholds toward the predicted ones.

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

## Part 2 (ud18): detectors that skip repeated values
Prediction: docs/ud18-prediction.md (written before measurements; results:
~/lab-scratch/ud18/results/prediction_vs_measurement.txt).  `hostfly_jump.c` now has a
`distinct` switch: a repeated barometer value (same `baro_p` as the previous sample) is
skipped.  Old commands repeat byte for byte (`cmp` on ud17 `resid` and `jump` outputs).
20,000 no-jump flights (same seeds 4000000..4019999; 1,541 distinct samples/flight) and
500 jumps per J = 0.4..3.0 (seeds 5000000..5000499).

| detector, distinct values | t0 (m) | t25 (m) | old all-samples t25 |
|---|---:|---:|---:|
| single | 2.070 | 2.587 | 2.587 |
| mean4 | 1.077 | 1.346 | 2.322 |
| mean6 | 0.853 | 1.067 | 1.777 |
| mean8 | 0.748 | 0.935 | 1.664 |
| mean12 | 0.636 | 0.795 | 1.484 |
| mean16 | 0.604 | 0.755 | 1.343 |
| mean25 | 0.491 | 0.614 | 1.032 |
| run6 / run8 / run12 | 0.655 / 0.533 / 0.311 | 0.819 / 0.666 / 0.389 | 1.579 / 1.574 / 1.175 |
| CUSUM k=0.34 / k=0.68 | 4.679 / 1.588 | 5.849 / 1.986 | 23.23 / 7.895 |

Delays (t25 distinct, 500 jumps/J; det% med/p99.9 s; full table results/delays.txt):
| detector | J=1.0 | J=1.25 | J=1.5 | J=1.75 | J=2.0 | J=3.0 |
|---|---:|---:|---:|---:|---:|---:|
| mean12 .795 | 100% .19/6.23 | 100% .14/.25 | 100% .12/.18 | 100% .10/.14 | 100% .08/.12 | 100% .06/.08 |
| mean16 .755 | 100% .24/6.27 | 100% .20/.29 | 100% .16/.24 | 100% .14/.20 | 100% .12/.17 | 100% .08/.10 |
| CUSUM k=.34 h5.849 | 100% .18/1.07 | 100% .12/.24 | 100% .10/.16 | 100% .08/.12 | 100% .06/.10 | 100% .04/.05 |
| CUSUM k=.68 h1.986 | 100% .12/6.21 | 100% .06/.26 | 100% .04/.11 | 100% .02/.07 | 100% .02/.05 | 100% .00/.02 |
| run8 .666 | 95% .40/10.3 | 100% .14/8.78 | 100% .14/5.76 | 100% .14/.44 | 100% .14/.14 | 100% .14/.14 |

A repeated value at the jump costs no sample: 500/500 first samples after the jump are on
the jump tick and differ from the previous value.  The prediction's white thresholds were
close for single/mean windows (mean12 predicted .53 vs measured .636) and low by 1.2-1.5x
for CUSUM; the prediction missed the 4-10 s tails at J<=1.1 (the filter absorbs the jump
before the window crosses: t25 mean12 fails 52 % of flights at J=0.8 vs 7 % at J=1.0)
and guessed single could only do J>=2.5 (a threshold sweep shows it does J=1.25-1.75 at
97 % with a 1.8 % false-alarm rate, so the "single must fail" condition is not met there).

**Step 3 proposal: no range meets every condition.**  Nearest is [J1,J2]=[1.25,1.75] m,
D=0.5 s (fresh seeds 9500000/9501000): accepted distinct detectors mean12/mean16/CUSUM
k=.34/k=.68 all 1000/1000 within 0.75D=0.375 s (mean25 998, run8 964); landing and
rate-limits 2000/2000 with slowest accepted mean16 (seeds 9600000..9601999, desc_min 0.281,
desc_max 0.606, touchdown 0.365); every detector passes some flights (none fails always).
It breaks the two "must fail" conditions: single best sweep (threshold 1.6 m) fails only
1.8 % (97 % jump pass, 0.3 % no-fault false alarms) and all-samples best sweep (mean25,
threshold 0.70 m) fails 0.0 % (100 % jump pass, 0.1 % FA).  The lower range [0.5,1.0] m
makes single fail 32.9 % (threshold 1.4) and all-samples mean25 fail 13.7 %, but distinct
t25 detectors fail 1000/1000 because of the filter-absorption tails (best mean12 441/1000,
CUSUM .34 607/1000).  Full counts: ~/lab-scratch/ud18/results/step3_fresh.txt.

## Part 2 reference and statement
The study detector is in tools/study/ud17/ud18_health.c (with ud18_health.h): mean of the
last 16 DISTINCT values of `baro_alt - z_est`, threshold 0.755074 m, plus the reference
stuck/missing/touchdown code.  It is 104 typed (non-blank, non-comment) lines against 65
for reference/firmware/src/health.c (+39, including the extra baro_alt argument and state
reset).
Statement sentences: "The barometer noise is 4 Pa (about 0.34 m) a sample; on the third
flight its pressure jumps by J drawn in [J1,J2] m (sign drawn) from a drawn time 30.5 to
52 s, while its value keeps changing and BARO_SEQ keeps counting.  Your firmware must flag
the fault within D, never before it, and must not raise a false fault in any 60 s flight
with no jump (or in the other two flights)."  The statement gives noise, J range, D and
"no false alarm in a 60 s flight"; the participant works out that repeated slow-barometer
values must be skipped, chooses a window N from the noise and false-alarm tail, and sets
the threshold from the desired false-alarm rate and the allowed delay.

## What the review adds
The copy `ud18_health.c` averaged the size of the residual instead of the residual; it now does what the measured
detector does (the mean's size against the threshold). It has not flown. The two "must fail" conditions of part 2 were
the reviewer's and stricter than the level needs: the best of all single thresholds (1.6 m, 4.7 sigma) passes 97 % of
the flights of [1.25, 1.75] m, but finding it takes the same reasoning (some 1,500 samples a flight, no false alarm)
that the level wants to teach, and 3 sigma, half a jump or 2.6 m fail. Four window designs pass 1,000 of 1,000. So
[1.25, 1.75] m with D = 0.5 s is the candidate for a third flight; see UnderDeck in the hub's ROADMAP.
