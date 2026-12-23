# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first: main.c, actions.c, control.c, modbus.c, sched.c, registers.h and renode/README.md.
The Modbus/CRC/scheduler layers are already done (looks reasonable, interrupt ring + retry logic).
The four stubs in control.c are what matters. Skimmed problem.md afterwards: level hysteresis,
chlorine PI, turbidity latch, alarm word/state. Feels like a straightforward control task, no
Zephyr API needed beyond what is already there. I'll write all four in one go before running,
like usual.

## Block 1, before run 1 (~min 12)
Wrote all four functions plus control_init in firmware/src/control.c:
- level: bool pump_running, on <1200 at 70 %, off >1800, overtemp clears state;
- chlorine: integrator starts at 190, dt from now_us, first valid dt=0, invalid forces 180 and holds,
  clamped 0..400 with conditional anti-windup;
- turbidity: latched above 4.00, reopens after 2 s valid <2.00, invalid restarts timer;
- alarms: merge sched mask, bits 1..5, state 2/3/1, ping sched_alarm_changed on change.
Expect: level-band, chlorine-band, turbidity-interlock, failsafe-dose, alarm-word should pass.
Feeling: confidence 4/5. Next: run-twin.

## Block 1, after run 1 (~min 26)
Result: 33/33 points, all checks PASS on the first run. Level 1152..1848 mm, chlorine 100% in band,
dose rose 190 -> 215 mL/h after the 17 s step, valve closed in 119 ms and reopened at 26.01 s,
fail-safe 180 mL/h during F2, 2 pump starts, 0 overtemp, 15.3% bus utilization.
Feeling: confidence 5/5, satisfied. The starter's Modbus/scheduler code carried most of the bus
faults; the control part was textbook once the spec was read. One 1 s scada-mirror sample at t=1 s
was slightly off on flow (transient at boot) but still within the 90% threshold.
Next: nothing left to fix; done.
BLOCK DONE