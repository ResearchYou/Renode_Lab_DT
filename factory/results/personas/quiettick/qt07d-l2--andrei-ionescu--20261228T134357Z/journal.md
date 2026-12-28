# Journal of Andrei Ionescu

## Block 1, start (~min 2)
Read the starter first (app.c, meter_io.c, meter_pure.c, meter.h), then skimmed problem.md.
Level 1 already works; L2 wants tickless idle, stable IRQ cost on bursts, period change and
deferred answers. In STM32 terms this is just sleeping in WFI between events and one software
timer. I wrote meter_grid_change, the sorted defer queue, enabled CONFIG_TICKLESS_KERNEL=y,
and rewrote app.c around one hardware timer + msgq. Deferred due tick = arrival tick + t*2 + 1
so it never fires before t (tick edge rounding) and still lands within 1600 us. Period command
updates the grid at arrival tick and answers immediately. Expect host tests green; twin maybe
needs deadline tuning.

## Block 1, before check (~min 8)
Doing: running `check` on the pure functions first (free), then run-twin.
Expect: host tests pass, maybe a bug in grid_change edge cases.
Result: 38 of 38 cases right, all level 2 pure functions green on first try. Took ~25 min of
block time with typing (87 lines), so I'm stopping the block here before the first twin run.
Feeling: confidence 4/5, annoyance 1/5. The host tests are easy; the real question is tick
timing in the emulator.
Next: run-twin in block 2, read idle-cost/deferred-deadline/period-change.

## Block 2, before run 1 (~min 25)
Doing: first run-twin of the level 2 firmware (tickless + grid change + defer queue).
Expect: build passes, host tests pass; idle-cost should be well under 18k with tickless.
Deferred deadline might be off by a tick somewhere, and I want to see the report order.

## Block 2, after run 1 (~min 45)
Result: 29/29, 13/13 checks, 11/11 task checks, verdict pass on seed 1536304901.
idle=4169/s (limit 18000), defer early 0 us, late 287 us (limit 1600), grid late 78 us,
answer latency ~26 us, burst cost ~250/pulse. No hints used.
Feeling: confidence 5/5, satisfaction 5/5. The tickless + absolute-timer design just worked
first time; the +1 tick on deferred due was the key to never being early. Zephyr's tickless
timer API (K_TIMEOUT_ABS_TICKS) is actually cleaner than HAL tick math once you get it, though
Kconfig/devicetree is still less obvious than CubeMX for a bare-metal guy.
Next: done, writing feedback.

BLOCK DONE

