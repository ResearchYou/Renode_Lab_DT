# Level 1 hints, from orientation to the last detail

## Hint 1
(all checks) Write the pure functions first and run `bash firmware/tests/run.sh` until every
case passes: a red host suite ends the evaluation before the simulation flies. Read the
worked examples in the statement and check them one by one.

## Hint 2
(`host-tests`) For `sc_commutate`, write the six forward codes down as a table of (high, low)
pairs with the worked example as the anchor; reverse swaps the two phases. Codes 0 and 7
return false. For `sc_rpm`, use the time between Hall edges (12 edges a turn), not the
number of edges seen in a fixed window.

## Hint 3
(`host-tests`) `sc_pi_step` must keep the returned duty within 0..1000, leave `integ`
unchanged when `hold` is true, and let it grow on a positive error when `hold` is false. The
gains are yours; bounds, signs and the hold flag are what the host cases judge.

## Hint 4
(`run-completes`, `idle`) Your application must sleep, not spin: wait for the next tick or
event in a blocking call. A loop that reads the command or the clock again and again keeps
the processor fully loaded and fails `idle`.

## Hint 5
(`commutation`) Commutate at the Hall edge: either drive the bridge in the callback itself or
wake a thread to do it. Do not wait for a periodic tick to notice an edge. The driven pair
must be the code's for the current direction and the low side must have duty 0.

## Hint 6
(`no-start`) Keep the bridge off until the first nonzero command arrives. On a new command
or a direction change, reset the speed law's state, let the first duty start from rest and
leave the bridge off while the command is 0.

## Hint 7
(`speed-band`, `commutation`) Read the command and run the speed law on a steady period of
about a millisecond, and drive the bridge from the same state the Hall callback uses; a
write from the tick and an edge arriving together must not leave an old pattern on the
bridge. A stale edge period or a duty that stays where it was shows first as a speed error.

## Hint 8
(`overshoot`, `speed-band`) A raised command overshoots when the integrator keeps growing
while the duty is already at its maximum. Hold the integral while the output is clamped and
release it when the error changes sign; check what happens at a start from rest and at a
direction change.

## Hint 9
(`stop`) On command 0 switch the bridge off at once and keep it off; do not just command
duty 0 to a law that still runs. The bridge must have been driving just before the stop, so
make sure a running stretch really has the bridge on.

## Hint 10
(`commutation`, `speed-band`, `overshoot`) Read `motor.log` around the first failing check's
time: the `C cmd` line, the `B` lines that follow it and the `S` lines of the next second
show whether the pair, the duty or the law is wrong. Fix that one thing and run again.