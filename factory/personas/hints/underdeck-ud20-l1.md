# Hint ladder: UnderDeck, level 1

Converted from `docs/hints.md` of the `ud20` image (the same texts, one heading per hint; the note for every level is the last hint).

## Hint 1: what fails first

Build and run the sample suite in `firmware/tests`. Four checks fail with the starter, all of them about `control_step`. Then look at `include/control.h`: the state struct already has a field for everything that must survive from one call to the next.

## Hint 2: the modes

Write the mode machine alone first and return 1000 µs in every mode. Handle the cases in this order: not armed, already landed, touchdown, first armed step, `baro_fault`, reached the set point. FAILSAFE_LAND must depend on the mode as well as on the flag, otherwise it ends when the flag does. Compare the mode before and after to fill `mode_changed`.

## Hint 3: the outer loop

The commanded vertical speed is proportional to the altitude error and limited in both directions. The drone overshoots a speed command, so the limits in the code must be well below 2.5 m/s up and 1.2 m/s down. In the failsafe the outer loop is replaced by `failsafe_vz` with its own limits.

## Hint 4: the inner loop

The throttle is a constant near hover, plus a term proportional to the speed error, plus the integral. The drone hovers between about 0.5 and 0.75 depending on the flight. Which part of your controller supplies the difference between your constant and the truth?

## Hint 5: a steady altitude error

If the report shows an error that stays in 7–8 s or after the train, look at the throttle plot: the throttle has settled where the proportional term balances the missing hover throttle. That is the integral's job. If the error shrinks but too slowly, the integral gain is too small.

## Hint 6: anti-windup

During the brownout the throttle is at 1 and the drone still sinks. Ask in every step whether integrating would push a throttle that is already at its limit further into it; if so, do not integrate in that step. A bound on the integral helps, but alone it only limits the damage.

## Hint 7: the ramp

The ramp limits the *rise* of the pulse per call; the limit per call follows from `dt`. Remember the last pulse that was really sent, not the one the controller wanted.

## Hint 8: noisy throttle

If `actuator-smoothness` or the climb speed fails, the proportional gain on the speed error is probably too high: it copies the noise of the estimate into the motors.

## Hint 9: a failed flight

The report's line names the value, the time and the limit. Go to that time in the plots: first compare your estimate with the true altitude, then the altitude with the set point, then look at the throttle. The seed in the report repeats the flight.
