# qt06: what the level 2 deferred-answer build step is expected to show

Written before any other change of qt06, before any C compiles and before any pod or image.

## Twin measurements (D7)

| Fact | Prediction |
|---|---|
| F1, `k_timer` to an absolute tick under the tickless kernel | the answer's first byte leaves about 20 to 70 us after the tick's beginning (least about 20, median about 35, most about 70); the model's 14 us wake + 21 us answer is 35 us |
| F2, relative timeout of `t` ms at the parse (`defer_relative_work`) | answer - tr - t between about 270 and 320 us over the seeds (the kernel takes one tick, plus 21 us parse and 14 us wake and 21 us answer); no request negative; the model's `defer_one_tick_pad` is 299.5 us |
| F3, `k_msleep(1)` poll while an answer is pending | about 28 000 to 31 000 instructions a second in the quiet windows (model 29 566, limit 18 000); it fails `idle-cost` and `deferred-deadline` |

## C and flights

- `defer_relative_work`: passes every check on both seeds; typed lines about 70 to 90 in all
  (`app.c` about 45 to 55, `meter_pure.c` about 30).
- Reference typed lines from the level 2 starter: about 90 (app.c 60, meter_pure.c 29, app.conf 1).
- Reference on 20 seeds: 20 of 20 pass every check; smallest margin about 48 % on
  `deferred-deadline` late (worst about 830 us of 1600 us), then about 69 % on R8 idle and about
  72 % on the grid read late (one tick-late read allowed by the draw, as qt04 saw).
- Processor seconds of the level 2 reference against the 30 s budget: about 8.0 least, 8.8 median,
  9.5 most; ratio about 0.29 of the budget.
- Pad 0 fails `deferred-deadline` (early by about 200 us) at seeds 1 and 2; the starter fails
  `answers`, `deferred-deadline`, `idle-cost`, `period-change`, `pulse-count`, `temp-value`.
- Every alternative passes at both seeds. `defer_one_tick_pad` answers about 300 us after t;
  the carried level 2 alternative (`one_thread_k_event_abs_sleep`) answers with the deferred queue
  in its single `k_event` thread.

## Model constants

- No constant moved for the deferred answer itself if F1 matches 14 + 21 us and F2 matches the
  one-tick pad; the model's deferred scheduling constants (`grid_late_us` 14, `answer_lat_us` 21)
  are expected to hold.
- The poll row's rate is an estimate (29 566/s from `POLL_WAKE_INSTR` 1331 and
  `POLL_MS1_PERIOD_US` 1500); F3 is expected to be the one measurement that may move a model
  constant, to the twin's polling wake cost and period.