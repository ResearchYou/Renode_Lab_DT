# mp07 prediction (written before the first pod)

Written 2026-12-30 10:50 EET, before any `mp07-*` pod was issued. Not edited afterwards.
First pod expected within a few minutes of writing (one pod for P1..P3, then two for P4).

Predicted exit code, verdict, score and failed check ids. Scores include the weight-1
`trusted-inputs` check recorded by `Manifest.check` beside SPEC section 5's points (level 1
16 points, level 2 35 points).

| Row | What | Exit | Verdict | Score | Failed ids |
|---|---|---:|---|---|---|
| P1 | level 1 reference, level 1, `MP_SEED` 1, 2, 3 | 0 each | pass each | 17/17 each | none |
| P2 | level 2 reference, level 2, `MP_SEED` 1, 2, 3 | 0 each | pass each | 36/36 each | none |
| P3 | level 2 starter, level 2, `MP_SEED` 1, 2, 3 | 1 each | fail each | 14/36 each | `onset hysteresis spike latch ack silence resound buzzer lamp` |
| P4 | `run_cluster.sh`: l1 reference L1 seeds 1..40; l2 reference L2 seeds 1..40; `judge.py` | 0 each judge | pass | none | 40/40 and 40/40 pass, no failing seed |

P3 detail: the starter's pure functions are complete, so `build`, `host-tests` and
`run-completes` pass, as do the level 1 checks `encoder`, `step`, `status` and `priority`
(13 of 35 SPEC points + `trusted-inputs` = 14/36); the nine level-2 checks listed fail, the
same nine the host model (`Policy` level 1 on level 2 plans) fails.

P4 calibration: the first flight of each pod is the plain smoke at seed 1 through the same
script; predicted `panel.log` md5 starts `b64a57033665` (level 1) and `6b409831a2b0` (level 2).

## Typed lines (difflib non-blank lines of reference files not in the starter's)

| Level | Starter | `mp_pure.c` | `medpanel.c` | Predicted total | SPEC estimate (+20 %) | Cap |
|---|---|---:|---:|---:|---:|---:|
| 1 | `firmware/src` (stubs) | 56 | 131 | 187 | 216 | 250 |
| 2 | `levels/2/firmware/src` | 0 | 86 | 86 | 110 | 250 |

Prediction: both levels under the cap; level 2 lower than the SPEC estimate because the level
2 reference keeps the level 1 input layer and adds only the alarm state machine, buzzer/lamp
and the silence/acknowledge handling.

## Margins table, expected reference value on the twin

Values in microseconds; the SPEC model's reference value is in parentheses. The twin has a
500 us tick and a 10 ms absolute loop grid; the smoke measurements at l1s1/l2s1
(`mp03-matrixA`) were alarm 8932 (L1), alarm 113931, buzzer_on 122423, ack 47438,
resound 2049400, turn 58000, step 52500, status 9501 at L2 with the 10.5 ms relative loop.
With the absolute grid the loop phase stays ~0.5..1.5 ms after the plant's 20 ms grid.

| L | Quantity | Limit | SPEC model | Expected twin reference | Expected margin |
|---:|---|---:|---:|---|---|
| 1 | alarm shown from raw crossing | 400000 | 400 | 500..10500 (worst ~10400) | >= 97.4 % |
| 2 | alarm shown from raw crossing | 400000 | 100400 | 100500..102000 | >= 74.5 % |
| 2 | buzzer on from raw crossing | 400000 | 100400 | 100500..102000 | >= 74.5 % |
| 1,2 | turn shown from last gross edge | 500000 | 50400 | 50500..61000 | >= 87.8 % |
| 1,2 | step shown from push press | 500000 | 50400 | 35000..61000 | >= 87.8 % |
| 1,2 | flow shown from flow change | 500000 | 400 | 500..1500 | >= 99.7 % |
| 2 | alarm change after acknowledge | 500000 | 50400 | 50500..61000 | >= 87.8 % |
| 2 | silence mutes from key press | 500000 | 50400 | 50500..61000 | >= 87.8 % |
| 2 | buzzer returns, least | 1500000 | 2050400 | 2050500..2071000 | >= 36.7 % over |
| 2 | buzzer returns, most | 2800000 | 2050400 | 2050500..2071000 | >= 26.0 % |
| 2 | minimum duration against longest spike | 100000 | 70000 | 100000 vs 70000 | 30.0 % over |
| 2 | key debounce window against longest key bounce | 30000 | 20000 | 30000 vs 20000 | 33.3 % over |

The turn, step, acknowledge and silence values are predicted to grow by up to one loop period
over the model's 50.4 ms (the worst bounce settles at 20 ms, plus the 30 ms window, plus up to
one tick until the next pass); every margin remains above 25 %, as does `resound` at worst
2071 ms against 2800 ms (26.0 %).