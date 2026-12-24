# Hint ladder: UnderDeck

## Hint 1: run the starter and the sample suite, read what fails
Run the untouched starter and the sample suite with `cd /workspace/firmware/tests && make && ./test_sample`. Read every `FAIL` line and the last `SUMMARY` line, then read `firmware/include/quad_hub.h` and the four interface headers `fusion.h`, `control.h`, `health.h` and `motors.h`. The three stub modules are `firmware/src/fusion.c` (TODO 1), `firmware/src/control.c` (TODO 2) and `firmware/src/health.c` (TODO 3); the sample failures tell you which contract is still missing. Read `firmware/src/hub.c` to see the order in which the three modules are called and which state fields are read.

## Hint 2: start TODO 1 with the calibration functions
In `firmware/src/fusion.c`, `fusion_init` must clear the filter state, and `fusion_calibrate_acc` and `fusion_calibrate_baro` must accumulate samples while disarmed instead of ignoring them. The accelerometer raw value is in mm/s^2 (`QUAD_ACC_SCALE_MS2_PER_LSB`), the barometer raw value is in 1/16 Pa (`QUAD_BARO_PA_PER_LSB`), and the sample suite calls these functions many times before calling `fusion_finish_calibration`.

## Hint 3: finish calibration in `fusion_finish_calibration`
In `firmware/src/fusion.c`, `fusion_finish_calibration` turns the accumulated accelerometer mean into `bias_ms2` by converting to m/s^2 and subtracting `QUAD_GRAVITY_MS2`, and turns the accumulated barometer mean into `p0_pa`. Set `z` and `vz` to zero, set `calibrated`, and reset the covariance, history and update counters. The sample check `calibration completes at rest on the platform` needs `calibrated` to be set after this call.

## Hint 4: prediction in `fusion_predict`
In `firmware/src/fusion.c`, `fusion_predict` converts `acc_mms2` to m/s^2, subtracts gravity and `bias_ms2`, and integrates the acceleration into `vz` and `z` with the step `dt`. Do this only after `calibrated` is set. Ignore a single impossible specific-force sample so a touchdown contact spike does not throw the estimate away, and keep the covariance terms `p00`, `p01`, `p11` and the altitude history `z_hist` up to date.

## Hint 5: barometer update and the delayed measurement
In `firmware/src/fusion.c`, `fusion_update_baro` converts `baro_raw` to pressure with `QUAD_BARO_PA_PER_LSB`, then to altitude with `p0_pa` and `QUAD_PA_PER_M`. Do nothing when `baro_enabled` is off, and increment `baro_updates` when the update runs. Hint (not required by any check): the reading describes the altitude `FUSION_BARO_DELAY_STEPS` steps ago, so comparing it with the matching entry of `z_hist` instead of the current `z` improves the estimate by about 2 cm at full climb rate. Comparing against the current `z` is acceptable; no requirement asks for delay compensation.

## Hint 6: learn and freeze `baro_offset`
In `firmware/src/fusion.c`, the barometer can have a ground-reference error because `p0_pa` is only an average over one second, and the plant can also drift the barometer slowly low near the ground (up to 0.4 m from 32 s to the end). While the rangefinder has been valid recently (`range_recent_s` inside the window mentioned in the header comment), `fusion_update_baro` should slowly learn `baro_offset` from the barometer altitude minus the delayed estimate. When the rangefinder is out of range, freeze the offset and correct the barometer altitude with it before blending the position innovation.

## Hint 7: rangefinder update and barometer disable
In `firmware/src/fusion.c`, `fusion_update_range` accepts only `range_mm` inside `QUAD_RANGE_VALID_MIN_MM` to `QUAD_RANGE_VALID_MAX_MM` and ignores `QUAD_RANGE_INVALID`. For a valid distance, convert millimetres to metres, blend it as a position measurement, set `range_recent_s` to zero and increment `range_updates`. `fusion_set_baro_enabled` must set `baro_enabled` to 0 or 1 so the barometer path stops after a fault.

## Hint 8: the fusion algorithm in words
The header describes a two-state filter over altitude and vertical speed. In `firmware/src/fusion.c`, the prediction steps the state with the bias-corrected accelerometer and grows the uncertainty; each position update from the rangefinder or the delayed barometer writes a correction to both `z` and `vz` with gains taken from the covariance and the measurement noise, then shrinks the covariance. A complementary filter that updates the same fields (`z`, `vz`, `bias_ms2`, `p0_pa`, `baro_offset`, `baro_updates`, `range_updates`, `calibrated`) can pass the same checks if its altitude error is small enough; check the sample suite and the report's estimate plot either way.

