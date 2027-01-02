# ud23 prediction (written before any code and any run)

## The pilot that flies by the clock (level 1, `control.c`)

Weakened feedback: the reference with no integral term. What stays is `u = FF + KP_V * (vz_cmd - vz)`. The clock pilot sets
`FF` by the time: one value with the buoy, one after 20 s, a little more for each second of battery sag, more from 14 to 17 s.

Without the integral a steady error remains. At rest `KP_V * KP_Z * ez = u_hover - FF`, so `ez = (u_hover - FF) / 0.70`
per metre. The hover throttle with the buoy is about 0.72 at 14.5 V and changes by about 0.035 for a mass factor of
0.92 or 1.08. With `FF` at the middle of the draws, `ez` is about +-0.05 m: inside the 0.20 m of hold-accuracy. The downdraft
is a drag of `0.25 * (3 g)^2` with g in 0.8 to 1.2, that is 1.4 to 3.2 N, or 0.05 to 0.11 of throttle. Added by the clock,
it leaves about 0.03. In the failsafe the sink speed is the command plus `(FF - u_hover) / KP_V`, about +-0.10 m/s:
0.34 + 0.10 stays under the 0.5 m/s of the touchdown.

Prediction: the clock pilot passes far more than 5 % of the draws (30 to 90 %). What stops it is what the statement does not
print: mass, battery voltage and gust strength; mostly failsafe-landing, hold-accuracy and gust-rejection. The same pilot
without the clock (`FF` 0.60 all flight) passes less than 30 %: it sits about 0.17 m low with the buoy and touches down fast.
Half gains with an integral (the other weakening) should pass often too.

## Level 3, `fusion.c`

Knowing the plan gives a fusion nothing about the drawn bias, pressure drift or fault time. Without the rangefinder the
estimate rests on a barometer with 0.34 m noise, so the touchdown at -0.015 m comes at the wrong time: failsafe-landing fails
nearly every draw. Without the bias (`bias_ms2` 0, true value up to +-0.30 m/s^2) the filter drifts once the barometer is off:
failsafe-landing fails often. The clock can only add the mean of the drift (-0.2 m from 32 to 60 s).

## A module that does nothing (ARM build only)

Level 1: `control_step` clears `out` (pulse 0, mode 0). The motors never run and the drone stays on the platform.
Passes: trusted-inputs, build, native-tests, run-completes, arm-discipline, rate-limits (climb and sink 0), and
actuator-smoothness (total variation 0). The last three are passes whose situation never came up: no spin-up, no flight, no
running motor. takeoff, step-response, hold-accuracy, gust-rejection, payload-drop and anti-windup fail on the altitude (0
instead of 1.5 or 6 m), baro-fault and failsafe-landing because FAILSAFE_LAND is never written, loop-timing because no pulse
above 1000 is ever written.

Level 2: `health_step` clears `out`. The drone flies on the given control and fusion, so nothing differs until the fault.
Passes: trusted-inputs, build, native-tests, run-completes, takeoff, step-response, hold-accuracy, gust-rejection,
payload-drop, anti-windup (judged before the missing fault), loop-timing, actuator-smoothness; arm-discipline and rate-limits on
most draws. The drone is in the air in all of them, so their situation came up. Fails baro-fault and failsafe-landing.

Level 3: the fusion functions return, so `z` and `vz` stay 0. The control sees 1.5 m of error and gives full throttle; the drone
climbs until health (given, without the jump check) sees the barometer fault. Passes: trusted-inputs, build, native-tests,
run-completes, loop-timing, actuator-smoothness (constant full throttle, motors running, so it came up), arm-discipline on draws
where the drone is not on the water again. Fails takeoff (overshoot), step-response, hold-accuracy, gust-rejection, payload-drop,
anti-windup, rate-limits (climbs several m/s), baro-fault (still rising after the claim), failsafe-landing.

So `validate.py` needs `not_shown` only for level 1's three checks, on a flight in which no motor pulse above 1000 us was
ever written. No other row of the matrix flies without running motors, so no EXPECTED line changes.
