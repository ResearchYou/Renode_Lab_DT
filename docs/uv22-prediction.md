# uv22: prediction, written before the image is built

**What the kit changes.** The image moves from labkit 1.9.0 to 1.12.0. A run that ends at the
processor budget or at the busy limit today is judged differently:

| row | level | uv21 (1.9.0) | uv22 (1.12.0) |
|---|---|---|---|
| `spin` | 1, 2, 3 | busy limit, `run-completes` fails | the same; the busy share is logged with `slice_busy` |
| `poll_yield` | 1, 2, 3 | budget, no mark reached before half of the plan, `run-completes` fails | the same |
| `jump_to_nowhere` | 1, 2, 3 | stops at the abort, `run-completes` fails | the same |
| `reference`, every other row | 1, 2, 3 | judged from the logs | the same |
| all void budget stops (a loaded grading machine) | 1, 2, 3 | void | void; the slice costs and shares are kept in `results.run` (`renode_slice_cpu_<name>`, `renode_open_cpu_<name>`, `renode_slice_busy_<name>`) |

A stop at the busy limit still fails `run-completes` at 60 % of the virtual time at a look. A stop
at the budget with a controller awake above half in every finished slice from some slice on, those
slices and the open stretch together at least half the budget, now fails `run-completes` instead
of voiding; the same holds when from some slice on every slice costs more than five times the
dearest before it (a loop of resets). A budget stop with no mark and less than half of the plan
still fails.

**Two new rows, at every level.** The reference, made to stop sleeping just after half of its plan:
`loop_late` polls the clock from 32.0, 34.5 and 48.0 s of the 60, 65 and 90 s runs; `reset_loop_late`
asks for a reset (`SCB->AIRCR`) without end from the same moment, with the time in `__noinit` RAM so
that it outlives each reset. Both are predicted `always=run-completes` at both seeds, `loop_late` by
the awake shares of 1.12.0, `reset_loop_late` by the dear stretch of 1.11.0. Neither is a host mutant.

*Why not at two thirds, as in the other scenarios.* Both rules want the stretch after the loop began to
cost half of the budget, and this budget is 1.5 times the dearest reference, not three times. At level 1
the reference may cost 167 s, so 40 s of it cost up to 111 s and leave 119 of 230 s, with the half-awake
slice before the loop counted as asleep less than the 115 s the rule wants. At 32 s (two thirds of the
sixth slice awake) 30 s cost at most 84 s and leave 146 s. Six awake seconds cost 74 to 88 s (`spin`,
uv19 and uv20), so the budget ends the run at about 45 of 60 s, before the loop could finish it.

**The grader asks the kit first.** In `uv21` every budget stop with a mark behind it was void before the
kit was asked. Now a budget stop fails when the kit names the firmware, and is void otherwise.

**The reset macro.** Every controller's `LoadELF` is followed by
`macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`. A reset
keeps the RAM and restarts from flash, as the board does. It changes no reference log: the
reference never asks for a reset, so the reference's trusted logs stay those of `uv21` to the
byte.
