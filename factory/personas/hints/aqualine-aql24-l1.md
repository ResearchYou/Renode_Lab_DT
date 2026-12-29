# Hint ladder: stm32f4-multi/modbus-water-plant (AquaLine PLC)

## Hint 1: where to start
Everything you write is the four functions in `firmware/src/control.c`. `firmware/tests/run.sh`
runs the frame tests and the sample control tests on your machine in a second: five cases, from
numbers the statement prints (two for `control_chlorine`). The control tests fail on the starter and
name the function; passing them checks the rules in isolation: the pump thresholds, invalid
readings, the overtemp stop, the PI step and fail-safe restart, the 2 s reopen timer, and the alarm
bits, state and alarm-change call. Any mistake there shows first in the `firmware/tests/run.sh`
output. The twin run judges the plant: whether the pump and dose hold the tank and chlorine band, the
dose response, saturation and anti-windup, and `pump-cycling`. The starter passes 18 of the 30 checks
of a twin run: the bus checks and `pump-cycling`. Those say nothing about your code, only that you
have not broken the bus.

## Hint 2: the functions run on every answer
`control_cycle()` in `actions.c` calls the four functions 10 to 15 times a second and
`apply_control()` puts only changed outputs on the bus. Keep your state in `static` variables of
`control.c`, set them in `control_init()`, and write every output on every call.

## Hint 3: the pump has a memory
With one `static bool` for the pump, a level between 1200 and 1800 mm needs no code: nothing changes
the variable. Ask of each input whether it may change the variable: a reading that is not valid may
not, an overtemp fault may only clear it. The outputs follow from the variable alone.

## Hint 4: the latch and its 2 s clock
The interlock needs two things to remember: that it is latched, and since when the readings have been
below 2.00 NTU. Three events make that second one start again: a reading of 2.00 NTU or more, a new
storm, and an analyzer that does not answer. "Not started" needs a value of its own that no time has.

## Hint 5: build the alarm word from nothing
Start each call from `sched_alarms() & ALARM_SCHED_MASK` and add your bits with `|=`. A word that is
carried over keeps old bits; a word that starts at 0 loses the analyzer's bit 0. Compare the result
with the last word before you call `sched_alarm_changed()`.

## Hint 6: the PI in words
Keep the integrator, the time of the last valid call, and whether the last call was valid. On a
valid call the error in mg/L is the target 0.80 minus the reading (`(80 - cl_x100) / 100`; a reading
of 60 is an error of 0.20), and `dt` is the seconds from `now_us` since the previous valid call (0
on the first valid call after an invalid period). Grow the integrator by `Ki * error * dt`, with
`Ki` 12; with `Kp` 8, if the grown value plus `Kp * error` would be above 400 mL/h while the error is
positive, or below 0 mL/h while the error is negative, cancel the growth and keep the previous
integrator (anti-windup). Limit the integrator to 0..400 mL/h, then set the dose to
`round(limit(integrator + Kp * error, 0, 400))` mL/h. The dose after an outage tells whether the
restart is right: it must be 190 plus 8 times the error, not 180 plus something.

## Hint 7: which check speaks of which rule
- `level-hysteresis`: the detail gives the level reading at which the pump switched.
- `level-invalid-hold`: a level of 0 was taken for an empty tank.
- `pump-overtemp`: the pump ran on for more than 1.0 s with fault code 3.
- `dose-clamp`: a dose above 400 is usually a negative number in a `uint16_t`.
- `dose-antiwindup`: the dose came back too slowly after F7; print your integrator.
- `chlorine-band` with a mean near 0.76 or 0.87: the restart value or the target is wrong.
- `interlock-invalid`: the 2 s went on, or the latch was lost, while the analyzer was silent.
- `alarm-word`: the detail names the bit, what was expected and the reading.

## Hint 8: if a bus check fails
You changed something outside `control.c`, or your code calls `sched_alarm_changed()` on every call
and the HMI writes crowd out the polls. Compare the other files with the starter.
