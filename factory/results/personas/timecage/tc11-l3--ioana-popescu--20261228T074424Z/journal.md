# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once top to bottom and skimmed starter sched.c/sched_pure.c.
The starter counts steps for the budget, so a stuck step that never returns cannot be counted out.
The problem mentions runtime statistics can be read from a thread but not from an interrupt, and threads must be created from a thread. My guess: add a monitor thread that wakes each tick, checks the job's thread runtime stats, and aborts/recreates the job when it passes its budget in ticks.
Feeling: confidence 2/5, a bit anxious because I never used k_thread_runtime_stats_get or volatile; hope it compiles.
Next: modify sched.c and run the twin.

## Block 1, run 1 (~min 39)
Doing: added a monitor thread at priority 0 that wakes every tick, reads each job thread's runtime stats from thread context, and when a release has used its budget in microseconds it aborts the job thread, reports the overrun, and recreates the thread at the next release. Jobs record their baseline runtime cycles before cage_begin (source: problem.md "The band, in ticks" and kernel warning about runtime stats/thread creation).
Expect: stuck releases get cut inside the band, maybe compile errors with k_thread_runtime_stats_get.
Result: build passed first try! All 16 checks passed, 38/38 points, both seeds. I was surprised — I kept checking the report because I expected at least one red check.
Feeling: confidence 5/5, relief 4/5. Grateful the warning in the statement told me to read stats from a thread.
Next: none, the lab passed.
BLOCK DONE

