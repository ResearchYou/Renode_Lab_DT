# mp05 prediction (written before the first pod)

Written 2026-12-30 09:16 local (EET), before any `mp05-*` pod was issued. Not edited afterwards.

## D3 host suite cases: predicted pass/fail

The 19 named cases are the worked examples of SPEC section 7 for the four pure functions:
`mp_decode_step` (7 cases), `mp_debounce_step` with `mp_debounce_init` (2 cases),
`mp_alarm_true` (6 cases), `mp_priority` (4 cases).

Wrong files are the smoke `trusted/smoke/smoke/mp_pure.c` compiled with one switch:
`priority_lowest`, `WRONG_DECODE_REVERSED`, `WRONG_THRESHOLD_GT`, `WRONG_DEBOUNCE_NONE`.
(The existing `priority_lowest` arm of the smoke pure file is made to pick the later index on a
tie so that the tie worked example `{1,1,0,0} -> 0` rejects it; with no switch defined the
preprocessed file must be unchanged.)

`P` = pass, `F` = fail. Stubs return 0 for `mp_decode_step`, false for `mp_debounce_step` and
`mp_alarm_true`, and -1 for `mp_priority`; `mp_debounce_init` does nothing.

| Case | Function | Expected | stubs | reversed | threshold_gt | debounce_none | priority_lowest |
|---|---|---|---:|---:|---:|---:|---:|
| `decode_cw_0_2` | `mp_decode_step` | +1 | F | F | P | P | P |
| `decode_cw_2_3` | `mp_decode_step` | +1 | F | F | P | P | P |
| `decode_cw_3_1` | `mp_decode_step` | +1 | F | F | P | P | P |
| `decode_cw_1_0` | `mp_decode_step` | +1 | F | F | P | P | P |
| `decode_ccw_2_0` | `mp_decode_step` | -1 | F | F | P | P | P |
| `decode_none_0_3` | `mp_decode_step` | 0 | P | P | P | P | P |
| `decode_none_1_1` | `mp_decode_step` | 0 | P | P | P | P | P |
| `alarm_pressure_450` | `mp_alarm_true` | true | F | P | F | P | P |
| `alarm_pressure_449` | `mp_alarm_true` | false | P | P | P | P | P |
| `alarm_reservoir_30` | `mp_alarm_true` | true | F | P | F | P | P |
| `alarm_reservoir_31` | `mp_alarm_true` | false | P | P | P | P | P |
| `alarm_air_70` | `mp_alarm_true` | true | F | P | F | P | P |
| `alarm_battery_15` | `mp_alarm_true` | true | F | P | F | P | P |
| `debounce_held_30ms` | `mp_debounce_step` | 0 until 130 ms, then 1 | F | P | P | F | P |
| `debounce_glitch_5ms` | `mp_debounce_step` | stays 0 | P | P | P | F | P |
| `priority_both_high` | `mp_priority` | 0 | F | P | P | P | F |
| `priority_res_only` | `mp_priority` | 2 | F | P | P | P | P |
| `priority_bat_only` | `mp_priority` | 3 | F | P | P | P | P |
| `priority_none` | `mp_priority` | -1 | P | P | P | P | P |

Predicted counts: smoke (no switch) 19 passed / 0 failed. Stubs: 13 failed, 6 passed
(`decode_none_0_3`, `decode_none_1_1`, `alarm_pressure_449`, `alarm_reservoir_31`,
`debounce_glitch_5ms`, `priority_none` pass by chance). `WRONG_DECODE_REVERSED`: 5 failed
(the four clockwise and the counter-clockwise step). `WRONG_THRESHOLD_GT`: 4 failed (the four
equality-true cases). `WRONG_DEBOUNCE_NONE`: 2 failed (both debounce cases).
`priority_lowest`: 1 failed (`priority_both_high`).

Calibration predicted: `gen_plan.py` L1 s1 and L2 s1 `plan.txt` byte-equal to
`~/lab-runs/mp04/m1m7a/output/output/{l1s1-plain,l2s1-plain}/plan.txt`; the plain smoke flown
after the switches are added has `panel.log` md5 `b64a57033665...` (L1 s1) and
`6b409831a2b0...` (L2 s1). `tests/test_host_vectors.py` fails when one expected value in
`test_pure.c` is edited by hand.

## D2 plan range: predicted nearest the end of a range

Over the 4000 plans (levels 1 and 2, seeds 1..1000 and 50001..51000) I expect these to touch
the allowed bound: edge count at both 137 and 211 (the SPEC section 4 bounds); `fphase` at 0
and 400; `end` at 20700000 us (the 20.7 s upper bound); initial reservoir at 500, flow at 140
and battery at 100 (draw maxima that are also the plant maxima); reservoir/flow/battery change
values reach the same draw bounds inside the plant ranges. Pump values nearest but not at a
plant bound: occlusion pressure up to about 489 (11 below 500), air up to about 109 (11 below
120), reservoir low down to about 19 (19 above 0), battery low down to 7 (7 above 0). Times
are all on the 10 ms grid, non-negative, and the last change/edge before `end`. Counts in
every plan: 2 push presses, 4 spikes, 4 hover-off and 4 hover-on, 4 turns, 4 hovers total 8.

## D4 void cut points

The flown excerpt `tests/data/l1s1-flown.panel.log.gz` has 500 lines and its last line is
`20700000 END`. Every cut after lines 1..499 lacks `END` (and some also lack `STAMP`, `EV`,
`IN` or `S` lines), so `panel.evaluate` raises `panel.Void` for all 499 cut points: predicted
499 void, 0 not void. Removing its first `STAMP` line leaves 206 stamps for a plan that needs
207 (`end // 100000`), so void. Whole it passes. The silent log from `panel.fly(plan, "silent")`
at seed 1 is not void and fails 5 of 6 checks at level 1 (all but `run-completes`) and 13 of
14 at level 2 (all but `run-completes`).
