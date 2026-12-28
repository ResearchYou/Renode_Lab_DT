# Level 2 hints, from orientation to the last detail

## Hint 1
(all checks) Keep level 1's tests green and write the two new pure functions first:
`SC_LEVEL=2 bash firmware/tests/run.sh`. The limiter's cases check bounds and the direction
of the change, not a gain; the stall predicate checks the unsigned difference.

## Hint 2
(`host-tests`, `peak-current`) `sc_limit_step` is one step of a ceiling for a positive limit
and a floor for a negative one: when the measured current is below the limit the bound may
rise, when above it must fall, and the result stays in 0..1000. Use the current's sign, not
its magnitude alone.

## Hint 3
(`host-tests`, `stall-trip`) In `sc_stalled` the two times come from two contexts and can be
out of order: an edge may be stamped a microsecond after the tick read the clock, so a plain
unsigned subtraction can be huge. Decide what a huge difference means before comparing it
with the stall time.

## Hint 4
(`run-completes`, `idle`) The current look and the trips belong on a timer thread that
blocks between ticks. Reading the command, the currents and the clock in a loop without
sleeping fails `idle` and stops the run at its budget.

## Hint 5
(`commutation`, `peak-current`, `stop`) The Hall callback still does commutation; keep the
low side at duty 0 and keep the pair right. A trip or a stop turns the bridge off, not just
duty 0, and a later command must start cleanly.

## Hint 6
(`peak-current`, `over-current-time`) A speed law that clips its duty at the top is not a
current limit: the current can pass the rated value and the peak long before the speed
settles. Look at the phase currents often enough to bound the duty from above and below,
and aim below the rated current so the line's own threshold has room.

## Hint 7
(`peak-current`, `over-current-time`, `speed-band`) If the duty bound moves too slowly the
current overshoots; if the look is too rare a step lasts too long above the rated current.
If you change how often the bound is updated, keep its step per second sensible, and keep
the speed law running too: the limit is not the control law.

## Hint 8
(`overshoot`, `speed-band`, `peak-current`) Anti-windup now has two ceilings besides the
duty's upper clamp: the current ceiling and the current floor. Hold the speed law's
integrator when the current bound is what limits it, just as at the duty clamp; otherwise
it winds up at the current limit and overshoots when the load drops.

## Hint 9
(`stall-trip`) A jam stops the Hall edges long before the speed falls to zero. In the tick,
compare the time since the last edge with a stall time, trip and latch; do not trip at a
start before the first edge has been seen, and clear the trip only on the next nonzero
command.

## Hint 10
(`hall-trip`, `restart`) An invalid Hall code (0 or 7) is a fault the moment the edge
handler reads it: switch the bridge off at once, latch the trip and stay off until a new
nonzero command. A stall check alone is far too slow, and a fault that only turns the pair
off without latching lets the next edge turn the bridge back on.

## Hint 11
(`restart`, `stop`, `speed-band`) A nonzero command after a trip must clear the latch, reset
the speed law and the current bounds and turn the bridge on within the start limit; the
bridge must have been off just before that command. Read `motor.log` around the `C jam`,
`C hall` and `C cmd` lines to see which one moved.