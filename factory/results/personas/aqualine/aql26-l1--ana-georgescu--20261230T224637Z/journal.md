# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely once, then control.h/control.c/registers.h/actions.c and the
sample test. The starter is a normal Modbus master + scheduler; only the four control
functions are stubs. No Renode experience needed for this part.

Implemented all four in control.c in one go:
- control_level: static pump_on, hysteresis 1200/1800, valid-only, overtemp off.
- control_chlorine: PI with reset to 190 on first valid after invalid, dt from now_us,
  anti-windup when saturated in the error direction, clamp 0..400, lround.
- interlock_turbidity: static latch, calm timer restarts on >=2.00 NTU or invalid.
- alarms_update: sched bits masked in, bit1 from latch, bits 2-5 from readings, state
  2/3/1, sched_alarm_changed only on change.

Ran `check`: test_modbus and all five control sample tests PASS on the first try.
Typing: 124 lines, block costs 31 min (over the 80-line pace, my fault for writing the
whole file at once). Note for mentors: the task is very clearly specified; an
experienced embedded C dev should finish the functions in ~10 minutes.

Expect: twin run should pass all 30 checks. I will run it next block.

## Block 2, run 1 (~min 31)
Ran the twin. All 47 points, first try.

## Mentor notes / realism review (end of session)
Solved in ~35 min of clock time (~10 min of actual work), 1 twin run, 0 hints.
- Realism: good. Modbus RTU master, 200 ms/500 ms/1 s polling, retries and offline
  probes look like a real plant PLC. Things that differ from real hardware:
  - The "analyzer silent" F2 only lasts 3 s and the probe chain recovers immediately;
    on a real RS-485 bus a dead analyzer usually needs a power cycle, and other units
    would see more collisions/timeouts during the retry chain.
  - The VFD reports FAULT_CODE 3 while the pump is running and the PLC must stop it,
    but on real hardware the VFD itself trips and needs a reset/fault-acknowledge
    coil, not just RUN=0. The task's "after overtemp the pump stays off until level
    <1200" models this in the PLC, which is a bit unusual but safe.
  - The valve "reopens after 2 s below 2 NTU" is purely time based; real plants
    often require turbidity to also be valid and below a reset threshold plus an
    operator acknowledge for a storm interlock.
  - Bus utilization 18% and all mirrors within 0.3 s is plausible.
- What students will struggle with most:
  - Anti-windup condition (check next+prop against limits only when error pushes into
    saturation) and the reset of the integrator to base on every valid-after-invalid.
  - The storm calm timer restart on exactly 2.00 NTU (inclusive) and on invalid.
  - The interlock uses turb_valid (analyzer online), not STATUS valid; cl_valid does
    depend on STATUS. Easy to conflate.
  - alarms_update must keep sched bits (mask) and call sched_alarm_changed only when
    the word changes; bit 4 range is inclusive at 0.50 and 1.00.
- The specification is precise to the point where the sample tests give the exact
  expected numbers; good for a hackathon but low discovery difficulty for an
  experienced dev.

BLOCK DONE

