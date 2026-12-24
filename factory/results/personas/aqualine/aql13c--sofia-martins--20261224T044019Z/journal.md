# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and registers.h carefully. My notes on the wording:
- VFD = the intake pump motor controller, HMI = operator panel, PLC = our board. RTU/PDU/FC are Modbus framing terms; the starter already handles all of that in modbus.c/transact.c/sched.c, so I only edit control.c.
- `_x100` means value in 0.01 units (Cl 0.80 mg/L = 80). All thresholds in control.h are in those units.
- Hysteresis (from control theory): pump on when level < 1200 mm, off when > 1800 mm, remember state in between.
- PI: u = integral + Kp*e, e = (80 - cl_x100)/100 mg/L, Kp = 8.0, Ki = 12.0. Integrator starts at 190, dt = 0 on first valid call; anti-windup if candidate saturates on the side of the error.
- Turbidity latch: close above 4.00 NTU, reopen only after < 2.00 NTU for 2 s; reset timer on invalid or >= 2.00.
- Alarms: keep sched bits 0/5/6; state 2 storm, 3 when cl invalid, else 1.
Feeling: confidence 3/5, the maths is clear but bit masks and static state in C make me nervous. Next: write control.c.

## Block 1, check 1 (~min 12)
Wrote all four functions in control.c (level hysteresis with overtemp clearing the latch; PI with base 190, dt=0 on first valid/after invalid, anti-windup, 180 fail-safe; turbidity latch with 2 s calm timer reset on invalid; alarms keeping sched bits and state priority storm>degraded>normal).
Result: `check` passes all 5 control sample tests and test_modbus.
Feeling: confidence 4/5, relieved the sample numbers came out 192 and 194 as I calculated. Next: run the twin to see the plant checks.

## Block 1, run 1 (~min 15)
Result: all 33 checks PASS on the first twin run. Level 1152..1849 mm, chlorine 91% in band and settled at 0.61 mg/L, valve closes 118 ms after >4 NTU and reopens at 26.02 s after 2 s below 2 NTU, alarm word matches 34/34 samples, 2 pump starts, overtemp 0.
Feeling: confidence 5/5, very happy and a bit surprised. The two things I checked most carefully were the anti-windup condition and resetting dt on the invalid->valid transition; both show up in failsafe-dose and dose-response passing. The only wording that slowed me down was "candidate output ... would exceed 400 while error > 0" in the anti-windup sentence, which I re-read three times before coding it exactly as written. Also "bit 5 is shared" in registers.h vs "bit 5 pump fault" in the task took a moment, but keeping sched_alarms() & ALARM_SCHED_MASK resolved it.
Next: nothing failing; session done early.
BLOCK DONE

