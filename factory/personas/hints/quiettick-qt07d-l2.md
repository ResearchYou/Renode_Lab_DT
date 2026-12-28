# Level 2 hints, from orientation to the last detail

## Hint 1
(all checks) Start from the log of your level 1 solution on a level 2 run and read the report in
the order the statement gives. What fails is what is new. A burst is the group of pulses between
`BWIN` lines, a quiet window the interval between `WIN` lines, and with the tickless kernel off
the processor wakes on every 500 us tick.

## Hint 2
(`idle-cost`) A sleeping thread does not make a sleeping processor. Ask what still wakes it when
nothing of yours is due: the kernel wakes on every tick unless it is told not to, and you own one
configuration line. With the tick off, every periodic wake-up you added yourself is now the
largest item; count them.

## Hint 3
(`host-tests`, `period-change`) Write `meter_grid_change` first and test it on the host. It moves
the origin to an instant of the old grid, not to "now". The read that was already due on the old
grid must still happen: whatever waits for it has to be told the new instant and nothing may still
wait for an old one. The command is a request like the others: answer it, and answer in time. If
it arrives just after a grid instant, the next one of the old grid is almost a full period away.
The period in the frame is in milliseconds; your grid is in ticks, and there are two ticks a
millisecond.

## Hint 4
(`pulse-cost`) Look at what one pulse makes your firmware do, in instructions. Work that grows
with the number of pulses seen so far belongs nowhere in it.

## Hint 5
(`deferred-deadline`, `host-tests`) Command 3 is not answered at once; what does the request
carry? Write the two queue functions of the statement first and run the host tests: the pending
answers must be kept in a small queue sorted by due tick.

## Hint 6
(`deferred-deadline`) `t` starts at the last byte of the request, not at its first byte or at
the moment you began waiting. Ticks are 500 us and the kernel counts in ticks.

## Hint 7
(`deferred-deadline`) One tick of pad is not enough: which tick is the command parsed in? If
`t` is in milliseconds there are two ticks a millisecond; count the ticks from the tick the
command is parsed in, add `t` in ticks, and add two ticks of pad. A due tick of
`parse tick + 2 * t + 2` never answers before `t` and lands about 0.8 ms after it.

## Hint 8
(`deferred-deadline`) Arm the one-shot timer for the earliest of the grid instant and the
earliest pending due, not for the grid instant alone.

## Hint 9
(`deferred-deadline`) When the timer wakes, answer only the entries whose due tick is not later
than now, then re-arm for the next earliest of the grid instant and the next pending due.

## Hint 10
(`idle-cost`, `deferred-deadline`) Do not sleep in a loop while an answer is pending and do not
answer before the due instant. Two command-3 requests may be pending at once; leave room for
both and answer each in its own window.

## Hint 11
(`deferred-deadline`) In `peer.log`, find the `REQ` line with `k=6` (the last byte) and the `ANS`
line (the time of its first byte); `deferred-deadline` names both.

## Hint 12
(`answers`, `temp-grid`) While an answer waits, ordinary requests, the pulses, the temperature
grid and the period command go on as before; keep their deadlines too.
