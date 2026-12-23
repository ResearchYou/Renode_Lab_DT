# Journal of Sofia Martins

## Block 1, before run 1 (~min 0-8)
Just sat down and read everything once. This is the new PLC for the Valea Rece water plant.
I wrote down the terms I did not know / that are used without a definition in the statement:
- defined in the glossary: VFD, HMI, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT, scripted gaps.
- NOT defined clearly: PID (I know PI from control theory, PID probably P+I+D? not used),
  PLC (I assume programmable logic controller), clearwell tank (I think the storage tank?),
  RS-485 (a serial bus, like the CAN of the lab, I assume), Zephyr and Renode (the emulator /
  RTOS mention in renode/README.md - I have never used either), "coil"/"holding register"
  (Modbus words, I assume coil = on/off bit, holding = 16-bit setting).
- Abbreviation "ml/h" = millilitres per hour, "L/min" litres per minute, "mg/L" milligrams
  per litre, "mm" millimetres. "X100" means the register value is the physical value times 100.

What the firmware has to do (my summary):
1. control_level: hysteresis. level < 1200 mm -> pump ON at 70 %; level > 1800 mm -> OFF 0 %;
   between -> keep state. Overtemp (FAULT_CODE == 3) -> stop; stop clears the state; can only
   restart below 1200 with fault no longer 3. Safe default off/0.
   Note: 70 % not 100 % because >90 % for 10 s overheats the motor.
2. control_chlorine: PI toward 0.80 mg/L. In x100 units target = 80, measurement = cl_x100,
   error e = (80 - cl_x100)/100 mg/L.
   u = Kp*e + I, Kp = 8.0 (mL/h per mg/L), dI/dt = Ki*e, Ki = 12.0 (mL/h per mg/L per s).
   I starts at 190 mL/h (base dose). Clamp u to [0, 400]. Anti-windup while saturated.
   If cl_valid == false: return 180 and set I = 180, do not integrate; the first valid call
   after that has dt = 0 (starts from I = 180).
   The exact anti-windup method is not specified ("stop the integrator from winding up while
   the output is saturated") - I know conditional integration (only integrate when not
   saturated or when the error drives back out of saturation).
3. interlock_turbidity: valve closed if turb > 400 (4.00 NTU); reopen only after valid
   reading < 200 (2.00 NTU) continuously for 2 s = 2 000 000 us; any reading >= 200 restarts
   the 2 s timer. Invalid reading: keep valve state and restart the timer. Starts open.
   interlock_storm() returns true while latched closed.
4. alarms_update: bits 0,5,6 from sched_alarms() & ALARM_SCHED_MASK; bit1 turb high during
   storm interlock / >400; bit2 level >2200 valid; bit3 level <800 valid; bit4 cl valid and
   outside [50,100]; bit5 pump_valid && motor_fault != 0; state 2 if storm, else 3 if
   analyzer not valid, else 1. Call sched_alarm_changed() on alarm word change.

Ambiguities I noted (will not guess if stuck, maybe hint):
- "state 3 when the analyzer is not valid": is that !in->cl_valid or !sched_online(UNIT_ANALYZER)? I think !in->cl_valid.
- level invalid: statement says valid when level_valid but not what to do when invalid.
  I will use the safe default (pump off) if invalid.
- bit 5 is mentioned twice (sched VFD offline, and pump fault code != 0). registers.h says
  actions ORs sched's bit 5, so the comment in actions.c seems to handle it.

First, as "Where to start" says, run the untouched starter once and read the FAIL lines.

## Block 1, after run 1 (~min 14)
Doing: ran the untouched starter.
Expect: bus/ Modbus checks green, plant checks red (as problem.md says).
Result: exactly the predicted FAILs: level-band (tank goes dry, level 0 mm, 67 samples
  overflow/dry), dose-response (dose stays 180), turbidity-interlock (no close, no bit 1),
  alarm-word (state 0 instead of 1). All bus, timing, fault and pump-cycling checks PASS.
  I notice the starter keeps the pump at 60 % and the tank still empties: so 60 % inflow is
  less than the outflow. The problem says use 70 %, that should give more inflow.
Feeling: confidence 3/5 (the hard bus part works already, only control.c stubs left),
  frustration 1/5 (English is formal but understandable; only the undefined terms slowed me).
Next: implement control_level with a static bool state (hysteresis + overtemp stop + safe
  off when level invalid), then run again to check step 2.

## Block 1, before run 2 (~min 17)
Doing: implemented control_level in control.c with static bool pump_on reset in
  control_init(). If level invalid -> state off, 0 % (safe default). If pump_valid and
  motor_fault == VFD_FAULT_OVERTEMP -> state off, 0 % (this clears the hysteresis state).
  Else level < 1200 -> on; level > 1800 -> off; between keep state. Output 70 % when on.
