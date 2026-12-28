# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: skimmed problem.md and the starter. Level 1 code is mostly there; I need meter_grid_change, CONFIG_TICKLESS_KERNEL=y, and handle cmd 2 in app.c. Copying meter_grid_next into grid_change (source: problem.md "The new pure function").
Expect: host tests pass, then maybe period-change works, idle drops.
Feeling: confidence 4/5, frustration 1/5. Mostly gluing existing pieces, tired but fine.
Next: edit meter_pure.c, app.conf, app.c and run check.

## Block 1, run 1 (~min 15)
Doing: meter_grid_change sets origin to old next instant, period to new; cmd 2 converts ms to ticks (arg * 2), answers first, then retimes grid timer. app.conf tickless=y (source: problem.md "What is new").
Expect: host tests 23/23, twin maybe mostly green; worried about timer retime edge case.
Result: check 23/23, run-twin all 26/26, 12/12 checks PASS first try. Nice.
Feeling: confidence 5/5, frustration 1/5. Took ~15 min total, leaderboard points secured.
Next: done. BLOCK DONE