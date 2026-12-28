# qt07 prediction, before any change

Written before any other change of qt07, from the tree at `379b3f4d`: the model's verdicts
at seeds 1 and 2 (`meter.evaluate(simulate(draw(s, 2), design))` for every design of
`meter.mutants(2)`, `meter.starter(2)`), the qt06 trial flights (`qt06-ref20`,
`qt06-variants`, `qt06-poll5`) and qt04's level 1 and 2 flights (`qt04-matrix-*`,
`qt04-margins-*`). No pod of qt07 has run.

## Rows of level 2 the twin will not do as the model says

- **`defer_poll_1ms`.** The model at seeds 1 and 2 says `deferred-deadline` and `idle-cost`
  (19 961 and 20 596 instr/s against 18 000). On the twin the poller measured 19 939 and
  20 280 instr/s at seeds 1 and 2 but 17 211 instr/s at seed 5 (`qt06-variants`, `qt06-poll5`),
  and seed 5 failed only `deferred-deadline`. So `idle-cost` is a check that fails on some
  seeds only: D2 writes the row `always=deferred-deadline sometimes=idle-cost`. No limit moves.
- **`msleep1_poller`, `flag_checked_every_1ms`, `print_in_idle_loop`.** The model has no
  tickless clock drift: it says `msleep1_poller` fails `answer-deadline`, `deferred-deadline`,
  `idle-cost`; `print_in_idle_loop` only `idle-cost`; `flag_checked_every_1ms` `idle-cost` at
  seed 1 and `deferred-deadline`, `idle-cost` at seed 2. On the twin all three wake about every
  1.5 ms with the tick off, and qt04 saw the kernel clock lose about 400 us a second and
  `temp-grid` and `period-change` fail at seeds 1 and 2 (`qt04-why-l2`). Predicted: the twin
  also fails `temp-grid` and `period-change` on both seeds for all three, and
  `flag_checked_every_1ms` fails `deferred-deadline` on both seeds (a parse delayed by a
  1.5 ms poll cannot land in the 1600 us window reliably; the model's seed 1 just fits at
  1287 us after t). EXPECTED is written from the model as the brief says; the correction, if
  the twin confirms it, goes in EXPECTED with its cause in `SPEC-DELTA-qt07.md`.
- **`flag_then_fixed_sleep`.** The model gives idles of 19 464 and 19 837 instr/s, just over
  18 000, so it names `idle-cost` as always beside `answer-deadline`, `deferred-deadline`,
  `period-change`, `temp-grid`. qt04's twin row for the same fault failed `answer-deadline`,
  `period-change`, `temp-grid` and not `idle-cost`. Predicted: the twin may stay under 18 000
  on one or both seeds (`idle-cost` then `sometimes=`), while `deferred-deadline` will fail
  (its frame waits up to a 100 ms sleep, 35 to 85 ms late in the model).
- **`grid_timer_restarted_on_wake`.** The model fails `idle-cost` at seed 1 (the restart
  loses enough reads to trip "asleep but not working", idle itself 3 652 instr/s) and not at
  seed 2; qt04's EXPECTED has it as `sometimes=idle-cost`. Predicted: the same seed-dependent
  `idle-cost`/`period-change`/`temp-grid` shape on the twin as in qt04.
- **Older rows that now also fail `deferred-deadline` in the model.** `flag_then_sleep_to_next_read`
  (frames parsed only on a grid wake, 267 to 756 ms late), `flag_then_fixed_sleep` (35 to
  100 ms late), `uart_polled_by_timer` (2.8 to 5.8 ms late), `msleep1_poller` (9 to 10 ms
  late), `yield_poller` (stopped at `CUT`, no deferred answer), `nonce_ignored` (nonce 0
  makes the temporal matcher swap the two deferred answers, 162 ms late/before), and
  `defer_blocks_other` (the second deferred frame is parsed after the first due, 123 to
  177 ms late). The twin's judge uses the same `evaluate`, so all are predicted to match the
  model at seeds 1 and 2; `flag_then_sleep_to_next_read` also fails `answers`, `pulse-count`,
  `temp-value`, and `answer-deadline`.
- **New rows predicted to match the model at both seeds:** `defer_answers_immediately`
  (`deferred-deadline`, ~327 to 340 ms early), `defer_no_tick_pad` (`deferred-deadline`,
  212 to 214 us early — confirmed by qt06's twin), `defer_early_half` (`deferred-deadline`,
  ~164 to 170 ms early), `defer_late_past_window` (`deferred-deadline`, 2 387 us after t+w),
  `defer_single_slot` (request 4 unanswered: `answers`, `deferred-deadline`, `pulse-count`,
  `temp-value`), `defer_ignores_cmd3` (requests 4 and 5 unanswered: the same four checks),
  `defer_blocks_other` (`answer-deadline`, `deferred-deadline`).
