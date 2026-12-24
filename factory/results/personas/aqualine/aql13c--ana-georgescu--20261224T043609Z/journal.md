# Journal of Ana Georgescu

## Block 1, start (~min 3)
Read problem.md once, then renode/README.md and the starter sources (control.c/h, actions.c, sched.c, registers.h, test_control.c). Starter is clean: bus/Modbus/transaction layer done, four stubs in control.c.

Implemented all four functions in control.c:
- control_level: hysteresis state + overtemp stop that clears the state; invalid level holds state.
- control_chlorine: PI in 0.01 mg/L units, dt from now_us, integrator reset to 190 on first valid call/after an invalid gap, anti-windup per spec, 180 fail-safe held while invalid.
- interlock_turbidity: >400 closes and latches; <200 starts 2 s timer; >=200 restarts it; invalid holds latch and restarts timer.
- alarms_update: sched bits preserved, bits 1..5 per spec, state 2/3/1, sched_alarm_changed on change.

Realism notes before the run:
- The spec is very prescriptive (exact anti-windup wording, exact 190/180 constants), which reads more like a transcription exercise than a plant spec. Fine for a hackathon, but students will be graded on reading carefully, not on control design.
- The worked examples say "one second later", but control_cycle() runs on every poll reply (several times a second), so the real loop needs dt = time since previous call. A student who hardcodes dt=1 would fail the band check.
- "settled 19..25 s mean is 0.61" vs target 0.80 in the statement is confusing until you see the plant model; my PI drives ~0.61 for target 80, which suggests the plant residual transfer has an offset/gain relative to the stated target. Mentor note: explain that the analyzer residual is not 1:1 with the setpoint.

## Block 1, run 1 (~min 12)
Run: `check` -> all 5 sample tests pass. `run-twin` -> 33/33 PASS on first try.
Key numbers: chlorine 91% in band, settled mean 61.0 x100, dose rise 23 mL/h (need 20, margin is thin — a slightly different Kp/Ki or call timing could make this flaky), valve close 118 ms, F2 dose returns 180 within 1 s, alarm-word 34/34 samples match.
Feeling: satisfied 5/5, slightly suspicious of dose-response's 23 vs 20 margin and of failsafe's first sample at 9.00 s still being 199 (expected only after the retry chain marks the analyzer offline at ~9.84 s — acceptable under the 1 s allowance).
Next: nothing failing; done. What mentors must explain: the dt semantics in the multi-rate control_cycle, rounding of the PI output, the anti-windup rule, and the 0.61-vs-0.80 settled residual.

BLOCK DONE