# PREDICTION (helio1, written 1 Jan 08:12 before the first run)

Parameters fixed before the first run: reference P&O on duty = 1 % step (10 counts of 1/1000),
decision period 30 ms, settling 15 ms, average of 8 readings at 1 ms. INC and P&O on panel
voltage (0.3 V outer step, 1 ms inner proportional loop) use the same cadence. Level 2 sweeps:
1 % duty points over 0..0.95, 5 ms settle and 2 readings per point (about 0.7 s and 96 points a
sweep). The prediction is for LOST over the uncut (battery-unbound) part of 60 s runs, 1000
draws from each of two seed bases.

| Design | Predicted median LOST | Predicted worst LOST | Could pass a limit? |
|---|---|---|---|
| reference P&O duty, settling + averaging | 0.01-0.02 | 0.04-0.07 | right |
| incremental conductance | 0.01-0.03 | 0.05-0.09 | right (might be worse than reference near small dV) |
| P&O on panel voltage, inner loop | 0.01-0.03 | 0.05-0.09 | right |
| fixed duty, best in hindsight over all draws | 0.12-0.22 | 0.30-0.45 | wrong |
| fixed share of Voc (0.76, read once) | 0.12-0.22 | 0.30-0.45 | wrong |
| P&O looking again every 1 ms, no settle | 0.08-0.20 | 0.25-0.45 | wrong |
| P&O without averaging (1 reading) | 0.04-0.08 | 0.10-0.20 | wrong, may pass some draws |
| P&O step 10x too large (10 %) | 0.08-0.15 | 0.20-0.35 | wrong |
| P&O step too small (0.1 %) | 0.12-0.25 | 0.30-0.50 | wrong |
| P&O that never turns round at duty end | 0.03-0.08 | 0.10-0.25 | wrong, may pass some draws |
| level 2, no sweep (any of the three right ones) | 0.12-0.20 | 0.25-0.40 | wrong |
| level 2, one sweep at start only | 0.10-0.20 | 0.25-0.40 | wrong |
| level 2, sweep every 1 s | 0.10-0.20 | 0.25-0.40 | wrong |
| level 2, sweep every 10 s (all three right) | 0.02-0.04 | 0.06-0.10 | right if T in window |
| level 2, sweep on power change (all three right) | 0.02-0.05 | 0.07-0.12 | right if threshold catches shadow |

Limit prediction: LOST <= 0.10 (a limit at 0.08-0.12 is my guess). The margin rule (25 %) wants
reference worst <= 0.75 * limit, so reference worst <= 0.075-0.09. My concern is that the
small-step and no-average wrong designs could pass some draws, and that the P&O voltage loop
might not be as clean as duty P&O. If the sky's cloud ramps (0.3-3 s) are too gentle for the
period-30 ms tracker to show its settling advantage, a fixed hard edge in every sky (0.5 s,
0.3 -> 1.0) is the cheapest change I would try once; I expect it to raise reference LOST by
about 0.005-0.01 and the 1 ms-settle and no-average designs by 0.02-0.05.

Sweep cost prediction: one full sweep costs about 0.5-1.0 % of the run's ideal energy, so
T = 1 s loses about 0.5 * 60 * 0.7 % = 0.2-0.4? No: 60 sweeps x 0.7 % = 0.42 of energy in
the swept time, of which maybe half is below MPP -> LOST 0.15-0.30. With T between about 3 and
30 s LOST should stay under 0.08; T >= 45 s and T <= 1 s should lose when the mast windows move.

Battery A3 prediction: with the reference (CV/CC control at 1 ms) the cloud opening overshoots
14.4 V by 0.02-0.06 V (inductor current and 0.06 ohm); the tracker that only stops perturbing
at 14.4 V overshoots by 0.08-0.20 V (0.06 ohm x the current jump, plus no back-off). Both stay
below a 14.7 V limit; if the naive one reaches 14.55 V the distance to 14.7 V is 0.15 V, half
the 0.3 V headroom.

A4 prediction: the passing region (LOST <= 0.10) of the reference grid (step 0.2-2 %,
period 5-200 ms, average 1-32) is not a point: small steps need long averages, short periods
with short averages are noisy, long periods miss cloud ramps. I expect roughly 40-70 % of the
valid grid to pass and at least the box step 0.5-1 %, period 15-100 ms, average 4-32 to pass.

Part B prediction: Analog.STM32_ADC feeds a channel a constant value (FeedSample) and converts
on demand; I expect it gives the sampled value from before the conversion or at conversion
start, not a C# callback at conversion time, and that a sequence of 2-3 channels works but one
FeedSample is not per-channel. Continuous mode + DMA through Zephyr's adc driver: does not
work (the model may not implement continuous/DMA) or works only single channel. Timer start:
does not start a conversion without a software trigger (or works as the same conversion).
PWM duty read from TIM3/TIM4 CCR/ARR at 1 kHz: works, cheap; one Pod of a few seconds.
