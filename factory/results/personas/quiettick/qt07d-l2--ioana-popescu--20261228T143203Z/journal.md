# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then re-read the sections about the new pure functions and the clock. The level 1 firmware is already here, so src/app.c and src/meter_pure.c are the parts I have to change. I don't know what "tickless" is exactly, but problem.md says the config option is CONFIG_TICKLESS_KERNEL=y and the report explains the rest. I'll start with the pure functions because `check` tests them without using a run.
Plan: meter_grid_change uses meter_grid_next to find the next old instant, then replaces origin with it and period with the new one. The defer queue is sorted by due, insert keeps arrival order for equal due, take checks q[0].due <= now. Also meter_parse_request currently rejects command 3, must allow it.

## Block 1, check (~min 20)
Did: filled in meter_grid_change, meter_defer_insert, meter_defer_take, allowed cmd 3 in parse, set CONFIG_TICKLESS_KERNEL=y in app.conf (source: problem.md "What you may change").
Result: check ran all 38 pure cases and every one is PASS. Good, the queue ordering with equal due kept arrival order as expected.
Feeling: confidence 3/5, less anxious about the host part. The app.c part (deferred timer, answering command 2, burst pulses) still looks harder. I used 26 typed lines so this block is done.
Next: change app.c to handle command 2 (grid change), command 3 (deferred with a timer), and check idle behaviour with a twin run.
BLOCK DONE

## Block 2, before run (~min 40)
Did: in app.c, added a second timer and semaphore for deferred answers. Command 3 computes due = now ticks + arg*2 + 1 (the +1 because the last byte can arrive inside a tick, so firing at the tick start might be early — source: problem.md "The facts of the clock"). Insert into deferq, answer when the timer fires with cmd 3. Command 2 calls meter_grid_change and answers immediately. Grid timer already sits on the next old instant so I left it alone. Command 1 answers at once. send_answer builds with current pulses and temperature. Also poll has 3 events now.
Expect: host tests still pass and the twin checks idle, period-change, pulse-cost, answer-deadline, deferred-deadline maybe some may fail (temperature/pulses timing).
Feeling: confidence 2/5, worried about whether the deferred timing window is wide enough and whether tickless really sleeps. Typing 40 lines this block will cost 32 min, okay still under 50.
Next: run-twin and read the report from build downward.

## Block 2, after run 1 (~min 53)
Result: run-twin passed everything! 38... no, 74 of 74 host cases right, and all 13 twin checks: build, requests, deadlines, deferred answer, pulses, temperature, grid, period change, idle and burst cost. 29 of 29 points, verdict pass. The twin was busy 3 minutes but the run itself took 7.4 s on the sim.
Feeling: confidence 5/5, honestly surprised it worked first try. The +1 tick for the deferred due and the absolute grid timer were the parts I was unsure about. Now I have plenty of time to understand it for the exam.
Next: done with the lab; write feedback.
BLOCK DONE