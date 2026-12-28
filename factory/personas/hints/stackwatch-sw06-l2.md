# StackWatch level 2: hints, from orientation to the last detail

## Hint 1
(all checks) Start from the solution you are given and fly seed 1. Note in `bench.log` which lives
fail which check, and what kind of death each had.

## Hint 2
(`record-content`) The job's id is no longer the worker's number. Remember, per worker, what
`sw_job_begin` was given; the current worker is `sw_job_current()`.

## Hint 3
(`overflow`) An overflow reaches the same fatal error hook with a reason of its own. It has no
useful pc or lr. Name the job of the worker whose thread is current, not the job that began last.

## Hint 4
(`supervision`) Someone has to notice a job that does not come back. The kernel has objects that
call you, in interrupt context, after a given time unless you stop them first.

## Hint 5
(`supervision`) One supervisor for all workers cannot tell whose time ran out. Pick a limit between
the longest healthy job (40 ms) and the 100 ms you have, with room on both sides. Stop it when the
job ends.

## Hint 6
(`supervision`) A job that hangs is dying: the pump first, then the record, then nothing. Think about
what else may write the store while you do.

## Hint 7
(`cut`) A record is written word by word. Which of your writes make a half-written record look like a
good one? Is anything outside the four slots, such as a "newest" note, moved before the record is
complete?

## Hint 8
(`silent-death`) No handler runs when a job dies with interrupts locked. Only something written
before the job ran can tell the next boot about it.

## Hint 9
(`silent-death`) Note in your own words of the store that a job has begun, and clear the note when it
ends. One note per worker: more than one job can be running.

## Hint 10
(`silent-death`) A note left over does not always mean a silent death: the job may have crashed and
left its own record. Keep in the note enough to tell whether a newer record came after the job began.
Name the silent death before you send the report, and before you forget the note.

## Hint 11
(`silent-death`) The silent record is an ordinary record of kind 5: the next number, the slot that
`sw_next_slot` gives, pc, lr, code and context 0. It holds the pump like any other.
