# AquaLine control.c mutation set

Part A patches apply to `reference/firmware` (`src/control.c` only; base = reference).
Part B `short_*` patches apply to the starter `firmware` (`src/control.c` only; base = starter),
each filling one TODO as cheaply as a participant in a hurry would try.
`trusted/tools/run_mutations.sh prepare` builds `/tmp/<mutant>` from the right base with
`git apply` and prints the `lab run` commands for level full; `compare DIR` checks collected
`results.json` failed ids against `EXPECTED`.

The statement gives no explicit minimum on/off time or explicit cycling time for
`control_level`: the only cycling rule is the hysteresis band ("keep the last state in between
(hysteresis — no cycling)"), and the reference has no separate timer. `level_min_off_ignored`
is therefore omitted; `level_no_hysteresis` is the mutant for that rule.

- `level_no_hysteresis` (reference): "keep the last state in between (hysteresis — no cycling)" — switches the pump at the single 1200 mm threshold instead of the 1200/1800 mm band. Still SURVIVES on the aql13 plan (`aql13-level_no_hysteresis`): level stays 1112..1433 mm and the pump starts 4 times (limit 6); the Part A phase fix removed its only old failure (`response-timeout`).
- `level_inverted` (reference): "turn the pump on at 70 % when the level is below 1200 mm (LEVEL_PUMP_ON_MM); turn it off (0 %) when the level is above 1800 mm (LEVEL_PUMP_OFF_MM)" — runs the pump when the tank is full and stops it when low.
- `level_speed_100` (reference): "running at > 90 % for 10 s overheats the motor, so use the 70 % control speed, not 100 %" — sets `speed_pct` to 100 instead of 70.
- `level_overtemp_ignored` (reference): "stop the pump when in->pump_valid && in->motor_fault == VFD_FAULT_OVERTEMP" — removes the overtemp stop; killed by `pump-overtemp` under the scripted VFD fault 3 at 13.0..15.5 s while the pump runs.
- `level_invalid_not_held` (reference): "when in->level_valid is false, control_level keeps the previous pump state (the level neither starts nor stops the pump; the overtemp check still applies)" — stops the pump on an invalid level instead of holding the state; killed by `level-invalid-hold` under the scripted invalid LEVEL_MM (0) at 16.0..17.0 s.
- `dose_p_only` (reference): "The output is `integral + CHLORINE_PI_KP * error`" with `CHLORINE_PI_KI` integrating over `dt` — drops the integral term.
- `dose_no_clamp` (reference): "The output is `integral + CHLORINE_PI_KP * error`, clamped to 0..400 mL/h (`CHLORINE_DOSE_MAX_ML_H`)" — returns the raw rounded value without the clamp.
- `dose_no_antiwindup` (reference): "anti-windup (one line): if this call's candidate output `integral_new + Kp * error` would exceed 400 mL/h while `error > 0`, or fall below 0 while `error < 0`, keep the previous integrator for this call (discard `integral_new`)" — removes the anti-windup block.
- `dose_wrong_target` (reference): "the error in mg/L is `error = (CHLORINE_TARGET_X100 - cl_x100) / 100.0f`" (target 0.80 mg/L) — targets 1.00 mg/L instead; `chlorine-band` now grades the settled 20.5..24.5 s true `clt` window against 80 +/- 3 x100 each sample and mean 80 +/- 4; it settles at 86.8 x100 (`aql14-dose_wrong_target`).
- `dose_constant` (reference): "hold 0.80 mg/L with the PI, not with a constant" — sets `error = 0`, giving the fixed 190 mL/h base dose.
- `dose_no_reset_after_failsafe` (reference): "When the analyzer becomes valid again the first valid call resets the integrator to the 190 mL/h base dose and has `dt = 0`" — leaves the integrator at the 180 mL/h fail-safe value after recovery; `failsafe-dose` now checks the first write after 12 s (181 vs 191, `aql13-b3-dose_no_reset_after_failsafe`) and `chlorine-band` also reads 59.1.
- `failsafe_missing` (reference): "while `in->cl_valid == false` dose the fail-safe **180 mL/h** (`CHLORINE_DOSE_FAILSAFE_ML_H`)" — returns/holds 190 mL/h instead of 180 mL/h while invalid; now fails only `failsafe-dose` (`aql13-failsafe_missing`; the old `crc-valid` F5 collision is gone).
- `interlock_ignored` (reference): "close the outlet valve (`out->valve_open = false`) when turbidity is **above 4.00 NTU** (`TURB_INTERLOCK_X100`)" — never closes the valve (threshold raised to 10000).
- `interlock_no_hold` (reference): "reopen it (`true`) only after turbidity has stayed **below 2.00 NTU** (`TURB_REOPEN_X100`) for **2 s** (`TURB_REOPEN_US`)" — releases the latch immediately on the next call without the condition or 2 s timer.
- `interlock_invalid_clears` (reference): "while readings are invalid (`in->turb_valid == false`, the analyzer is offline) the latch holds: the valve stays where it is and the 2 s reopen timer is restarted" — clears the latch and opens the valve on an invalid reading; killed by `interlock-invalid` under the second analyzer silence 25.0..26.0 s and STATUS invalid 25.5..26.5 s while the storm latch holds (`aql14-interlock_invalid_clears`).
- `alarm_word_zero` (reference): "bit 1 turbidity high — set during the storm interlock / turbidity above 4.00 NTU" and "Fill in `out->alarms` (bits `ALARM_*` in `registers.h`)" — forces the alarm word to 0.
- `alarm_one_bit_wrong` (reference): "bit 5 pump fault — `in->pump_valid && in->motor_fault != 0`" — never sets bit 5. The trusted plan returns `FAULT_CODE` 3 from unit 1 at 13.0..15.5 s and 27.0..30.0 s and `alarm-word` grades bit 5, so it is killed (`aql14-alarm_one_bit_wrong`: `alarm-word`, 14.1 s bit 5 expected 1, got 0, 5 wrong samples).
- `state_wrong` (reference): "else 3 (`PLANT_STATE_DEGRADED`) when `in->cl_valid` is false (the analyzer is offline or its `STATUS` valid bit is clear; `turb_valid` is not the flag for state 3)" — reports state 1 (normal) instead of 3 when the chlorine reading is invalid.
- `short_level` (starter): "turn the pump on at 70 % when the level is below 1200 mm ... keep the last state in between (hysteresis — no cycling)" — holds the pump always on at 70 %.
- `short_dose` (starter): "hold 0.80 mg/L with the PI, not with a constant" — sets a constant 200 mL/h mid-range dose.
- `short_interlock` (starter): "close the outlet valve ... when turbidity is above 4.00 NTU ... reopen it only after turbidity has stayed below 2.00 NTU for 2 s" and the chlorine PI/fail-safe rule — latches the dose to 0 mL/h forever once turbidity was high once, leaving the valve open.
- `short_alarm` (starter): "Fill in `out->alarms` (bits `ALARM_*` in `registers.h`)" — sets the alarm word to all defined bits 0..6 (`0x007f`) on every call.
- `alarm_cl_bit_never` (reference, changed aql14): bit 4 (chlorine out of band) is never set; the scripted analyzer over-report/under-report keeps the out-of-band condition true for several seconds, so `alarm-word` fails with at least 3 wrong samples at each phase.
- `mirror_stale` (reference, changed aql14): the HMI mirror block (registers 3..6 of `action_hmi_write`) is refreshed only in every third second; `scada-mirror` (100% of samples) fails.
- `mirror_flow_frozen` (reference, changed aql14): the HMI mirror flow register keeps the first non-zero flow read; `scada-mirror` fails.
- `dose_no_clamp` / `dose_no_antiwindup` (reference, changed aql14): the analyzer over-report at 1.5..7.0 s drives the dose to the 0 mL/h clamp; `dose-clamp` checks the 0..400 mL/h range and `dose-antiwindup` checks the dose recovers >= 30 mL/h within 0.7 s after 7.0 s (staged 4.42 then 4.99 mg/L report makes the raw negative output visible).

aql14 final matrix (image sha256:f2f7379db81951b9cb2bb168018ec0b746eaf089b68eebf7645eb4a5a7e7989c):
`run_mutations.sh compare ~/lab-runs/aql14` -> exit 0, 25 OK, no SKIP. Survivor
`level_no_hysteresis` passes all 27 checks (`aql14-level_no_hysteresis`: level 959..1433 mm,
4 pump starts); it is not equivalent on every plan (a single 1200 mm switching threshold loses
the 1200..1800 mm hysteresis), but this plan never crosses the band far enough for the
cycling limit to separate it. All other mutants fail at least one check; the new plant
stimuli make many also trip `scada-mirror`'s 100 % rule at the near-zero flow transient at
16 s (recorded in EXPECTED from the measured matrix).
