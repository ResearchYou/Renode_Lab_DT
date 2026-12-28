# bn08 prediction (written before any bn08 change, at 932ae775)

D1 sets one counted limit for `deferred` at both levels: 6 tokens; D2 adds `report_first` as an
accepted alternative at both levels and in the model.

## Reference on the twin, seeds 1 and 2

Model on the new level 1 plan: worst `deferred_tokens` 2 and worst `outbox_tokens` 3 at each of
seeds 1 and 2. The twin adds only microseconds, no token turn: predict the twin gives
`deferred_tokens` worst 2 and `outbox_tokens` worst 3 at both seeds, equal to the model's, and
`postponed`/`deferred` worst 2 of 6 (67 % margin).

Processor seconds per run (twin): new level 1 reference has two sleeping reader threads and three
slow points instead of none; predict 10 to 11 s at seeds 1 and 2 (bn06's old level 1 reference
was 8.5 to 9.5 s), against the 40 s budget. Level 2 firmware is unchanged: predict 16 to 19 s,
against its new 100 s budget.

## Rows where the twin will not say what the model says

- `slow_without_postponed` (moved): the model does not block its bus thread, the C patch reads in
  the bus thread for 300 ms. Expect it also fails `poll-answer`, `ignores`, `one-frame` and maybe
  `token`/`outbox` on the twin (as `slow_in_bus_thread` does), where the model fails only
  `deferred,postponed,turn`.
- `deferred_without_token` (moved): the model's one thread sends from the request path; the C
  reader thread sends while the bus thread waits. Expect `turn` (and maybe `ignores`) on the twin
  where the model fails `turn` at seed 1 only; bn06 at level 2 saw `lost-token` at seed 1.
- `slow_in_bus_thread`: the check set may differ by one (`ignores`/`one-frame`) from seed to seed,
  as the model's own seed 1 and 2 differ.
- The other four (`deferred_never`, `one_deferred_slot`, `deferred_reuses_first`,
  `deferred_plus_report`) should do on the twin what the model says. So 2 or 3 of the seven differ.

## Typed lines and existing rows

Measured with `pace.typed_lines_by_file` on the staged D3 files: new level 1 = 187, new level 2 =
161 (both inside 60..250; bn07's 181/152 arithmetic did not apply the move-free rule exactly).
Of the 20 existing level 1 model wrong rows, 8 change their EXPECTED `always`/`sometimes` line on
the new plan at seeds 1 and 2 (`hangs_on_bad_data`, `header_span_wrong`, `header_start_wrong`,
`length_one_byte`, `outbox_never`, `resync_inside_data`, `stale_value`, `takes_other_token`);
the other 12, the alternatives and the red-team rows keep their lines.