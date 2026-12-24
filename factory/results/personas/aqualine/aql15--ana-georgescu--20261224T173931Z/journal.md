# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, registers.h, control.h, actions.c and the sample tests. Starter is a clean Modbus master; only control.c is stubbed. Spec is precise enough to implement all four functions straight away. Things I notice as a realism check for the review: the "I2C-like" one-master RS-485 with 2 ms T3.5 is fine, but a 200 ms poll of the analyzer at 19200 baud (8E1, 11 bits/byte) leaves plenty of margin; `action_hmi_write` rebuilds the same heartbeat on a busy HMI, which is correct. One thing students will trip on: the alarm word has to OR scheduler bits 0/5/6 rather than overwrite, and bit 5 has two sources.

Plan: implement level hysteresis with overtemp clearing the latch, PI exactly as the anti-windup snippet in problem.md (float integrator, reset to 190 on first valid call and after invalid, 180 and hold while invalid), turbidity latch with 2 s timer restart on >=2.00 NTU or invalid, alarm word/state with change hook. Then run the native sample tests.

## Block 1, before run 1 (~min 44)
Implemented all four functions in control.c. `check` says test_modbus and all five control sample tests pass (175 changed lines, so this block costs 43.8 min — bigger than planned because I replaced the whole file; I'll keep edits tighter next block).
Expect: the four plant checks should go green; watch for chlorine settling/clamp and the storm timer corner cases in the twin report.
Feeling: confident 4/5, slight irritation 1/5 that the typing accounting counts the whole rewritten file.

## Block 1, after run 1 (~min 47)
Result: 43/43 points, all 27 twin checks pass on the first run, no hints, 1 run used. All five native control tests passed before the twin run.
Mentor notes / realism issues:
- Everything in the control spec is unambiguous, including the anti-windup pseudo-code; that is why a single pass works. Good for calibration, but strong students will finish in under 45 minutes. The hard part for students is careful reading, not embedded skill.
- Invalid level is represented as LEVEL_MM == 0 in actions.c. A true dry tank is also 0 mm; on real hardware a 4-20 mA loop would carry a separate fault/valid flag. Students may "fix" this by treating 0 as valid.
- The alarm word has two owners (sched.c offline bits 0/5/6 and control.c); the OR must be preserved in both control_cycle and action_hmi_write. This is the easiest place to break bit 0/6.
- Overtemp F6 reports fault code 3 while the pump is running; the starter's `pump_written = false` forces a rewrite of speed 0 and then RUN off. That is realistic enough, but the flat 10 s at >90 % model is simplified.
- Transport delay 0.2 virtual s = 12 plant seconds, yet the PI runs every 200 ms and is expected to settle in 2.5 s of virtual time; the gain units look tuned to wall/virtual time, not plant minutes. Worth telling mentors that "1 s = 1 plant minute" is only a story for the dynamics, not for the PI integral.
What students will struggle with: anti-windup discard-vs-clamp ordering, dt reset on first valid call after outage (190 base with dt=0), restart of the 2 s calm timer on an invalid reading, and keeping the alarm-word scheduler bits.
Feeling: satisfied 5/5, realism 3/5. Session solved; stopping here.

BLOCK DONE