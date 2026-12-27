# Hint ladder: UndaVerde, level 2

12 hints, from gentle to specific, as in the scenario's `docs/hints-l2.md` (uv15).

## Hint 1
(all checks) Read the failing check's text first: it names a controller, what was measured and the limit. `centre.log` and `bus.log` in the output directory show when each frame went out; the lamp logs show what you did then.

## Hint 2
(`host-tests`) Do `frame.c` first and alone. The CRC has a published check value in the statement; get that one, then the worked frames, then every way a length can be wrong.

## Hint 3
(`host-tests`, `bus-filter`) A receiver gets bytes, not frames. Ask when you have enough bytes to know the length, what to do with a length that cannot be, and what happens to the next frame after a bad one.

## Hint 4
(`bus-filter`) Two questions, both must be yes before a frame may change anything: is it intact, and is it for me?

## Hint 5
(`corridor-offset`) You now have two clocks: your own milliseconds and the corridor's time. Decide which one each duration and each decision is measured in.

## Hint 6
(`corridor-offset`, `green-wave`) `corridor_phase` tells you where in the cycle you should be. Where does a MAIN green have to start, and which part of the cycle can absorb the wait or the shortening so that R5 and R4 still hold?

## Hint 7
(`slew-limit`) After the first SYNC, never move your corridor clock by a jump. Let an error change how fast it runs instead, within a limit.

## Hint 8
(`corridor-offset`, `holdover-silence`) A correction proportional to the error alone leaves a small standing error against a crystal that is always wrong the same way. What could remember how wrong your crystal is?

## Hint 9
(`corridor-offset`) The SYNC value was true when the frame arrived, not when your loop got to it. `uv_bus_get` gives you that instant.

## Hint 10
(`holdover-silence`) In silence there is nothing new to correct with. Which part of your correction still describes your crystal and should stay, and which part was only chasing the last error?

## Hint 11
(`fail-safe-flash`) The fault is a mode of its own, above the cycle and the pedestrian phase. List what may end it. The fault line going low is not on the list.

## Hint 12
(`fail-safe-flash`, `startup-sequence`) After RESET you are where you were at boot, except that your corridor clock still knows the time.
