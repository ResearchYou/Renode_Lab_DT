# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem once. This is level 2: budgets, overrun reports, emergency table, miss reports. I copied the style from the starter. I filled in `sched_release_owed` (release ran if its normal time is on the mode grid) and `sched_window_push` (keep overruns inside the last window, trip at k). Next I want to run the host tests with `check` before touching the big scheduler, to be sure the pure functions are not broken.

Update: `check` passed all sample hosts. I then changed sched.c: each job sleeps to its normal grid, skips releases not owed by the emergency table, stops after budget steps and reports an overrun, pushes it into the window, and reports a miss when it finishes late. Command sets/clears emergency. I typed a lot in one block (over pace) but under the 50 limit. Expect: build and analysis okay, budget cut maybe; emergency command might be too rough. Running twin now.

Result: 19/34, 9/15 checks. Build, host tests, analysis, DM pre-emption, critical deadline, budget cut, overrun report, end all PASS. Failed release-once/latency/deadline/emergency/return/miss all because job 1 release 40 did 0 steps and release 61 ran 206 instead of being dropped. I see the bug: I read `mp` (emergency) BEFORE the `k_sleep`, so the decision used the mode from one release earlier, before the command! I need to read emergency after waking up.
Feeling: confidence 3/5, frustration 2/5. The pure tests and most checks passed on first try, of course I made a silly ordering mistake.
Next block: move the mode read after k_sleep, then run again.

## Block 2, run 2 (~min 33)
Doing: moved `mp = emergency ? ...` after k_sleep so I read the table mode when the release starts, not one period early.
Expect: release 40 and 61 follow the commands; should fix emergency/return/release-once/miss.
Result: emergency passed, now 22/34, only job 3 release 51 after command 0 still skipped. I think an overrun from just before command 0 pushes into the window after I cleared it in the ISR, so one old + one new overrun trips the window and goes back to emergency. I added `last_cmd_tick` and ignore overrun pushes older than the last command 0.
Result: mode-return fixed, but emergency broke in the other seed: job3 release 27 at 5.402 s was skipped, expected owed. I think job3 is the status job whose sleeping step makes it start late; I was looking at the table when the release *started* instead of when it was *due*. I added a small history of mode changes with timestamps and look up the mode at the release's due tick.
Result: ALL 15 checks passed, 34/34 points, both seeds! The due-time mode history fixed emergency, and release-once, latency, deadline, return and miss reports all went green together. I'm really relieved. The lab was hard but the errors were logical and the report messages were clear enough to find them.
Feeling: confidence 5/5, frustration 1/5.
Next: done, wait for feedback questions.

BLOCK DONE

BLOCK DONE