## Hint 9: `control_init`, `control_begin_flight` and the disarmed output
In `firmware/src/control.c`, `control_init` clears the state and starts in DISARMED with a 1000 us pulse, and `control_begin_flight` resets the flight state the same way with zero integral and throttle. In `control_step`, when `armed` is 0, return DISARMED with throttle 0 and pulse 1000 us. The mode numbers are the `QUAD_MODE_*` values in `quad_hub.h`; `out->mode_changed` must be set when the mode changes so `hub.c` writes `MODE`.

## Hint 10: mode transitions in `control_step`
In `firmware/src/control.c`, an armed step starts in TAKEOFF; entering HOLD once the altitude reaches the takeoff set point is optional for the flight checks (the controller output is the same in both modes) but the host suite checks it. `baro_fault` forces FAILSAFE_LAND and stays latched there until touchdown; `touchdown` moves to LANDED with throttle 0 and pulse 1000 us, and the controller stays landed. Do not use the barometer fault flag only for one step or the mode will fall back to HOLD while the fault is still present.

## Hint 11: the outer cascade loop and rate limits
In `firmware/src/control.c`, `control_step` computes the altitude error `setpoint_m - z` and turns it into the commanded vertical speed `out->vz_cmd`. Limit the climb command so the climb stays below 2.5 m/s and limit the sink command so the sink stays below 1.2 m/s; the `rate-limits` check measures the plant's vertical speed from ARM to touchdown, excluding 26.0-28.5 s and the failsafe descent. In FAILSAFE_LAND, take the vertical-speed command from `failsafe_vz`, clamped to the 0.2 to 0.8 m/s descent band.

## Hint 12: the inner loop, throttle saturation and pulse mapping
In `firmware/src/control.c`, the inner controller takes the vertical-speed error `vz_cmd - vz`, adds a nominal feed-forward term and the integral, and turns the result into a throttle clamped to 0 to 1. Map throttle 0 to pulse 1000 us and throttle 1 to pulse 2000 us, rounded to an integer and clamped to `QUAD_MOTOR_MIN_US` to `QUAD_MOTOR_MAX_US`. The saturation check saturates during the brownout, so make sure the output is clamped before the pulse is formed.

## Hint 13: anti-windup in `firmware/src/control.c`
The `anti-windup` check measures the overshoot above the settled altitude after the brownout ends at 27.5 s (below 0.40 m) and requires the mean error over 31.0-32.0 s within ±0.20 m. In `firmware/src/control.c`, `control_step` must not integrate the vertical-speed error while the throttle is saturated in the same direction, and must keep `s->integral` bounded. A larger integral band or a back-calculation term also works; the key is that `control_step` stops the integrator growing while the motors are already full during the 26.0-27.5 s sink.

## Hint 14: the spin-up ramp and arming discipline
In `firmware/src/control.c`, after ARM no motor pulse may rise faster than 100 us per 10 ms, and every pulse must be 1000 us before ARM and after disarm. Limit the upward change of `pulse_us` per call using the step `dt` and the previous `s->pulse_us`; downward changes can go to 1000 us at once. The `arm-discipline` check also looks at all four motor registers before the `arm` event and after the first LANDED write.

## Hint 15: failsafe descent and landing in `control_step`
In `firmware/src/control.c`, while the mode is FAILSAFE_LAND use `failsafe_vz` as the vertical-speed command and keep the result inside the 0.2 to 0.8 m/s descent band. When `touchdown` arrives, set `s->landed` and LANDED, drive throttle to 0 and pulse to 1000 us, and stay there so the `failsafe-landing` check sees all pulses at 1000 us within 1 s of touchdown. Do not clear the latched failsafe state on a later armed step before touchdown.

## Hint 16: the control algorithm in words
`firmware/src/control.c` is a cascade with a mode machine around it: the mode machine decides DISARMED, TAKEOFF, HOLD, FAILSAFE_LAND or LANDED; the outer proportional altitude controller, with saturation on the commanded vertical speed, produces the vertical-speed set point; the inner controller is a proportional plus integral controller on vertical-speed error with a fixed hover feed-forward, conditionally integrated only when the output is not saturated, and a pulse slew limit on the way out. Reset the integrator and throttle on disarm and at flight start, and make `control_step` fill every field of `control_out_t` on every call.

## Hint 17: health state and flight start
In `firmware/src/health.c`, `health_init` clears the detector state, and `health_begin_flight` starts a flight with the current `baro_seq` remembered and the fault and touchdown flags cleared. `health_step` runs once per IMU step while armed and must fill every field of `health_out_t` on every call, including when no new barometer sample has arrived.

