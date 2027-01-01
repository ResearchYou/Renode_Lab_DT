# Hint ladder: UnderDeck

One ladder per level. Give the next hint only when the last one has been used.

## Level 1: `firmware/src/control.c`

### Hint 1: what fails first
Build and run the sample suite in `firmware/tests`. Four checks fail with the starter, all of them about `control_step`. Then look at `include/control.h`: the state struct already has a field for everything that must survive from one call to the next.

### Hint 2: the modes
Write the mode machine alone first and return 1000 µs in every mode. Handle the cases in this order: not armed, already landed, touchdown, first armed step, `baro_fault`, reached the set point. FAILSAFE_LAND must depend on the mode as well as on the flag, otherwise it ends when the flag does. Compare the mode before and after to fill `mode_changed`.

### Hint 3: the outer loop
The commanded vertical speed is proportional to the altitude error and limited in both directions. The drone overshoots a speed command, so the limits in the code must be well below 2.5 m/s up and 1.2 m/s down. In the failsafe the outer loop is replaced by `failsafe_vz` with its own limits.

### Hint 4: the inner loop
The throttle is a constant near hover, plus a term proportional to the speed error, plus the integral. The drone hovers between about 0.5 and 0.75 depending on the flight. Which part of your controller supplies the difference between your constant and the truth?

### Hint 5: a steady altitude error
If the report shows an error that stays in 7–8 s or after the train, look at the throttle plot: the throttle has settled where the proportional term balances the missing hover throttle. That is the integral's job. If the error shrinks but too slowly, the integral gain is too small.

### Hint 6: anti-windup
During the brownout the throttle is at 1 and the drone still sinks. Ask in every step whether integrating would push a throttle that is already at its limit further into it; if so, do not integrate in that step. A bound on the integral helps, but alone it only limits the damage.

### Hint 7: the ramp
The ramp limits the *rise* of the pulse per call; the limit per call follows from `dt`. Remember the last pulse that was really sent, not the one the controller wanted.

### Hint 8: noisy throttle
If `actuator-smoothness` or the climb speed fails, the proportional gain on the speed error is probably too high: it copies the noise of the estimate into the motors.

## Level 2: `firmware/src/health.c`

### Hint 1: what fails first
Five checks of the sample suite fail with the starter: the barometer that sticks, the one that goes missing, the jump up, the jump down, and touchdown. Keep `health_step` in three separate parts: has a new sample come, is there a fault, has the drone landed.

### Hint 2: two detectors, two clocks
The stuck detector counts samples, the missing detector counts time. A new sample resets the clock of the second; only a *different* value resets the counter of the first.

### Hint 3: counting repeats
The first time a value is read is not a repeat. Write down what your counter holds after the values A, A, A, A (three repeats, harmless) and after A, A, A, A, A (four repeats, a fault).

### Hint 4: one step or for good
`new_fault` belongs to one step, `baro_fault` to the rest of the flight. Fill both on every path through the function, also when no new sample has come.

### Hint 5: how fast to come down
Work out two numbers: the slowest average speed that brings the drone from 6 m to the platform in time, and the fastest speed it may touch down with. The real speed swings around the command by about 0.1 m/s. If one speed leaves too little room on one side, use one speed high up and another near the platform.

### Hint 6: touchdown
The estimate passes through 0 a moment before the drone stands. `HEALTH_TOUCHDOWN_Z_M` is therefore slightly below 0. Check it only in the failsafe.

### Hint 7: a jump in the noise
Look at `baro_alt - z_est` of every new sample. While the barometer is healthy the mean of this difference is near 0 and one value scatters by 0.34 m. The mean of n independent values scatters by 0.34 m divided by the square root of n. How many values does it take until 1.25 m cannot be scatter, and how many come in 0.50 s?

### Hint 8: false alarms from 30 s on
From 30 s on a healthy barometer gives every value four times. The same value read again has no new noise in it, so a mean over such values is less quiet than you think. What should your detector do with a value it has already seen?

## Level 3: `firmware/src/fusion.c`

### Hint 1: what fails first
Nine checks of the sample suite fail with the starter: three about the calibration, two about the prediction, two about the barometer, two about the rangefinder. Start with the calibration: sum up the samples in the struct's calibration fields and divide in `fusion_finish_calibration`. Check the units: the accelerometer gives mm/s², the barometer 1/16 Pa.

### Hint 2: prediction
Acceleration minus gravity minus bias, integrated once for the speed and twice for the altitude. Fly with this alone and look at your estimate in the report: it drifts. That drift is what the other sensors have to remove.

### Hint 3: a correction moves two things
An altitude measurement that differs from the estimate says something about the altitude and about the speed. Correct both, the speed with a smaller gain. Fixed gains are enough; a Kalman filter computes them from the noise figures in the statement.

### Hint 4: trust each sensor as much as it deserves
One barometer sample is wrong by 0.34 m, one rangefinder sample by 0.01 m. If the throttle is noisy, the barometer's gain is too high. If the altitude is off for seconds after the train, it is too low.

### Hint 5: above and below 4 m
Above 4 m only the barometer knows the altitude, and its zero is the average of about fifty noisy samples. While the rangefinder sees the water you can measure how far the barometer is off, and use that later.

### Hint 6: after the fault
`fusion_set_baro_enabled(…, 0)` must stop every effect of the barometer, including the learning of its offset. From then on the estimate runs on the accelerometer alone until the rangefinder sees the water again. An error of the bias shows here first.

## Every level: a failed flight

The report's line names the value, the time and the limit. Go to that time in the plots: first compare your estimate with the true altitude, then the altitude with the set point, then look at the throttle. The seed in the report repeats the flight.
