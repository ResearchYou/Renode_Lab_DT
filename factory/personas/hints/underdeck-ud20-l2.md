# Hint ladder: UnderDeck, level 2

Converted from `docs/hints.md` of the `ud20` image (the same texts, one heading per hint; the note for every level is the last hint).

## Hint 1: what fails first

Three checks of the sample suite fail with the starter. Keep `health_step` in three separate parts: has a new sample come, is there a fault, has the drone landed.

## Hint 2: two detectors, two clocks

The stuck detector counts samples, the missing detector counts time. A new sample resets the clock of the second; only a *different* value resets the counter of the first.

## Hint 3: counting repeats

The first time a value is read is not a repeat. Write down what your counter holds after the values A, A, A, A (three repeats, harmless) and after A, A, A, A, A (four repeats, a fault).

## Hint 4: one step or for good

`new_fault` belongs to one step, `baro_fault` to the rest of the flight. Fill both on every path through the function, also when no new sample has come.

## Hint 5: how fast to come down

Work out two numbers: the slowest average speed that brings the drone from 6 m to the platform in time, and the fastest speed it may touch down with. The real speed swings around the command by about 0.1 m/s. If one speed leaves too little room on one side, use one speed high up and another near the platform.

## Hint 6: touchdown

The estimate passes through 0 a moment before the drone stands. `HEALTH_TOUCHDOWN_Z_M` is therefore slightly below 0. Check it only in the failsafe.

## Hint 7: a jump in the noise

Look at `baro_alt - z_est` of every new sample. While the barometer is healthy the mean of this difference is near 0 and one value scatters by 0.34 m. The mean of n independent values scatters by 0.34 m divided by the square root of n. How many values does it take until 1.25 m cannot be scatter, and how many come in 0.50 s?

## Hint 8: false alarms from 30 s on

From 30 s on a healthy barometer gives every value four times. The same value read again has no new noise in it, so a mean over such values is less quiet than you think. What should your detector do with a value it has already seen?

## Hint 9: a failed flight

The report's line names the value, the time and the limit. Go to that time in the plots: first compare your estimate with the true altitude, then the altitude with the set point, then look at the throttle. The seed in the report repeats the flight.
