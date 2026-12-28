# Journal of Ana Georgescu

## Block 1 (~min 12), before run 1
Read the statement once, plus cage.c, main.c, sched.c/pure.c, the host test and renode note.
Starter is level-1 threads (one per job) and correct DM analysis. Level-2 gaps obvious:
- pure functions: owed = due on normal grid also on mode grid (`period*n % mode_period == 0`, 0
  means dropped); window keeps timestamps within `<= window` of now, both ends included.
- budget: stop a release after `budget_steps` cage_step() calls if the last returned MORE; DONE
  on the budget-th step is complete, not an overrun.
- overrun report immediately; feed cut time in us into the window; k hits -> emergency.
- mode changes from ISR: set mode + timestamp; release uses the mode in force at its due tick
  (not at its actual start) so releases already due keep the old table; command 0 clears window
  and returns to normal.
- miss report at completion only, if un-cut and completion tick > deadline tick.
- per-job thread skips releases not owed under the active grid period (sched_release_owed).
Host sample tests all pass. Running the twin to see the bench report.

Feeling: confidence 3/5 (real-time semantics fine, but tick resolution vs bench us limits is my
main suspicion; and emergency trigger/report timing is where a grader usually bites).

## Block 1, after run 1 (~min 35)
Result: twin passed 15/15, 34/34 points on both drawn seeds. Measures look sane: release0 idle
12 us, release latency 5-9 us, cut overshoot 0 steps, overrun report 1 us, miss report 1 us,
CPU ~11.6 s per 20 s run (well under 50 s).
What I changed: pure functions implemented; sched.c has per-job threads as before, cuts at
exactly budget_steps on the last MORE, reports cage_overrun immediately, pushes cut time (ticks
-> us) into the window, flips to emergency on k-in-window or command 1, uses the mode active at
the release's due tick (mode log under irq_lock) so already-due releases keep the old table,
skips releases not on the emergency grid (or dropped), clears window + returns on command 0, and
reports miss once at completion when un-cut and late.
Mentor notes / realism: the budget is accounted in whole steps, so a step that blocks in the
middle is not pre-empted/cut until it returns; that matches "execution budget in steps", but on
real hardware you would arm a hardware timer/deadline for a stuck or blocking step. The
`TOKEN_SPIN` path in cage.c never returns from `cage_step`, so a step stuck spinning could only
be cut by pre-emption/timer, not by a call-counting loop in the job thread; it did not bite in
these two seeds. Students will struggle most with: exact budget boundary (DONE on budget-th
step is not a cut), applying mode changes on the release grid without moving index n, and
reporting misses only for un-cut completions. No hints used.
BLOCK DONE

