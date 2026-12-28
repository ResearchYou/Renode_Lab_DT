# Journal of Ana Georgescu

## Block 1, min 0
Read problem.md and all given sources quickly. Straight DM + RTA + periodic grid; one scheduler loop that picks the highest-priority due unfinished release after each step should satisfy pre-emption and latency. Implementation does not sleep between steps of due work, only when the next grid tick is in the future.
Wrote sched_pure.c (selection sort by deadline, fixed-point RTA capped at deadline, grid helpers) and sched.c (poll tables until accepted, report analysis, cage_start, per-job due tracking, one step at a time by DM rank).
Next: native `check` to validate pure functions, then `run-twin`.
Feeling: confidence 4/5, frustration 1/5.

## Block 1, run 1 (~min 24)
Result: `check` passed all 7 native cases. `run-twin` passed 18/18, 9/9 checks on both seeds (43525234, 1066249824), CPU 13.8 s and 12.6 s, both runs reached END at 20.01 virtual s.
Feeling: confidence 5/5, frustration 1/5. Clean first-pass solve, no hints needed.
Mentor notes:
- The task is well specified; a participant who knows RM/RTA can go straight from the statement to the two files. The worked examples plus `check` make the pure functions quick to calibrate.
- Main traps for students: ordering by period instead of deadline; stopping RTA too late or returning a wrong verdict for a missing job; calling `cage_begin` again on every loop iteration instead of once per release; and sleeping between steps of a due release instead of only when no release is due.
- Realism: single-threaded cooperative scheduling matches the "at most one lower-priority step completes" allowance. `cage_step` occasionally sleeping for bus wait is plausible, though on real hardware one would expect an asynchronous/DMA or interrupt-driven path rather than blocking the scheduler thread. The starter's `cage_start()` absolute-tick trick is subtle but correct for Zephyr.
- `sched_release_owed` and `sched_window_push` remain level-2 stubs.

BLOCK DONE

