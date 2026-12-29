# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the starter files. Wording I had to look up or that is not defined:
- "Zephyr", "Renode", "RTOS", "devicetree overlay": not explained in problem.md (I only know the lab sheet says Zephyr 4.4.1).
- "permille": not defined; I infer from `SC_DUTY_MAX 1000` and `sc_bridge` refusing duty outside 0..1000 that permille = thousandths (0..1000).
- "Hall code A + 2B + 4C": the meaning of the three signals A,B,C is not explained, only the numbering. I will trust the given forward sequence 5,1,3,2,6,4.
- "rpm": never spelled out in the statement, but worked examples fix the formula.
- "L2" in sc_pure.h: probably level 2, the later lab; comment says L2.
- "0x50000000 plant registers" is in renode/README, not needed if I use sc_* calls.

Math first, as usual.
1) sc_commutate: forward table from the worked examples and test list:
code 5->(0,1), 1->(0,2), 3->(1,2), 2->(1,0), 6->(2,0), 4->(2,1).
Negative dir swaps (hi,lo): code 3,-1 -> (2,1). Codes 0,7 -> false.
2) sc_rpm: 12 edges per turn. If edge period is T_us, turns/s = 1/(12*T_us*1e-6), rpm = 60/(12*T_us*1e-6) = 5e6/T_us.
Check worked examples: 5e6/1000=5000; 5e6/2500=2000; 5e6/20000=250. The second argument is the time since the last edge; when it is larger than the stored period (no new edge yet) the speed estimate decays: use max(period, since). Divides by zero guard if both zero.
3) sc_pi_step: error e = target - rpm; if hold, return 0 duty and leave integ unchanged (host test "held keeps the integral" wants duty 0: want_sign=0 only accepts d==0). Else integ += e; duty = clamp(kp*e + ki*integ, 0, 1000). Positive error must give duty>0, negative error must give 0 (test want_sign=-1 accepts only d==0).
Expected: host tests pass after I write sc_pure.c.
Did: wrote sc_pure.c (tables for commutation, sc_rpm with max(period,since), PI with e=target-rpm, integ+=e, duty=clamp(e/8+integ/4000), hold returns 0 and keeps integ). Ran `check`.
Result: 16 of 16 host cases passed. Two compiler warnings about unused level-2 helpers in the test file (not my code).
Feeling: confidence 4/5, frustration 1/5. The pure part matched the worked examples cleanly.
Next: write steadycut.c. First I need to think through the unit of speed and the sign for reverse; I am still unsure whether sc_pi_step should get |target| in the app, because the host case with target=-100000 and rpm=0 gives duty 0, which would never start a reverse motor. So I will control on magnitudes and use the sign only for commutation order.
## Block 2, before first run (~min 30)
Did: changed sc_rpm to return 0 when period_us==0 (no edge yet means no speed estimate, not a huge value from since). Wrote steadycut.c: 1 ms sleep loop, command number tracking, bridge off until first nonzero command, direction = sign(rpm), control on |target| and |measured| (since the host case shows negative target gives duty 0), Hall callback updates edge period and commutates immediately with current duty, stop turns bridge off and resets integral/period, anti-windup undoes the integration step when duty is saturated.
Also had to shorten the code twice because typing-left said 69 > 60-line allowance; now 49.
Ambiguity: "from 0.7 s after a command" — I assume the 10 ms speed windows are judged after that delay, so control bandwidth can be moderate. "direction" in sc_commutate: I treat dir<0 as reverse, dir>=0 as forward.
Expect: build and host tests pass; maybe speed-band or overshoot needs gain tuning.
Feeling: confidence 2/5 on the gains, 4/5 on protocol. Frustration 2/5 at the typing allowance counting rewritten lines.
Next: run `check`, then `run-twin` and read which check fails first.
Run 1 (seed 1769820665): build, host, trusted, complete, idle (2%), no-start, stop, overshoot PASS. FAIL commutation (wrong pattern 1094 us > 200 us) and speed-band (worst 10 ms mean error 29.28% > 10%).
Reading motor.log:
1) Commutation: every sc_bridge call writes the three duty registers before changing the enable bits. While the old pair is still enabled, a new duty lands on an old phase, so the model logs a wrong pattern for ~1-5 us per edge; with ~200+ edges that sums to 1094 us. Fix: call sc_bridge_off() before sc_bridge() so the bridge is off while duties change; enable bits are written last inside sc_bridge.
2) Speed: at 0.7 s after -4700 rpm (target 492 rad/s) speed was only 362 rad/s (duty ~456 permille); at 1.4 s still 407 rad/s. The integral gain 1/4000 is too slow. Model estimate from log: acceleration ~3.35 rad/s^2 per permille, time constant ~317 ms, DC gain ~10.2 rpm/permille. Cancelling the plant pole with the PI zero needs Ki = Kp/tau; I pick Kp=1/4 and Ki=1/1250, giving first-order closed loop tau ~124 ms, so 0.7 s is ~5.6 tau (no overshoot in the linear model).
Expect: commutation wrong time near 0 us; speed-band within 10%.
Feeling: confidence 3/5, frustration 2/5. The log was informative once I found the intermediate B lines.
Run 2 (seed 1013141009): speed-band now PASS (13/16). Commutation still FAIL 1091 us.
Reading motor.log again: all B lines are right except ONE line, 1537629 B 5 0 2619 0 (en=5 but duty on phase B). Around 1537620 H 6 happened 1 us after the 1 ms tick started, between its sc_bridge_off() and sc_bridge(). The Hall callback preempted the tick, commutated for code 6 (en=5, duty A), then the tick resumed and wrote its stale pair for code 4 (en=6, duty B) with the new duty. It stayed wrong until the next 1 ms tick, ~1093 us — that is the whole 1091 us.
Fix: wrap the tick's g_duty write + drive(sc_hall()) in irq_lock()/irq_unlock() so the Hall callback cannot interleave with the pair selection. (sc.h says the callback is in interrupt context; I did not know this nesting rule before, I learned it from this log.)
Expect: commutation wrong time drops to just interrupt latency (probably under 200 us? uncertain).
Feeling: confidence 2/5 on the 200 us limit, 4/5 that the 1 ms bug is fixed. Frustration 3/5 because the report only says total wrong us, not the time.
Run 3 (seed 978861355): ALL 10 checks PASS, 16/16 points. Commutation fixed by the irq_lock around the tick's duty/pair write. Done.
Summary of what helped and what was unclear (for feedback):
- Clear once read carefully: the forward sequence and worked examples for sc_commutate and sc_rpm; the 0..1000 duty range.
- Undefined or unexplained terms: "permille", "Zephyr", "Renode", "RTOS", "devicetree overlay", "L2", "in interrupt context" / why preemption matters. The report's "wrong pattern ... is 1091 us" does not say whether it is a total or a longest interval and gives no time to look at, even though the statement says a failing check names the time to look for in motor.log; I had to find 1537629 myself by scanning B lines.
- Host case "held keeps the integral" expects duty 0 when hold=true, but the statement only says hold keeps integ unchanged; I inferred duty 0 from the test's want_sign=0.
- The host negative-error case requires duty 0 for target=-100000, so the app has to control on |target|; the statement does not mention this.
- Typing allowance counted rewritten lines; shortening code after writing was necessary.
Feeling now: confidence 5/5, satisfaction high, still think the statement should define its jargon and give the time of the failing interval.
BLOCK DONE

