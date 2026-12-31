# ud18 prediction (written before any ud18 measurement)

Question: if filters skip repeated barometer values (distinct values only), the residual is
white again in the slow barometer window.  What are, for windows of N = 4, 6, 8, 12, 16,
25 distinct values and for two-sided CUSUM with k = 0.34 m and k = 0.68 m over distinct
values, (1) the largest statistic in 20,000 no-jump flights, (2) the delay after a jump of
J = 1.0, 1.25, 1.5, 1.75, 2.0 m (the filter absorbs the jump with a time constant of about
1.5 s, so detections must happen before the residual decays), and (3) for which J the
single-sample detector can still work with the 25 % threshold margin?

## Baseline from ud17 (already measured)

The old all-samples residual has white sd 0.338 m before 30 s, lag-1 correlation +0.759
and mean -0.066 m in the slow-barometer phase (30 s to the fault), and the slow barometer
delivers each value four times with 0.46 s gaps.  The old all-samples thresholds were
inflated to single 2.07 m, mean4 1.86 m, mean6 1.42 m, mean8 1.33 m, mean10 1.22 m,
mean12 1.19 m, mean16 1.07 m, mean25 0.83 m, CUSUM k=0.34 18.58 m score and k=0.68 6.32 m
score.  Skipping repeated values removes about 3 of every 4 samples in the slow bursts
and leaves roughly 1,500-1,600 distinct samples per 60 s flight instead of 1,893.

## Predicted largest statistic in 20,000 no-jump flights (white, sigma = 0.338 m)

With distinct values the residual should be white with sigma about 0.338 m (the repeats
were the cause of the correlation; the repeated values are identical noise copies, so
dropping them does not bias the selected values).  For a Gaussian sample of about
20,000 x 1,550 = 3.1e7 distinct samples, the maximum of a rolling mean of N scales as
sigma*sqrt(2 ln(3.1e7/N))/sqrt(N), and the maximum single sample as about 5.6 sigma.
Predicted t0 (zero false alarms in 20,000 flights) and t25 = 1.25 t0 (25 % margin):

| detector | distinct t0 | distinct t25 | old all-samples t0 (measured) |
|---|---:|---:|---:|
| single sample | 1.90-2.07 m | 2.4-2.59 m | 2.07 m |
| mean N=4 | 0.93 m | 1.16 m | 1.86 m |
| mean N=6 | 0.76 m | 0.95 m | 1.42 m |
| mean N=8 | 0.65 m | 0.82 m | 1.33 m |
| mean N=12 | 0.53 m | 0.66 m | 1.19 m |
| mean N=16 | 0.46 m | 0.58 m | 1.07 m |
| mean N=25 | 0.37 m | 0.46 m | 0.83 m |
| CUSUM k=0.34 m (1 sigma) | 2.8-3.3 m score | 3.5-4.1 m score | 18.58 m score |
| CUSUM k=0.68 m (2 sigma) | 1.4-1.9 m score | 1.8-2.4 m score | 6.32 m score |

CUSUM thresholds are in metres of accumulated score (k and h in the same units as r); the
expected in-control ARL 6e7 samples gives h ~ sigma*ln(6e7)/(2*k_dimensionless): about
3.1 m for k=1 sigma and 1.5 m for k=2 sigma.

## Predicted delays (t25 thresholds, healthy 50 Hz after the jump)

Rule used for the prediction: after the jump the residual starts at +-J and decays with
tau ~ 1.5 s (the filter absorbs it), so a detector must cross within the first few samples.
For a rolling mean of N distinct values the window is already full of pre-jump values;
after k post-jump samples the mean is k*J/N in magnitude, so it crosses t25 at
k = ceil(t25*N/J) samples (delay k*0.02 s) if J > t25; if J is close to t25 or below it,
detection relies on noise and has a long tail or misses.  For CUSUM the score grows by
J-kref per sample, so delay ~ (h/(J-kref))*0.02 s if J > kref.

| detector (t25) | J=1.0 | J=1.25 | J=1.5 | J=1.75 | J=2.0 |
|---|---:|---:|---:|---:|---:|
| single 2.4-2.59 m | miss | miss (noise tail) | rare tail | rare tail | ~20-40 % detect, long tail |
| mean4 1.16 m | miss (thr>J) | 0.08 s | 0.08 s | 0.06 s | 0.06 s |
| mean6 0.95 m | ~0.12 s, marginal | 0.10 s | 0.08 s | 0.08 s | 0.06 s |
| mean8 0.82 m | 0.14 s | 0.12 s | 0.10 s | 0.08 s | 0.08 s |
| mean12 0.66 m | 0.18 s | 0.14 s | 0.12 s | 0.10 s | 0.08 s |
| mean16 0.58 m | 0.20 s | 0.16 s | 0.14 s | 0.12 s | 0.10 s |
| mean25 0.46 m | 0.24 s | 0.20 s | 0.16 s | 0.14 s | 0.12 s |
| CUSUM k=0.34, h~3.5-4.1 | 0.10-0.13 s | 0.08-0.10 s | 0.07-0.08 s | 0.06-0.07 s | 0.05-0.06 s |
| CUSUM k=0.68, h~1.8-2.4 | 0.12-0.15 s | 0.10-0.12 s | 0.08-0.10 s | 0.06-0.08 s | 0.05-0.07 s |

A repeated value at the very moment of the jump: the plant applies the jump to the next
fresh pressure sample; if the slow-barometer repeat rule holds the old value for up to
3 more samples (0.06 s) or a 0.46 s pause is in progress, a detector that skips repeated
values loses that sample (0.02 s if the jump sample itself repeats the old value); the
prediction is a cost of 0 to 0.02 s at the jump moment plus the normal slow gap, and
because the jump ends the slow barometer (healthy 50 Hz afterwards) the sample after the
repeated one is fresh.

## Predicted usable region

- Single sample with 25 % margin can still do only J >= ~2.5-2.75 m (threshold 2.4-2.59 m
  plus noise); between 2.0 and 2.5 it has a long tail or misses.
- Windows of N=8..25 distinct values and both CUSUMs should detect J = 1.0 to 2.0 in
  0.05-0.25 s; the best trade-off is a window of 8-12 distinct values (threshold
  0.66-0.82 m) or CUSUM k=0.68.
- Prediction for the proposal: a range about [1.0, 1.75] or [1.0, 2.0] m (at least 0.5 m
  wide) with D around 0.30-0.40 s should let at least three distinct-value detectors
  finish within 0.75 D, while single-sample best threshold and all-samples windows fail
  on well over 30 % of flights; the all-samples mean of N=10 threshold 1.22 m fails for
  J <= 1.75 by missing, and mean25 threshold 0.83 m fails for J=1 by threshold > J.