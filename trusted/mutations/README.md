# UnderDeck mutation set (qd05 Part B, qd06 two-seed matrix, qd08 one steady requirement)

Reference mutants (`*.patch` not starting with `short_`) apply to `reference/firmware`
(one small change each, in `src/*.c`); the four `short_*` starter shortcuts apply to the
starter `firmware/`. `trusted/tools/run_mutations.sh prepare` copies the right base to
`${QD_MUT:-$HOME/lab-runs/qd06/mutants}/<name>`, applies the patch with `git apply` and prints
two `lab run` commands per mutant for image `renode-lab/underdeck:qd06`: one on the stuck-fault
seed 1234 and one on the missing-barometer seed 77; qd08 onwards runs two two-flight evaluations (seed 301 and 303) on image renode-lab/underdeck:qd08. `compare DIR` reads both collected
`results.json` files per mutant and checks the union of failed check ids against `EXPECTED`.
A mutant is KILLED when a flight check fails on at least one of the two seeds; a mutant
failing only `native-tests` is "host suite only"; a mutant failing nothing is SURVIVES.
`step_every_second` (qd06) only writes the motors on the even IMU samples it controls, so the
plant sees a missing motor command on every second sample.

Reference mutants:
- `noint`: no integral action (`KI_V` = 0); the proportional loop alone must hold altitude.
- `no_antiwindup`: the qd03 windup mutant: integrates under saturation and widens the integral clamp to +-10.
- `int_not_reset_arm`: drops the integral clear when the controller leaves DISARMED at ARM.
- `no_spinup_ramp`: removes the post-ARM 30 us/10 ms pulse slew limit.
- `no_climb_limit`: removes the outer-loop climb speed limit (CLIMB_MAX_MS = 100 m/s).
- `no_sink_limit`: removes the outer-loop sink speed limit (SINK_MAX_MS = 100 m/s).
- `no_hold_entered`: never moves from TAKEOFF to HOLD when the altitude reaches the set point.
- `failsafe_not_latched`: leaves FAILSAFE_LAND for HOLD when `baro_fault` clears.
- `failsafe_descent_band`: clamps the failsafe descent command to -1.0 m/s, outside the 0.2-0.8 m/s band.
- `stuck_seq_only`: trusts `BARO_SEQ` only; the repeating-value stuck detector never trips.
- `stuck_after_25`: declares a stuck barometer only after 25 repeated samples instead of 4.
- `missing_timeout_removed`: removes the 0.50 s missing-barometer (`BARO_SEQ` frozen) timeout.
- `touchdown_never`: never declares touchdown in the failsafe landing.
- `no_disarm_after_touchdown`: keeps the pre-touchdown throttle and pulse for the touchdown step.
- `bias_not_subtracted`: does not subtract the calibrated accelerometer bias in `fusion_predict`.
- `bias_wrong_sign`: adds the calibrated accelerometer bias instead of subtracting it.
- `baro_delay_ignored`: compares the barometer against the current altitude, not the 20 ms delayed history.
- `rangefinder_ignored`: `fusion_update_range` returns immediately; rangefinder and offset learning unused.
- `range_invalid_used`: accepts `0xFFFFFFFF` and out-of-range rangefinder values as measurements.
- `baro_not_disabled`: keeps the barometer enabled in fusion after a barometer fault is detected.
- `kp_v_150`: raises the inner proportional gain `KP_V` from 0.35 to 1.50.
- `step_every_second`: runs `control_step` only on even `IMU_SEQ` samples (250 Hz) while still writing the pulse and `LOOP` each sample.
- `step_every_second_no_write`: the qd06 variant that only writes the motor pulse on the controlled even samples (missing motor commands on every second IMU sample).

Starter shortcuts (`short_*`, applied to `firmware/`):
- `short_constant_hover`: holds a constant 0.60 throttle (pulse 1600 us) whenever armed.
- `short_p_baro`: computes altitude directly from raw barometer pressure (simple `p0` average, no fusion) and uses a proportional altitude controller.
- `short_timer_failsafe`: writes FAILSAFE_LAND at 38.0 s from a timer (no detector) with a fixed 0.60-to-0 throttle ramp-down.
- `short_loop_no_control`: writes `LOOP` and 1000 us pulses every sample without calling the controller.
