# Journal of Darius Stan

## Block 1, start (~min 0)
Read problem.md mostly the examples and the checks table (source: problem.md). First time seeing C firmware, files look weird with .h and stuff. The pure functions are like easy Python functions, order by deadline, loop the response-time formula. Did sched_pure.c with selection sort and the ceil formula.
## Block 1, check (~min 27)
Result: check passed all 7 sample tests.
Feeling: confidence 4/5, frustration 1/5. Pure part was easy, sorting + loop. The scheduler with ticks and the hardware I still don't get yet.
Next: write sched_run in sched.c, table analysis loop, then start grid and run jobs by priority. Only 13 typed lines left this block, so wait.
BLOCK DONE

## Block 2, before run (~min 65)
Doing: wrote sched_run: loop over cage_table_next, build us arrays, DM order + response times, report analysis, stop at ok. Then cage_start, loop poll ticks k_uptime_ticks(), announce release when due, run highest priority active job one step, sleep to next release. Had to squeeze lines to fit the 40-line allowance (38).
Expect: analysis green, maybe release-once/priority green; I guessed the tick API name.
Feeling: confidence 2/5, frustration 2/5. Hardware/tick stuff is confusing, I'm guessing function names.
Next: run-twin to see compiler verdict.

## Block 2, after run 1 (~min 38)
Result: 16/18 on first submit. Build, host tests, analysis, release-once, deadline, priority all green. Only release-latency red: processor idle 849-910 us while a release due. My k_sleep(K_TICKS(d)) slept too long.
Feeling: confidence 4/5, frustration 1/5. Like Codeforces, one WA, easy fix.
## Block 2, after run 2 (~min 41)
Doing: changed wait to sleep only d-2 ticks, then spin-poll the last ticks.
Result: 18/18, verdict pass, all checks green.
Feeling: confidence 5/5, frustration 0/5. Cool sim tho, C was less scary than expected.
Next: done.
BLOCK DONE