- **`nonce_ignored`** now fails `deferred-deadline` beside `answers` (the two deferred
  answers' nonces are 0, so `evaluate` attributes them in the wrong order); twin uses the
  same validator, predicted to match.

## Older patches that do not make sense on the new reference

Of the 32 patches under `trusted/mutations/l2/`, six apply to the new reference without
change (`answer_before_complete`, `change_loses_a_point`, `change_loses_a_point_on_target`,
`count_once_per_interrupt`, `nonce_ignored`, `tickless_not_enabled`). The other 26 conflict
because the new reference replaced `answer(frame, &grid)` with `answer(frame)` over file-scope
`grid`/`next_read`/`pending`, and replaced the direct grid timer start with `arm_timer()`
(the earlier of the next grid instant and the earliest deferred due). All 26 faults still
make sense as one student change; they are rebased:

- `busy_wait_to_the_grid`, `old_timer_left_armed`, `grid_timer_restarted_on_wake`,
  `period_change_ignored`, `new_grid_from_command`, `new_period_on_old_origin`,
  `grid_from_boot`, `relative_sleep`: the old hunks name `grid->origin`, `answer(..., &grid)`,
  or the old timer start; each fault is re-expressed against `arm_timer()`/`next_read` while
  leaving command-3 handling as the reference (except `relative_sleep`/`grid_from_boot`,
  whose grid fault is in the new timer/thread logic).
- `flag_then_fixed_sleep`, `flag_then_sleep_to_next_read`, `flag_checked_every_1ms`,
  `msleep1_poller`, `uart_polled_by_timer`, `yield_poller`, `polled_flag`,
  `print_in_idle_loop`, `temp_read_every_wake`, `main_parks_in_empty_loop`: the old hunks
  replace the `k_poll` loop of the old reference; the new loop also takes `grid_due` to
  answer deferred entries, so the mutant's loop is rewritten to keep that fault while
  replacing only the wait/receive strategy named by its row.
- `housekeeping_10ms`, `check_every_10ms`, `work_grows_with_history`, `pulse_counted_twice`,
  `period_hard_coded`, `stale_temperature`, `temp_read_on_request`,
  `pulses_read_on_request`: trivial context moves in the new `app.c` (same fault, same
  `meter_pure.c`).
- One old patch could not be kept literally: **`old_timer_left_armed`** started a second
  `k_timer` with the new period while the grid timer was left to fire. On the new reference
  the grid timer is also the deferred-answer timer (`arm_timer`); the rebased patch starts
  the second timer on a period command without calling `arm_timer`, so the old grid timer
  keeps its old instant and the new timer adds the new period — the same fault.
- **No older patch is reported as meaningless;** if any rebase cannot compile or does not
  fail its named check it will be reported with its log lines, not forced.

## Smallest margin per level on the new images (predicted)

- **Level 1** (unchanged files, new image `qt07-l1`): `idle-cost` instructions a second over
  the quiet windows, worst 308 091.7 of 600 000 at seed 4, margin 48.6 % (qt04-margins-l1).
  Processor seconds 10.9 / 11.1 / 11.4 of 40 s.
- **Level 2** (`qt07-l2`): `deferred-deadline` late, model study seeds 1..200 and
  50001..50200 worst 789.4 / 789.1 us of 1600 us, margin 50.7 %; twin trial `qt06-ref20`
  worst 790 us at seed 50006, margin 50.6 %. Next: `idle-cost` 5 154.0 of 18 000, margin
  71.4 %; `pulse-cost` 310.4 of 5000, margin 93.8 %; grid late 82.8 of 2000, margin 95.9 %;
  answer latency 21.0 of 2000, margin 99.0 %; processor seconds 7.7 / 8.8 / 9.0 of 30 s
  (ratio 3.3 at the most). No measured limit under 25 % is expected; none would move.

## Graded starter's score at level 2

Baseline stays `build, trusted-inputs`: its host suite is red (49 of 74 cases pass), so no
run is flown. 1 + 1 = 2 of 29 points (6.9 %); the reference is 29 of 29. The old total was
26 (2 of 26 = 7.7 %); `deferred-deadline` adds weight 3.

## On-target mutant for the new subject

`defer_ignores_cmd3_on_target` (sibling of `defer_ignores_cmd3`): in `meter_pure.c`,
`meter_parse_request` refuses command 3 only under `#ifdef __arm__`, and is unchanged on the
host. Host suite: passes all 38 cases (the `#else` is the reference). Run checks predicted to
fail with the model's `defer_ignores_cmd3`: `answers`, `deferred-deadline`, `pulse-count`,
`temp-value` (both command-3 requests have no answer: `request 4: no answer to its last
byte`); `temp-grid`, `period-change`, `idle-cost` and `pulse-cost` pass, no deferred timer is
armed. The existing `change_loses_a_point_on_target` stays and still fails only
`period-change` at both seeds.