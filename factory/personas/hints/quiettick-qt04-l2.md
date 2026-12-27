# Hint ladder: QuietTick, level 2

10 hints, from gentle to specific, as in the scenario's `docs/hints-l2.md` (qt04). Each names the check it helps with.

## Hint 1
(all checks) Start from the log of your level 1 solution on a level 2 run and read the report in the order the statement gives. What fails is what is new.

## Hint 2
(`idle-cost`) A sleeping thread does not make a sleeping processor. Ask what still wakes it when nothing of yours is due.

## Hint 3
(`idle-cost`) The kernel wakes on every tick unless it is told not to. You own one configuration line.

## Hint 4
(`idle-cost`) With the tick off, every periodic wake-up you added yourself is now the largest item. Count them.

## Hint 5
(`host-tests`, `period-change`) Write `meter_grid_change` first and test it on the host. It moves the origin to an instant of the old grid, not to "now".

## Hint 6
(`period-change`) The read that was already due on the old grid must still happen. Whatever waits for it has to be told the new instant, and nothing may still wait for an old one.

## Hint 7
(`period-change`, `answers`) The command is a request like the others: answer it, and answer in time.

## Hint 8
(`period-change`) If the command arrives just after a grid instant, the next one of the old grid is almost a full period away. Check the three examples of the statement again.

## Hint 9
(`pulse-cost`) Look at what one pulse makes your firmware do, in instructions. Work that grows with the number of pulses seen so far belongs nowhere in it.

## Hint 10
(`period-change`) The period in the frame is in milliseconds; your grid is in ticks, and there are two ticks a millisecond.
