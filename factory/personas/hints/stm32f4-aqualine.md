# Hint ladder: stm32f4-multi/modbus-water-plant (AquaLine PLC)

## Hint 1: where to start
Run `firmware/tests/run.sh` first: the frame tests pass and the control sample tests fail on
the four stubs, naming each function. On the untouched twin the bus checks and
`chlorine-band`, `failsafe-dose` and `pump-cycling` pass; the starter keeps the pump off at
0 %, dose 180 mL/h, valve open and alarm word 0, and fails `level-band`, `dose-response`,
`turbidity-interlock` and `alarm-word` (18 of 22). Everything you write is the four TODO
functions in `firmware/src/control.c`; `actions.c` calls them on every reply through
`control_cycle()`. Read "Your task" in problem.md and `control.h` first.

## Hint 2: the controller runs on every reply
`control_cycle()` is called after every tank poll, analyzer reply and pump reply, and the
outputs are then pushed to the bus by `apply_control()`, which writes only changed values
(the pump when `run` or `speed_pct` changes, the valve when `valve_open` changes, the dose at
once when it changes). So do not keep the old value in `out` across calls — keep your own
`static` state in `control.c`, reset it in `control_init()`, and always write all of
`out->pump_run`, `out->speed_pct`, `out->dose_ml_h`, `out->valve_open` on every call.

## Hint 3: level hysteresis, not a single threshold
`control_level` keeps one `static bool pump_on`. Guard the thresholds with `in->level_valid`:
`level_mm < LEVEL_PUMP_ON_MM` sets it, `level_mm > LEVEL_PUMP_OFF_MM` clears it, and nothing
in between changes it. Then `if (in->pump_valid && in->motor_fault == VFD_FAULT_OVERTEMP)
pump_on = false;` and `out->speed_pct = pump_on ? PUMP_CONTROL_SPEED_PCT : 0u;`. Do not run at
100 % to "fill faster": the motor overheats after 10 s above 90 % and `pump-cycling` fails on
the overtemp fault.

## Hint 4: the turbidity latch and its 2 s clock
`interlock_turbidity` needs three statics: `storm_latched`, `valve_open`, `calm_since_us`.
Above `TURB_INTERLOCK_X100` latch and close immediately (only once per storm: the first 200 ms
tank/analyzer reply after 18.0 s must see the new value and the valve write goes out on the
next `control_cycle`). While latched, when `turb_x100 < TURB_REOPEN_X100`: if `calm_since_us
== 0` set it to `now_us`, else reopen once `now_us - calm_since_us >= TURB_REOPEN_US`; any
reading at or above 2.00 NTU resets `calm_since_us = 0`. `interlock_storm()` returns the latch.

## Hint 5: the alarm word must keep bit 0
`alarms_update` builds `bits` from scratch but starts with `sched_alarms() &
ALARM_SCHED_MASK`, so the offline bits that `sched_offline()` in `sched.c` owns (0 analyzer,
5 VFD, 6 dosing pump) are not lost; `actions.c` keeps the same three bits when it writes the
HMI word. Everything else is OR-ed in from the inputs (turbidity latched or > 4.00, level
> 2200, level < 800, pump fault != 0, chlorine outside 0.50..1.00). State: 2 when latched,
3 when `!in->cl_valid`, 1 otherwise. Finally `if (out->alarms != bits) { out->alarms = bits;
sched_alarm_changed(); }` — without that call the HMI alarm bit waits for the next 1 s slot
and `offline-detected` / `turbidity-interlock` timing fails.

## Hint 6: chlorine PI — start at the base dose, clamp both ends
`control_chlorine` keeps `cl_integral` (float), `cl_last_us` and `cl_seen`. When `!in->cl_valid`:
set the integral to `CHLORINE_DOSE_FAILSAFE_ML_H`, clear `cl_seen`, set `cl_last_us = now_us`
and return 180 mL/h at once (that is the F2 fail-safe path). On the first valid call set
`cl_integral = CHLORINE_DOSE_BASE_ML_H` (190 mL/h). `error = (CHLORINE_TARGET_X100 -
cl_x100)/100.0f`, `kp_term = CHLORINE_PI_KP * error`, `integral += CHLORINE_PI_KI * error *
dt_s` with `dt_s` from `now_us - cl_last_us`. Anti-windup: if the candidate `integral +
kp_term` is above 400 while `error > 0` (or below 0 while `error < 0`), keep the old
integral. Clamp the integral to 0..400 and output the rounded candidate clamped to 0..400.

## Hint 7: the mistakes each TODO gets wrong most easily
- `control_level`: using `<=` / `>=` or forgetting `level_valid`; keeping `pump_run` in `out`
  instead of a static; forgetting the overtemp stop or using 100 % speed.
- `control_chlorine`: computing `dt` on calls where the value did not change (analyses every
  200 ms) and not resetting `cl_last_us` after the failsafe; starting the integral at 0 (the
  dose then takes seconds to climb and chlorine dips); forgetting anti-windup so the dose
  sticks at 400 after a low reading; returning without writing `out->dose_ml_h` on the
  invalid path.
- `interlock_turbidity`: reopening on the same call the storm starts (missing latch);
  measuring the 2 s from the first sub-2.00 reading that was seen *during* the storm; using
  `calm_since_us == 0` as a valid time (a first call at `now_us == 0` is OK because the run
  starts at ~0.1 s).
- `alarms_update`: resetting `out->alarms = 0` and dropping bit 0; calling
  `sched_alarm_changed()` on every call (not wrong but noisy) or never; setting bit 1 only
  from `in->turb_x100 > 400` so the alarm clears as soon as readings drop below 4.00 while
  the valve is still latched for 2 s.
- touching `sched.c`, `transact.c`, `actions.c` or `bus_uart.c`: they already implement
  retries, timeouts, the 3.5-character silence, the poll periods, the HMI write and the
  heartbeat. Changing the HMI write or the poll table breaks the bus checks.

## Hint 8: check the dangerous corners before you submit
After your change run once and look at: `chlorine-band` (the morning peak 8..16 s needs the
PI to climb to ~310 mL/h, 100 % in-band after 8 s in the reference), `level-band` (the pump
on near 1200 mm, off at 1800 mm; level 1152..1855 mm in the reference), `turbidity-interlock`
(close ~130 ms after the first > 4.00 reading, reopen after two quiet seconds),
`pump-cycling` (2 starts, no overtemp) and `hmi-heartbeat` (still 0 ms off). If `scada-mirror`
or `poll-period` breaks, you changed the bus layer rather than `control.c`.