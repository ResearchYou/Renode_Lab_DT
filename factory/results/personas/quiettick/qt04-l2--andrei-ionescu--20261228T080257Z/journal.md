# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (app.c, meter_io.c, meter_pure.c, meter.h), then skimmed problem.md.
Level 1 code is already here; level 2 wants deeper sleep (CONFIG_TICKLESS_KERNEL=y in app.conf),
constant-cost pulse handling (ours already just atomic_add of the register read in the ISR, looks fine),
and handling command 2 to change the period grid.
Wrote meter_grid_change: new origin = next old grid instant, new period = period_ticks.
In app.c I put the frame arrival tick in the queued message so a period change uses the
right `now`; on command 2 call meter_grid_change and re-arm the grid timer.
Zephyr Kconfig is annoying, but this part is just one option. Let's test.

## Block 1, check (~min 4)
Ran host check: 23 of 23 pure tests pass, including the three grid_change examples.
Feeling: confidence 4/5. Next: run the twin to see idle/pulse/period checks.

## Block 1, run 1 (~min 6)
Ran the twin once. Everything passed: 26/26, 12/12 checks, build + pure + idle + pulse burst +
period change + deadlines all green.
Feeling: confidence 5/5, very satisfied. Annoyed it was this easy? No, happy to be done in one shot.
Notes for the organisers: the Kconfig constraint on app.conf is odd (only one option allowed, anything
else fails build. In industry we'd just use a normal prj.conf/Kconfig fragment). Zephyr tickless
behaviour is fine, but you have to know CONFIG_TICKLESS_KERNEL exists; an STM32 HAL person would not
know the name. The twin run took ~20 s wall including build, which is nice; the 2-4 minute warning
scared me. Reading the report order in problem.md was clear enough.
Next: done, writing feedback.
BLOCK DONE