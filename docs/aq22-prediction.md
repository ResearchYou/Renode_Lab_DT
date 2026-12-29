# aq22b prediction (written before any edit)

Prediction of what a first judged run of a new class group will show more often once the
statement states requirements instead of procedures and the local control sample is one smoke
case per function. Rows are the `always=` check ids of `trusted/mutations/EXPECTED`.

Highest expected frequency (the removed pseudocode/recipe was their only exact pin):
- `dose_no_antiwindup`: `dose-antiwindup` — the hold-at-the-limit rule in prose is the one
  subtle arithmetic condition; snowball anti-windup is not required, only the hold.
- `dose_no_reset_after_failsafe`: `chlorine-band,failsafe-dose` — the first valid call after
  an invalid period restarting at 190 mL/h with `dt` 0 (not 180 plus something).
- `dose_ki_6`, `dose_p_only`, `dose_constant`, `dose_wrong_target`: `chlorine-band`,
  `dose-response`, `dose-clamp`, `failsafe-dose` — gains and `dt` from valid calls in `now_us`.
- `dose_no_clamp`: `dose-clamp` — 0..400 clamp on the written setpoint; no longer shown in a
  local case.

Next (thresholds and state machines now stated only as requirements):
- `interlock_no_hold`, `interlock_invalid_clears`, `turb_timer_pauses`, `turb_reopen_after_1s`,
  `turb_close_at_400`, `turb_reopen_at_200`: `turbidity-interlock`, `interlock-invalid`,
  `alarm-word` — strict `>` 4.00 / `<` 2.00 and the 2 s restart on >= 2.00 or invalid.
- `alarm_cl_at_the_edges`, `alarm_cl_above_105`, `alarm_cl_below_45`, `alarm_high_at_2200`,
  `alarm_low_at_800`, `alarm_word_zero`, `state_wrong`, `state_degraded_first`: `alarm-word`
  — strict comparators, bits 0/5/6 kept, state precedence 2 > 3 > 1, and changing the word
  only when it changes.
- `level_no_hysteresis`, `level_start_early`, `level_start_late`, `level_stop_early`,
  `level_stop_late`, `level_speed_75`, `level_speed_100`, `overtemp_any_fault`,
  `overtemp_resumes`, `level_invalid_not_held`: `level-hysteresis`, `level-invalid-hold`,
  `pump-overtemp` — hysteresis memory, overtemp stops and needs a new < 1200 reading to restart.

Most likely requirement to be misread: the anti-windup condition (integrator held while the
output is at a limit and the error pushes further past it, including the 0 lower limit), then
the strict boundaries in the alarm word (2200/800/0.50/1.00), then the 2 s interlock timer
restart on an invalid or >= 2.00 reading. `failsafe-dose` F16 is next: "the next one answers
the second reading, with what the integrator adds in between" is easy to read as resetting on
every new reading.