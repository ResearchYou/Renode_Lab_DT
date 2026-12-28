# Journal of Cristian Neagu

## Block 1 (~min 2)
Skimmed problem.md (not rereading, just the examples table) and the two TODO files. Host tests are free via `check`, so I'll do the pure functions first: sort by deadline, RTA loop, grid math. Scheduler after.
Feeling: confident 4/5, slightly annoyed by the tick/us conversion.

## Block 1, check 1 (~min 8)
Doing: pure functions done; check says all cases passed.
Result: green host tests.
Next: write sched_run: analyze tables until ok, START, then deadline-priority loop with abs-tick sleeps between releases.

## Block 1, run 1 (~min 15)
Doing: implemented sched.c (analysis loop + preemptive DM dispatch, sleep to next release tick).
Expect: analysis green; maybe timing edge cases around ticks.
Result: 18/18, all 9 checks green on both seeds, first try. Nice.
Feeling: great 5/5, got the leaderboard points before 3am.
BLOCK DONE