Expect: level-band should pass now, pump starts <= 6, no overtemp; other plant checks still
  fail because chlorine/interlock/alarms are still stubs.
Feeling: confidence 3/5, a bit worried about invalid level clearing state during boot.

## Block 1, after run 2 (~min 25)
Result: level-band PASS, level 1152..1474 mm, 0 out of band, 0 overflow/dry, pump starts 2,
  overtemp 0. The core bus checks still pass. Chlorine-band changed from PASS to FAIL (69 %)
  only because before the tank ran dry and now the outflow/level is realistic; the stub dose
  is fixed at 180 so it drifts when the demand steps at 17 s. That makes sense (even if it
  looks strange that fixing one thing "breaks" another).
Feeling: confidence 4/5, satisfied with control_level. A little tired after two runs.
Next block: implement interlock_turbidity and alarms_update (step 3), then chlorine PI.
BLOCK DONE

## Block 2, before run 3 (~min 38)
Doing: implemented interlock_turbidity and alarms_update. Interlock: invalid reading resets
  the 2 s timer and keeps the latch; > 4.00 NTU closes and resets the timer; while closed,
  < 2.00 NTU lets the timer run and reopens after 2 000 000 us, >= 2.00 NTU resets it.
  alarms_update: bits 0/5/6 from sched_alarms() & ALARM_SCHED_MASK, bit 1 storm or >4.00 NTU,
  bit 2 >2200, bit 3 <800, bit 4 valid and outside 50..100, bit 5 pump_valid && fault != 0;
  state 2 storm, else 3 if !cl_valid, else 1; sched_alarm_changed() when word changes.
Expect: turbidity-interlock and alarm-word should pass (or only the chlorine out-of-band
  bit might be wrong timing until PI is done). Chlorine checks still fail (stub 180).
Feeling: confidence 3/5. I am not 100 % sure "analyzer not valid" for state 3 means
  !in->cl_valid; I used that because it is the only "valid" flag the control inputs have
  for the analyzer. Let us see what the check says.

## Block 2, after run 3 (~min 50)
Result: 31/33 checks PASS. turbidity-interlock PASS (close 139 ms after >4 NTU, reopen
  25.98 s, bit 1 set), alarm-word PASS (33 HMI samples match), chlorine-band PASS in this
  run only by luck of the fixed 180, but dose-response FAIL (dose stays 180). All bus/fault
  checks still pass.
Feeling: confidence 4/5, relieved that my interpretation of state 3 (!cl_valid) and the
  alarm bit 5 sharing was accepted. Still need the PI; that is the last main piece.
Next block: control_chlorine PI with anti-windup and fail-safe path.
BLOCK DONE

## Block 3, before run 4 (~min 85)
Doing: wrote the chlorine PI. Equation again: e = (80 - cl_x100)/100 [mg/L];
  u = Kp*e + I, dI/dt = Ki*e with Kp = 8 mL/h per mg/L, Ki = 12 mL/h per mg/L per s.
  I starts at 190. dt = (now - last)/1e6 s, only when cl_was_valid; first valid call dt=0.
  Anti-windup: only accept the new integrator if not saturated, or if the error pulls back
  out of saturation. If !cl_valid: I = 180, return 180 immediately, cl_was_valid=false.
  Clamp u to 0..400 and round to nearest integer.
Expect: dose-response PASS (dose rises >= 20 mL/h after 17 s), chlorine-band PASS,
  failsafe-dose still PASS, all other checks unchanged (33/33 maybe).
Feeling: confidence 3/5. The gains look small to me for a 120 mL/h demand step; let us see
  if the formula with the given Kp/Ki actually keeps the band.

## Block 3, after run 4 (~min 92)
Result: 33/33 PASS. chlorine-band 100 % in 0.50..1.00 after 8 s, 0 over 1.50, low run 0.0 s;
  dose-response PASS (190 before 17 s, peak 215, rise 25 mL/h >= 20); failsafe-dose PASS.
  Every bus, timing, fault and safety check still green, pump 2 starts, overtemp 0.
Feeling: confidence 5/5, very happy it passed on the first PI run and without a hint. I
  still think Kp = 8 and Ki = 12 are quite gentle (the peak rise is only 25 mL/h while the
  statement says the peak needs ~310 mL/h); if the check were stricter it might not hold the
  band, but with the given gains and clamps it passed all the checks.
Next: the lab is solved; nothing left to change. Ready to write feedback.json.
BLOCK DONE