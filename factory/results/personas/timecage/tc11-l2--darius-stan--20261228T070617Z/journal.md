# Journal

## Block 1, start (~min 0)
Skimmed problem.md. Looks like an OS scheduler with 4 jobs, budgets, emergency table, misses. The starter sched.c has one thread per job which is level 1. Two pure functions are TODO. Let me do those first (looks like easy points, like Codeforces subtasks), then submit to see verdict.
Did the two TODO pure functions: owed = release time on emergency grid (period*n % mode_period == 0, dropped=0 false); window keeps timestamps no older than window and counts. `check`: all 10 PASS, so host-tests green. Now submit the starter sched.c to see the full verdict.
Result: 12/34, 7/15 checks. Pure funcs and analysis green. Everything level-2 red: overrun cut/report, emergency table, miss report, and even deadline because one thread per job doesn't preempt when a job sleeps/overruns. Build+analysis+release-once pass, so the starter is like a baseline.
Feeling: confidence 3/5, frustration 2/5. Cool sim, lots of red but at least the pure functions gave points fast.
Next: need real scheduling in sched.c: probably one scheduler context/time-sliced steps with priority preemption, budget cut, mode handling. That looks bigger than a tweak.

## Block 2, start (~min 20)
Took hints 1-3 (3 hints used): mostly read failing check and count steps. Read cage.c: there is a TOKEN_SPIN that never returns, so a job can hang inside cage_step; need a watchdog to abort/report. Plan: keep one thread per job (DM priorities), self-cut when steps reach budget and not DONE, watchdog thread at higher priority for spins, miss report after DONE, window/mode in sched_on_command. Started adding state, window, cut() helper (source: cage.c TOKEN_SPIN, problem.md budget/mode rules). Typing 16 lines this block; no run yet, job body still old so waiting for next block to finish before submitting.
Feeling: confidence 2/5, frustration 3/5. Lots of moving parts, wish I could just submit and see.

## Block 3, start (~min 40)
Rewrote job(): reads mode before each release, skips releases not owed under emergency (sched_release_owed), counts steps, self-cuts at budget if not DONE, reports miss after DONE if past deadline. Wrote sched_on_command: command 0 normal and clears window, command 1 emergency (source: problem.md "Emergency table"/"Return"). Still need watchdog thread for TOKEN_SPIN and sched_run priority/watchdog creation; not running until those exist.
Feeling: confidence 2/5, frustration 2/5. This is the most code I've written in C ever.

## Block 4, start (~min 68)
Added watchdog (highest priority, tick wake, runtime-stats limit budget*step_us+250us, abort/report/recreate) and prio[] + watchdog creation in sched_run. Submit now.
Expect: maybe compile errors from runtime stats API; if builds, budget-cut/overrun/mode/miss should improve.
Result: 29/34, 13/15 checks! Six fixed: deadline, priority, critical-deadline, budget-cut, overrun-report, mode-return. Two left:
- mode-change: release 32 job2 ran 176 steps although table at its due time drops it. I think it's because I read mode_req when the thread starts, but if the thread was delayed past a command0, I use the newer normal mode instead of the mode at due time. Need remember mode changes with timestamps.
- miss-report: reported missed on release 1 although not late (at 0.033s). Probably tick rounding at the deadline boundary; use +1 tick margin (actual late release sleeps way past).
Feeling: confidence 4/5, frustration 1/5. So close, 29/34, cool sim.
Next: add mode change log / mode_at(due) and loosen miss comparison by one tick.

## Block 5, start (~min 93)
Added mode change log (mlog + log_mode + mode_at(due_us)), log command/trigger changes, and check owed using mode_at(due) instead of current mode_req. Also miss check now in ticks with +1 tick margin.
Expect: mode-change and miss-report go green; maybe some regressions if boundary mode_at off.
Result: 34/34, 15/15 checks, PASS! Both fixed, no regressions. mode_at(due) fixed the emergency table; +1 tick fixed the false miss. Done, team gets full points.
Feeling: confidence 5/5, frustration 0/5. Pretty fun actually, though the C was scary at first.
BLOCK DONE