# Journal of Ioana Popescu

## Block 1, start (~min 0)
Doing: read problem.md top to bottom. Level 2 needs tickless sleep, cheap pulse interrupt, and period change. I enabled CONFIG_TICKLESS_KERNEL=y in app.conf and implemented meter_grid_change by taking meter_grid_next(now) as the new origin (source: problem.md table + comments in meter.h). In app.c, when command 2 arrives I call meter_grid_change with arg * METER_TICKS_PER_MS and restart the grid timer at the new origin (source: meter.h METER_TICKS_PER_MS, problem.md "Period change").
Expect: host tests pass and level 2 checks go green.
Result: check passed 23 of 23.
Feeling: confidence 3/5, nervous about idle/pulse numbers in the twin.
Next: run the twin.

## Block 1, run 1 (~min 12)
Doing: ran the twin.
Result: all 12 checks passed, 26 of 26 points on the first run.
Feeling: confidence 5/5, relieved, it worked straight away.
Next: none, done.

BLOCK DONE