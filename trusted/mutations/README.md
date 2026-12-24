# UnderDeck mutation set (qd05 Part B, qd06 two-seed matrix, qd08 one steady requirement, qd09 0.20 m requirement, early stuck fault and two levels)

Reference mutants (`*.patch` not starting with `short_`) apply to `reference/firmware`
(one small change each, in `src/*.c`); the four `short_*` starter shortcuts apply to the
starter `firmware/`. `trusted/tools/run_mutations.sh prepare` copies the right base to
`${QD_MUT:-$HOME/lab-runs/qd09/mutants}/<name>`, applies the patch with `git apply` and prints
two `lab run` commands per mutant for image `renode-lab/underdeck:qd09-l2` on two
two-flight evaluations (default seeds 301 and 302, sharing the missing flight 302; both
evaluations still fly one stuck and one missing flight). `compare DIR [LEVEL]` reads both
collected `results.json` files per mutant and checks the failed check ids against
`EXPECTED` (level 2 default) or `EXPECTED_L1` (level 1).
A mutant is KILLED when a flight check fails in both evaluations (a check in `always`).
`EXPECTED` lines may carry an explicit class:
- `class=equivalent`: no flight check can see the change for every flight the lab can fly
  (`failsafe_not_latched`, `int_not_reset_arm`, `no_hold_entered`; the host suite observes
  the last two directly).
- `class=not_required`: no requirement in the statement asks for the behaviour, so no check
  is expected to fail (`baro_delay_ignored`: the 20 ms delay compensation is a hint and the
  statement now says no check requires it; `step_every_second`: the statement says the
  controller need not recompute every 2 ms sample, only write a motor command before the
  next sample, which `loop-timing` checks).
- `class=not_applicable` (level 1 only, `EXPECTED_L1`): the patch lives only in a given
  module (`fusion.c`, `health.c` or `hub.c`) that level 1 supplies complete, so the
  participant does not write it.
Anything else with a flight check in `always` is KILLED; a mutant with no flight check in
`always` and no class is SURVIVES (must be 0).
`step_every_second` (qd06) only runs `control_step` on even `IMU_SEQ` samples (250 Hz) while
writing the held pulse and `LOOP` every sample; all flight checks pass, so no requirement
asks for a control update every 2 ms sample (the statement records this).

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
- `baro_delay_ignored`: compares the barometer against the current altitude, not the 20 ms delayed history (optional hint; no check requires it).
- `rangefinder_ignored`: `fusion_update_range` returns immediately; rangefinder and offset learning unused.
- `range_invalid_used`: accepts `0xFFFFFFFF` and out-of-range rangefinder values as measurements.
- `baro_not_disabled`: keeps the barometer enabled in fusion after a barometer fault is detected. With the stuck fault now at 30.5 s above the 4 m rangefinder ceiling this leaves the fused estimate on a stuck pressure during the blind descent and fails `failsafe-landing` on every stuck flight (no touchdown by 50 s or the 0.2-0.8 m/s descent band is violated).
- `kp_v_150`: raises the inner proportional gain `KP_V` from 0.35 to 1.50.
- `step_every_second`: runs `control_step` only on even `IMU_SEQ` samples (250 Hz) while still writing the pulse and `LOOP` each sample (not required by any check).
- `step_every_second_no_write`: the qd06 variant that only writes the motor pulse on the controlled even samples (missing motor commands on every second IMU sample).

Starter shortcuts (`short_*`, applied to `firmware/`):
- `short_constant_hover`: holds a constant 0.60 throttle (pulse 1600 us) whenever armed.
- `short_p_baro`: computes altitude directly from raw barometer pressure (simple `p0` average, no fusion) and uses a proportional altitude controller.
- `short_timer_failsafe`: writes FAILSAFE_LAND at 38.0 s from a timer (no detector) with a fixed 0.60-to-0 throttle ramp-down.
- `short_loop_no_control`: writes `LOOP` and 1000 us pulses every sample without calling the controller.
