# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, renode/README.md, meter.h, meter_pure.c, app.c, meter_io.c and tests.
The statement uses abbreviations that are not all explained: BWIN/WIN appear only as log marks, and CRC8 is used from level 1 (the given code already implements it). I will not guess about those; the level 1 code is given and says it is correct.
Maths I wrote down:
- tick = 500 us = 0.5 ms; METER_TICKS_PER_MS = 2.
- period change: next old instant is origin + (floor((now-origin)/period)+1)*period; new origin = that, new period = arg * 2.
- deferred: last byte at tr; need first answer byte in [tr+t, tr+t+1600 us]. k_uptime_ticks() only gives the tick containing tr, so if T is the tick read when the frame completes, timeout tick T + 2*t + 1 is never early and is at most 500 us late (before processing time).
- tickless kernel should be CONFIG_TICKLESS_KERNEL=y; then idle sleeps until timer/event.
Plan: implement meter_grid_change, meter_defer_insert, meter_defer_take, allow cmd 3 in parse; then change app.c for timestamped frames, deferred queue timer, period update and tickless config. Start with pure functions and check them.

## Block 1, end (~min 20)
Did: wrote meter_grid_change (new origin = meter_grid_next(g, now), new period), meter_defer_insert (insert after entries with due <= new due so equal due keeps arrival order; full returns n), meter_defer_take (checks empty and q[0].due <= now, shifts left), allowed command 3 in meter_parse_request, and set CONFIG_TICKLESS_KERNEL=y in app.conf.
Typing-left said 26 lines of 60 after these edits, so I stopped before rewriting app.c to avoid the block allowance.
Ran `check` for the host pure tests; it took longer than 120 s and moved to the background, so I have not seen its result yet.
Feeling: confidence 3/5 that the pure functions match the examples; frustration 2/5 that app.c changes are still ahead and the check is slow.
Next: read check result, then edit app.c in the next block.
BLOCK DONE

## After Block 1 (result of check-01)
The background check finished: 38 of 38 cases right, including all three meter_grid_change examples, the defer command parse, and all defer_insert/defer_take examples. Good; the pure functions are done. Still need app.c.

## Block 2, start (~min 20)
Plan for app.c:
- store arrival tick with each complete frame in the message queue.
- command 3: do not answer at once; insert due = arrival_tick + 2*t + 1 into defer queue, arm defer timer for earliest due. When timer wakes, answer every entry with due <= now with command 3 and its nonce, using current pulses and last temperature.
- command 2: answer immediately with cmd 2, then meter_grid_change(&grid, arrival_tick, arg*2), grid_at = grid.origin, restart grid timer at grid_at.
- one semaphore for both timers; on wake check now >= grid_at and drain due deferred entries.
- no periodic tick; thread blocks in k_poll(K_FOREVER).
Expect: host check still 38/38, twin level2 should improve idle/pulse? pulse unchanged. Hope period/deferred pass; might need tune timer latency.
Typing budget: rewrite only necessary parts of app.c and check typing-left before run.

## Block 2, run 1 (~min 33)
Doing: edited app.c as planned. Frames now carry arrival tick; cmd 3 inserts due = t_arrival + 2*t + 1 ticks and arms defer_timer; wake drains due entries (answer cmd 3 with nonce) and re-arms for next; cmd 2 answers then calls meter_grid_change with arrival tick and restarts grid_timer at grid.origin; both timers share grid_due semaphore.
typing-left says 50 of 60 allowed lines, costing 33.3 min this block.
Expect: check still passes; twin should build with tickless config and run. I am unsure whether deferred timing is accepted by check (allowed range is only 1600 us after t and our tick rounding adds up to 500 us before processing).

Result: run-twin passed 29/29, checks 13/13, verdict=pass. Pure functions 74/74. Simulation ran 30.01 s. All level-2 checks passed on this seed: idle, burst, period change, deferred window, answer deadline, temperature grid, pulses.
Feeling: confidence 5/5, relief 5/5. The tick arithmetic T + 2*t + 1 worked on this run; I was worried the extra tick might make it late. The report only shows one seed (948872604), so there could still be edge seeds, but I cannot see them.
Next: write feedback.json as requested.
BLOCK DONE

