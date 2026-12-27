# Hint ladder: TimeCage, level 3

10 hints, from gentle to specific, as in the scenario's `docs/hints-l3.md` (tc11). Each names the check it helps with.

## Hint 1
(all checks) Read `stuck-cut` first, then `budget-cut`. In `oven.log` a `SPIN` line is a step that never returns.

## Hint 2
(`stuck-cut`) The job cannot check its own budget inside a step that never returns. Something of a higher priority than every job has to watch it.

## Hint 3
(`stuck-cut`) Count processor time, not the time since the release: a pre-empted job is not using its budget, and a job that sleeps on the bus is not either. The kernel can account the time each thread has run.

## Hint 4
(`budget-cut`) The accounting is in cycles and includes more than your steps: interrupts and switches are charged too. Where must the limit lie so that no release that behaves is cut and a stuck one is cut within three ticks? Read the band again.

## Hint 5
(`budget-cut`, all checks) The lab's kernel stops you if the statistics are read in an interrupt handler. Who else can run every tick above all the jobs? A cooperative thread cannot be pre-empted by any job.

## Hint 6
(`stuck-cut`) Measure from the start of each release, and stop watching a release the moment it completes.

## Hint 7
(`release-once`) A thread that was aborted is gone. Create it again, from a thread and not from a handler, and only after the abort. From a handler the lab's kernel stops you: `TIMECAGE: thread created in an interrupt handler, which the kernel does not allow; create it from a thread. Stopped.`

## Hint 8
(`release-once`, `release-latency`) The new thread has to know which release comes next: not the cut one and not the one after next. The grid origin does not change.

## Hint 9
(`overrun-report`, `mode-change`) A cut by the watcher is an overrun like any other: it is reported once and it goes into the window.

## Hint 10
(`deadline`, `critical-deadline`) Every job can get stuck except the critical one: whatever watches must watch every job.
