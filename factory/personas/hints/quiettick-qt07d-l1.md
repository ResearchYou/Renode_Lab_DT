# Hint ladder: QuietTick, level 1

11 hints, from gentle to specific, as in the scenario's `docs/hints-l1.md` (unchanged since qt04; image qt07d-l1). Each names the check it helps with.

## Hint 1
(all checks) Read the log before the code. A run of your firmware writes `peer.log`; find a `REQ`, an `ANS`, a `TEMPRD` and a `PRD` line and say which of your lines of code caused each.

## Hint 2
(`host-tests`) Do the pure functions first, on the host. All later answers are built from them, and `tests/run.sh` tells you in a second what is wrong.

## Hint 3
(`idle-cost`) Write down every source of work: what can happen, who notices it, and what has to be done. There are three: a line, a serial byte and the clock. None of them needs you to look.

## Hint 4
(`idle-cost`) A loop that sleeps a millisecond and looks is still a loop that looks. The kernel has objects a thread can block on until somebody gives it something; an interrupt may give.

## Hint 5
(`answer-deadline`) The byte callback runs in an interrupt. Collect the frame there, and hand a complete one to a thread through something that remembers it if the thread is not yet waiting.

## Hint 6
(`answers`) A frame starts with `7E`. Bytes before it are not part of it, and nothing may be sent before the seventh byte has arrived and the check value agrees.

## Hint 7
(`pulse-count`) The register is a count, not a flag: add what you read. Two edges can lie a few microseconds apart or at one instant, and a pulse can arrive while you are answering.

## Hint 8
(`temp-grid`) The grid is `t0 + n * period`, not "a period after the last read". Every sleep that counts from now adds what has passed since the instant it should have counted from.

## Hint 9
(`temp-grid`) The kernel can wake you at an absolute time in ticks. Compute the next instant with your pure function each time, from the current time, and ask for exactly that.

## Hint 10
(`temp-grid`, `temp-value`) Read the sensor at a grid instant and nowhere else. Keep the value; the answer uses the one you kept.

## Hint 11
(`idle-cost`, `answer-deadline`) One thread is enough. It has to wait for two things at once, a grid instant and a complete frame: the kernel can block on several objects together.