## Hint 18: new barometer samples and the missing detector
In `firmware/src/health.c`, `health_step` compares `baro_seq` with the stored `last_baro_seq`; when it advances, set `out->new_baro_sample`, reset `since_baro_s` and update the stored sequence. When it does not advance, add `dt` to `since_baro_s`; if the gap exceeds `HEALTH_MISSING_TIMEOUT_S`, latch `baro_fault` and set `new_fault`. The sample check `missing BARO_SEQ is detected as a fault` runs many steps with a frozen sequence.

## Hint 19: the stuck barometer detector
In `firmware/src/health.c`, a stuck barometer still advances `BARO_SEQ` while `baro_p` repeats the last value. On each new sample, compare `baro_p` with `last_baro_p`: if it is equal, increment `same_count`, otherwise reset it. When `same_count` reaches `HEALTH_STUCK_SAMPLES`, latch `baro_fault` and set `new_fault`. The first fault must not appear before the repetition window and must appear within 15 new samples for the sample check.

## Hint 20: latching the fault and the descent command
In `firmware/src/health.c`, once `baro_fault` is set it stays set for the rest of the flight; set `out->new_fault` only on the step the fault is first detected, and set `out->baro_fault` to the latched value on every step. Report `out->descent_vz` inside the 0.2 to 0.8 m/s descent band (for example `HEALTH_FAILSAFE_DESCENT_VZ = -0.40f`; the reference uses -0.35 m/s for touchdown margin) so `hub.c` passes a valid descent command to `control_step`. `hub.c` disables the barometer in fusion on `new_fault`, so the caller handles the measurement path.

## Hint 21: touchdown detection and disarm
In `firmware/src/health.c`, `health_step` only checks for touchdown when `in_failsafe` is 1 and the touchdown flag is not set yet: when the fused altitude `z_est` reaches `HEALTH_TOUCHDOWN_Z_M` or below, set `touchdown` and `disarm` and latch them. Do not declare touchdown while the drone is still hovering at 1.8 m or 0.5 m in normal flight, and keep the flags set after the landing.

## Hint 22: combine the three modules and read the report
Once `firmware/src/health.c`, `firmware/src/control.c` and `firmware/src/fusion.c` are complete, run the sample suite, then a full run, then read the checks table, the altitude plots, the throttle plots and the timelines. A full run flies two flights (one stuck barometer, one missing barometer); the first line of the run log and the report header show both seeds and `replay this evaluation with QUAD_SEED=<first seed>`; use it to replay the same pair of flights while you change one thing at a time. Check that the mode timeline shows TAKEOFF, then FAILSAFE_LAND shortly after the fault (at about 30.58 s for the stuck barometer at 30.5 s, about 38.48 s for the missing one at 38.0 s), then LANDED, and that the UART estimate tracks the plant truth.

## Hint 23: steady-state error, the battery, the mass and the integral term
The 4S battery starts from a different voltage on every run (between 14.4 V and 14.8 V) and sags slowly while armed, and the vehicle mass is drawn within ±8 % of nominal, so the throttle needed to hover is not the same on every run or before and after the buoy drops. A fixed feed-forward term plus a proportional loop leaves a steady altitude offset whose size depends on how far the required hover throttle is from that term. The `hold-accuracy` check measures both the RMS deviation of the altitude error from its window mean over each quiet window and the mean altitude error over the last second of each quiet window (7.0-8.0 s, 13.0-14.0 s and 25.0-26.0 s, within ±0.20 m). In `firmware/src/control.c`, keep the integral term on the vertical-speed error so it learns the missing hover throttle, bound it, and stop it growing while the output is saturated so the gain does not have to be large.

## Hint 24: the early stuck-barometer fault above the 4 m ceiling
In the stuck-barometer flight the fault starts at 30.5 s while the vehicle holds 6 m above the 4 m rangefinder ceiling. `health.c` latches the fault and `hub.c` turns the barometer off in fusion; above 4 m the estimate then runs on the accelerometer alone, so accelerometer-only dead reckoning drifts (about 0.13 m 1 sigma over 6 s). `control.c` must enter FAILSAFE_LAND within 300 ms, command `failsafe_vz` clamped to the 0.2 to 0.8 m/s band, keep that descent inside the band until the rangefinder is valid again below 4 m, and land and disarm before 50 s. The `baro-fault` check requires the altitude below 4.0 m within 11.0 s of the claim on this flight (and below 1.7 m within 2.0 s on the 38 s missing-barometer flight).
