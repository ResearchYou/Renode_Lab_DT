# Hint ladder: UndaVerde, level 1

10 hints, from gentle to specific, as in the scenario's `docs/hints-l1.md` (uv15).

## Hint 1
Read the rules (statement, section 4) and the failing check's text: it names a controller, what it measured and the limit. The lamp logs in the output directory show every edge with its time.

## Hint 2
Get the pure functions green in the quick check before you touch the loop. A lamp mask with a lamp in each of the three groups for every phase settles R2 and R7 for the steady phases.

## Hint 3
Think of the controller as a state machine with a clock. Which phase is it in, and when did it enter it? The start-up is two states before the normal six.

## Hint 4
Decide what "now" means once per turn of your loop, and use that value for every decision of the turn.

## Hint 5
A delay counted from "when I got round to it" grows: each turn adds its own lateness. Over one cycle the sum can pass the 20 ms of R5. Sleep until a time, not for a time.

## Hint 6
Flashing is a question about elapsed time, not about a counter of turns. Which half are you in, and which half should come first in the pedestrian clearance?

## Hint 7
A button contact does not close once. Look at the edges the helper gives you for one press and ask how long the level must hold still before you believe it.

## Hint 8
A request has to be remembered until it is served, and served once. Note that a press can come while a walk is already running.

## Hint 9
The pedestrian phase has its own timer, separate from the vehicle phase. It may still be clearing while CROSS shows yellow or all red, but it must end before MAIN turns green.

## Hint 10
If a request arrives during CROSS green, ask whether the walk and the clearance still fit before MAIN green; if not, when is the next chance, and is it within one cycle?
