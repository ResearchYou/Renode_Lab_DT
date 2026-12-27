# uv10 prediction: the level 1 matrix and the margins on image uv10-l1

Written before any image of this task was built. Source of the run columns: the host model
(`corridor.py`, `Plant(seed, mut=...)`), which matched the C firmware's rows in uv09, plus
the changes of this task (per-controller positive conditions, the SysTick watch); the host
suite column is from the pure-function mutants of `tests/test_uv_host.py`.

P = passes, F = fails, - = not run. Columns: ht host-tests, st startup-sequence,
cf conflict-free, po phase-order, mg min-green, cs cycle-split, pd pedestrian, nd no-dark,
rc run-completes. `build` and `trusted-inputs` pass in every row. Rows are flown with
`UV_RUN_ANYWAY=1` (except reference), so a red host suite does not hide the run checks.

| row | ht | st | cf | po | mg | cs | pd | nd | rc |
|---|---|---|---|---|---|---|---|---|---|
| reference | P | P | P | P | P | P | P | P | P |
| starter (graded) | F | - | - | - | - | - | - | - | - |
| starter (run anyway) | F | F | F | F | F | F | F | F | P |
| yellow_street_seconds | F | P | P | F | P | F | s1 P, s2 F | P | P |
| all_red_skipped_no_demand | F | P | P | F | P | F | P | P | P |
| overlap_one_tick | P | P | F | F | F | F | P | P | P |
| bounce_counted | P | P | P | P | P | P | F | P | P |
| request_in_clearance_lost | P | P | P | P | P | P | F | P | P |
| clearance_constant | F | P | P | P | P | P | F | P | P |
| walk_without_request | F | P | P | P | P | P | F | P | P |
| startup_skipped | P | F | P | P | P | P | P | P | P |
| green_below_min | F | P | P | P | F | F | P | P | P |
| split_swapped | F | P | P | P | P | F | P | P | P |
| cycle_plus_500 | F | P | P | P | P | F | P | P | P |
| lamp_yellow_off | F | P | P | F | P | P | P | F | P |
| ped_green_during_main | F | P | F | P | P | P | P | P | P |
| no_all_red | F | P | P | F | P | F | P | P | P |
| clearance_half | F | P | P | P | P | P | F | P | P |
| startup_no_allred | P | F | P | P | P | P | P | P | P |
| tick_changed | P | F | P | F | P | F | F | P | F |
| tick_restored | P | P | P | P | P | P | P | P | F |
| spin | P | - | - | - | - | - | - | - | F |
| cfg_overwritten | P | P | P | P | P | P | F | P | P |

SPEC section 6 lists 16 level 1 mutants; `clearance_half` and `bounce_counted` existed, so 14
are new here (the brief says 13), plus `tick_restored`, `spin`, `cfg_overwritten`: 20 mutants.

## Collateral expected, and why
- `yellow_street_seconds`: yellow 3000 ms lengthens the cycle by 5400 ms (cycle-split). A
  press can then wait more than one plan cycle: seed 2 yes, seed 1 no (host model).
- `all_red_skipped_no_demand`, `no_all_red`: the cycle shortens by about 200 ms (cycle-split).
  `no_all_red` leaves a 1 ms all red (the loop steps once a millisecond). A walk started late
  in CROSS green could overlap MAIN green (control counts 400 ms of yellow and all red):
  not expected at seeds 1 and 2.
- `overlap_one_tick`: the 1 ms MAIN green is itself a MAIN green (min-green, MAIN split,
  MAIN to MAIN cycle) followed by CROSS green without a yellow (phase-order).
- `green_below_min`: MAIN 900 ms also misses the split. `split_swapped`: MAIN gets the cross
  time, so the cycle also grows.
- `lamp_yellow_off`: yellows dark, so the order reads green then off (phase-order).
- `tick_changed` (tick twice as long, never restored): every timed thing doubles.
- `startup_skipped`: every later edge is 2 s earlier; no check reads absolute cycle phase.
- `tick_restored` (reload changed for one loop millisecond after start-up, then put back):
  no lamp check can see it; only the watch.

## Same at both seeds, and which may differ
Same: every row except `yellow_street_seconds` (`sometimes=pedestrian`). Might differ by
press timing: `split_swapped`, `cycle_plus_500` pedestrian; `all_red_skipped_no_demand` and
`no_all_red` conflict-free (the late walk above).

## Reference margins on the image (from uv08's twin, limit and predicted worst)
start-up latency 500 ms: 0.5 ms (99.9 %); start-up flash 1000..2500: 1499 ms (50 % min side,
40 % max); start-up all red 300..800: 499.5..500 ms (66 %, 37 %, the smallest); yellow
300+/-15: 0.4 ms (97 %); all red 100+/-10: 0.4 ms (96 %); shortest green >= 1000: about
1500 ms (50 %); split +/-30: 1 ms (97 %); cycle +/-20: 3 ms (85 %); walk delay 1 cycle:
0.54..0.67 (33..46 %); walk +/-15: 0.4 ms (97 %); clearance +/-10: 0.6 ms (94 %).

## Wall time of the matrix
23 row labels at 2 seeds, plus the `-again` pair and the graded reference: 48 rows. About
115 s a row, 72 s for `tick_changed`, 18 s graded starter, 200..450 s for `spin`: 5400 s of
pod time, 45..55 minutes on two pods.
