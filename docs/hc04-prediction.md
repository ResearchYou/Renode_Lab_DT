# hc04 prediction (written 2027-01-01 20:36, before the first pod)

Host numbers below are from the hub's unmodified `solar.py`/`plant.c`/`designs.c`
(`pred_host.py` on the relay, draws 1..3, base 1, `solar.py`'s own `evaluate`).

## Harvest: worst judged window, twin against host

Host reference, worst judged window over draws 1..3 of level 1:

| draw | host worst window harvest | window |
|---|---:|---|
| 1 | 0.99565 | panel A, 9.374..10.178 s |
| 2 | 0.99561 | panel A, 3.000..6.249 s |
| 3 | 0.99588 | panel A, 15.401..17.109 s |

Prediction for the twin (policy and lean), level 1 draw 1:

- policy: worst window harvest 0.9956 +/- 0.0010 (predicted twin/host ratio 1.000,
  no window more than 1 % below the host model). The 1 ms policy wakes with the ADC
  sequence at the tick boundary and writes TIM4 in the same quantum; the plant change
  takes effect on the same 20 us grid step, so the only difference from the host model
  is the boot offset of a few ms and the quantisation at the hook time.
- lean: worst window harvest 0.994 +/- 0.002 (predicted twin/host ratio 0.998..1.001).
  It reads its two sequences back to back at the 10 ms absolute deadline, i.e. 1..2 ms
  later than the host reference's samples at 8 and 9 ms, and writes the next duty after
  them.
- Through the level-2 sweep (7 ms points) the predicted loss is the ADC sequence time
  (0.3 ms) as a share of 7 ms (about 4 % of the point's settling time), which the host
  reference's 5 ms settle absorbs; predicted harvest still inside 1 % of the host model
  in every window, worst about 0.99.

## Conversion start to duty change

Measured in probe B1: a 3-channel `adc_read` sequence takes about 306 us on the twin.
Prediction:

| firmware | conversion start (CR2 SWSTART) to TIM4 CCR1 write of the new duty |
|---|---:|
| policy | 0.31..0.45 ms (one sequence, then integer/double tracker step) |
| lean | 0.62..0.80 ms (two back-to-back sequences, then integer step) |

## Processor seconds of one 30 virtual s run (prediction)

The probe's 1 ms callback cost 206..235 processor s for 60 virtual s (103..117 s per
30 virtual s) with 3M plant steps. The new plant does the same 1.5M steps for 30 s
without a 1 ms callback; the remaining predictors are the firmware wake-ups and ADC
reads (policy and silent 30,000 a run, lean 6,000 ADC reads and 3,000 wake-ups).

| row | predicted processor s for 30 virtual s |
|---|---:|
| policy reference | 110..150 |
| lean reference | 95..125 |
| silent (policy `silent`, 1 ms loop with ADC) | 95..125 |
| silent (stub doing nothing, plant alone) | 85..115 |

If lean comes out above 60 processor s, step 3's variants will say where the time goes.
The prediction is that the plant's 20 us stepping (1.5M steps) is the largest share.

## Failed checks of the host model, rows at draws 1..3 (base 1)

Level 1:

| row | draw 1 | draw 2 | draw 3 |
|---|---|---|---|
| reference | none | none | none |
| slowest_speed | none | none | none |
| silent | charge-held, harvest | charge-held, harvest | charge-held, harvest |
| fixed_duty | harvest | harvest | harvest |
| no_charge_limit | charge-voltage | charge-voltage | charge-voltage |
| off_at_limit_for_good | charge-held, harvest | charge-held, harvest | charge-held, harvest |

Level 2:

| row | draw 1 | draw 2 | draw 3 |
|---|---|---|---|
| reference | none | none | none |
| sweep_when_steady | none | none | none |
| silent | battery-off, harvest, short-off | battery-off, harvest, short-off | battery-off, harvest, short-off |
| sweep_upper_half | harvest | harvest | harvest |
| no_battery_protection | battery-off | battery-off | battery-off |
| duty_zero_enable_left | battery-off, short-off | battery-off, short-off | battery-off, short-off |
| restart_at_once | no-retry, restart | no-retry, restart | no-retry, restart |

Never edited after the first pod.
