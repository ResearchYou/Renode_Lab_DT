# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem. Same oven thing as level 2, new thing is "stuck job": a step that never returns. The code already has work() counting steps to the budget, but if cage_step loops forever inside, the counter never gets to run. Need some kind of timeout/cut from outside. Never touched Zephyr threads/timers before, will try the obvious submit first to see the verdict.

## Block 1, run 1 result (~min 4)
Result: 7/38 points, only build/pure/analysis/run-completes green. Every stuck release hangs its job thread forever; the step-counter work() never runs because cage_step loops inside.
Plan: high-priority monitor thread wakes every tick, reads worker thread runtime stats (from thread, not ISR, like the problem warns), and when budget is used aborts the worker, reports the overrun, and recreates it at the next release. Monitor is the only budget cutter.
Expect: stuck releases get cut, later checks recover. Feeling: confidence 1/5 before run, this C thread stuff is new. Next: run-twin.

## Block 1, run 2 (~min 40)
Result: all 16 checks green, 38/38, verdict pass. The monitor thread + runtime stats + abort/recreate did it first try (no compiler errors somehow). CPU ~15s each, under the 80s limit.
Feeling: confidence 5/5, relieved, the kernel warnings made sense once I put the stats read and thread create in the monitor thread instead of the ISR. Done.
BLOCK DONE