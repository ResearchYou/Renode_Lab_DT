# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully and the level 1 firmware. Things I note:
- Level 2 asks for new `meter_grid_change` pure function, tickless idle, cheap pulse bursts, period change.
- Words I am not sure about: "tickless kernel" (only option app.conf allows: CONFIG_TICKLESS_KERNEL=y), "burst" (a group of pulses close together? not formally defined), "quiet windows" (probably the stretches outside bursts and requests), "pulse-cost", "idle-cost" (understood as measured instructions/s), "instruction budget".
- The period command: cmd 2, `arg` is new period in ms; ticks = ms * METER_TICKS_PER_MS (2).
- Math for grid change: let next = meter_grid_next(old grid, now). Then new origin = next, new period = period_ticks. Check table: (3,2000), now=5000 -> 3+((4997/2000)+1)*2000 = 3+3*2000 = 6003 OK; now=2002 -> 3+((1999/2000)+1)*2000 = 2003 OK; (10,1600), now=10 -> 10+((0/1600)+1)*1600 = 1610 OK. In code: `int64_t next = meter_grid_next(g, now); g->origin = next; g->period = period_ticks;`
- For idle, prj.conf has CONFIG_TICKLESS_KERNEL=n; I can set =y in app.conf. The statement says ticking kernel ~306000/s, tick off ~2300/s, limit 18000/s, so tickless seems necessary.
- For pulse burst, existing on_pulse only does atomic_add(&pulses, meter_pulses_take()), constant work, looks like what they want (~80 instr).
- For period change in app.c answer(): if rq.cmd == METER_CMD_PERIOD, call meter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS), and restart grid_timer to meter_grid_next(&grid, now) so old next instant still happens. Need grid visible to answer() (make it static file-scope or pass it).
Feeling: confidence 3/5, curiosity/worry about undefined terms 3/5. The math part is clear; C plumbing in app.c is scarier.

Plan: implement meter_grid_change, set tickless in app.conf, wire period change in app.c. Then `check`.

## Block 1, check (~min 5)
Did: implemented meter_grid_change as above, added CONFIG_TICKLESS_KERNEL=y to app.conf, made `grid` static in app.c, in answer() on METER_CMD_PERIOD called meter_grid_change(&grid, k_uptime_ticks(), rq.arg*METER_TICKS_PER_MS) and restarted grid_timer at meter_grid_next(&grid, now), and initialized grid.period before meter_start.
Check: 23 of 23 host cases pass (all level 1 + the 3 grid_change table rows). Good.
Next: run-twin to see idle-cost, pulse-cost, period-change, answer-deadline.
Expect: pure function green, tickless lowers idle; maybe issues with period timing during burst or answer latency.

## Block 1, run 1 (~min 10)
Ran: run-twin (seed 1569966655).
Result: PASS everything, 26/26 points, 12/12 checks. Host pure cases 53/53.
Report numbers: idle 3977.4 instr/s (limit 18000), busiest 16568, pulse edge cost 226.2 (limit 5000), answer latency 26.0 us, grid early 0 us, grid late 79 us.
Feeling: confidence 5/5, relief 4/5. I am surprised it passed at the first try; busiest 16568 is close to 18000, so on another seed it might be tighter, but the report says passed with this seed.
Note for the study: problem.md uses undefined/ambiguous terms ("burst", "quiet windows", "pulse-cost", "idle-cost", tickless kernel); I guessed what bursts and quiet windows meant and the guess worked, but the statement could define them. "Nine tenths of a burst's pulses are read during it" is also unclear phrasing (read by whom? during what window?).
Next: session passed; write feedback.json.
BLOCK DONE