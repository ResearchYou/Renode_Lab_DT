# Hint ladder: GridSync

Level 1 is hints 1 to 7, level 2 is 8 to 14. Each goes further than the one before it in its topic.

## Hint 1: where to start (level 1)
Nothing runs until `ptp_parse` is right, so begin there and use `tests/run.sh`; it needs a second. Write two small helpers, one that
reads a big-endian number of n bytes and one that reads a time. Every field is then one line.

## Hint 2: the correction field
It is signed and counts 1/65536 ns. Read 8 bytes into a `uint64_t`, convert to `int64_t`, then divide by 65536. Read as whole
nanoseconds, a correction of 100 us becomes 6.5 s.

## Hint 3: the formula
The offset is in `ms` (master to node, nanoseconds) with a plus and in `sm` (node to master, nanoseconds) with a minus; the cable is in both with a plus. So one
combination of the two has no cable in it. If your clocks settle 6 to 20 us away from the truth, that combination is missing.

## Hint 4: what an exchange must remember
Which Sync is open (its sequence id, t2, its correction), whether its Follow_Up came, which request is open (its id and t3),
and whether its answer came. A sample exists when both halves are there, and it is handed out once. A new Sync throws away what
was half finished: that is all that a lost message needs.

## Hint 5: a servo that never arrives
If the offset settles at some microseconds instead of zero, the controller has no memory. With a proportional part alone, a crystal
error of 30 ppm needs a standing offset to produce the 30 ppm. Add a sum over the offsets; it ends up being the crystal's error.

## Hint 6: gains
Think in seconds. With a proportional gain of Kp per second the error shrinks with a time constant of 1/Kp. An integral gain
of about Kp*Kp/4 per second squared is the fastest that does not swing. There are eight offsets in a second, so each
adds an eighth of the integral gain. Kp between 1.5 and 3 works; at 1 the clock is right too late.

## Hint 7: an honest flag
One small offset proves little: during the first swing the offset also passes through zero. Ask for several small ones in a row before you say
`LOCKED`. Take it back on a large one, with a limit below 1 us (the check holds the true clock error, your clock minus the master's, below 1 us), because the offset is noisy and comes after the fact. Between the two
limits, keep what you said.

## Hint 8: which function first (level 2)
`masters_best` returning false means that no message is used and no request is sent. Do the three functions of `bmca.c` first; the node then
works as in level 1, with an error of the size of the cable's asymmetry.

## Hint 9: comparing grandmasters
Compare field by field and return at the first difference. Adding fields up, or comparing the struct with `memcmp`, goes wrong: the
variance is a number of two bytes, and the struct has it in the byte order of the processor. The identity is bytes, so `memcmp` is right
for that one.

## Hint 10: forgetting a master
Keep a small table: `source`, the grandmaster's fields, and the time of the last Announce. A master's entry is updated, not
added again. An entry is alive for a time between 1.0 s (one Announce lost) and 2.5 s (the limit); leave room on both sides. More
than two masters are on air at once at times.

## Hint 11: the sign of the asymmetry
By its definition the way from the master takes `delay + asymmetry`. So `ms` (master to node, nanoseconds) = delay + asymmetry + offset and
`sm` (node to master, nanoseconds) = delay - asymmetry - offset. Leave the asymmetry out and the clock is off by it, 1.5 to 4 us; with the wrong sign it is off by twice as much.

## Hint 12: what waiting does
Waiting only ever makes `ms` (master to node, nanoseconds) or `sm` (node to master, nanoseconds) larger. The smallest delay of the last few exchanges is therefore the true one, and an average
is always wrong. Two of eight messages wait: how many of five offsets can be wrong at most, and which of the five, sorted, is surely right?

## Hint 13: it swings since the filter is in
A median of five answers two samples late, a quarter of a second. A servo that was quick at level 1 now overshoots, and you see it best
after 65 s, when it has to remove the error of the holdover. Use a softer servo: about two thirds of the proportional gain and half of the integral gain.

## Hint 14: twenty seconds alone
The rate you set last is the integral plus the answer to the last offset, and that offset was mostly noise. Hold the integral
alone. `quality_lost` must also forget the row of good offsets, or the first one after the return says `LOCKED` too early.
