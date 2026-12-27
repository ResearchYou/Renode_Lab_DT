# Hint ladder: UndaVerde, level 3

12 hints, from gentle to specific, as in the scenario's `docs/hints-l3.md` (uv15).

## Hint 1
(all checks) Read the failing check's text and find the PLAN, PREEMPT and RELEASE lines of `centre.log`; then look at the lamps of the named controller just after them.

## Hint 2
(`host-tests`, `plan-change`) Write `plan_decode` first. Every number in the payload is two bytes, high byte first; say no to anything that is not a PLAN of the right size.

## Hint 3
(`plan-change`) Receiving a plan and starting to use it are two different moments. Keep the new plan aside until a point of your cycle where using it cannot shorten a phase.

## Hint 4
(`plan-change`, `corridor-offset`) The new cycle has a new grid. You need not wait for your old green to run out in full: what is the shortest it may become?

## Hint 5
(`plan-change`, `cycle-split`) After the switch every computation that used the old cycle, MAIN green or offset must use the new one. Look for copies.

## Hint 6
(`preemption`) Think of the command as a destination, not as a jump: from wherever you are, which of your normal phases lead to the commanded green, and which of them may be shortened?

## Hint 7
(`preemption`, `min-green`) A green you want to leave still has a minimum age. A yellow and an all red are never skipped or shortened.

## Hint 8
(`preemption`, `pedestrian`) If people are on the crossing, the command waits. Check that the time you wait, plus yellow and all red, still fits in the response limit.

## Hint 9
(`preemption`) "Held" means that nothing in your normal cycle, not the split, not the grid, not a button press, may end that green before RELEASE.

## Hint 10
(`preemption`, `corridor-offset`) After RELEASE you are off the grid on purpose. Your level 2 code already knows how to wait for a grid point; getting there may need the running green to end early.

## Hint 11
(`preemption`, `fail-safe-flash`) Decide what a lamp fault or a RESET does to a command that is still waiting or being held.

## Hint 12
(`plan-change`, `preemption`) A command can arrive in any phase, including all red and a flashing phase. Walk through each phase once and write down what happens there.
