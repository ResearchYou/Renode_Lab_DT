# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, renode README, sc.h/sc_pure.h, sc_io.c, tests. Starter is two stubs.
Notes for mentors: sc_commutate table trivial; sc_rpm = 5e6/max(period,since) because 12 edges/rev
and 60 s/min. Host tests pin sc_pi_step's integ update exactly, so no anti-windup inside the pure
step; I clamp the app's integrator outside. Planned architecture: Hall ISR does commutation (edge
period measurement + sc_bridge), 1 ms thread does sleep + command check + PI speed loop, stop
turns bridge off. That should keep CPU idle >99%. Wrote both files.
Next: host suite via check.
Result: host suite 16/16 PASS (check-01.log). Note: typing charged 33.8 min for the block.
Next: run-twin once to see plant dynamics, tuning, and whether commutation/stop/no-start pass.
Feeling: confidence 4/5, frustration 1/5. Straightforward, but PI gains are blind until I see the motor model's response.

## Block 1, run 1 result (~min 34)
Run 1: 13/16, only speed-band failed (worst 29.45%). Motor log shows steady 3450 rpm at cmd 4600 with duty 461 permille: my integral clamp 40000 capped duty contribution at 312 permille. Plant gain from log ~7.1-7.5 rpm/permille; load 12->26 drops speed ~14% at fixed duty (needs ~40-80 permille more). Fix: feedforward duty = target*142/1000 (~1/7.05) + P err/20 + clamped integral trim +-180 permille, conditional anti-windup. Replaced sc_pi_step use in app (pure function unchanged for host tests).
Expect: speed-band within 10% from 0.7 s after steps/load; overshoot still under 8%.

## Block 1, run 2 result (~min 37)
Run 2 (new seed): speed-band PASS, overshoot FAIL 20.3% on raised 2200->3600. Motor log: trim integrator integrates during the whole large-error approach, adding ~100 permille (equilibrium 3600 reached with duty too high transiently). Fix: gate integral to |err|<300 rpm. Keeps load-step (droop ~177 rpm) integral active, but stops windup on large raised steps. First seed differed so tuning must not rely on one draw.
Expect: overshoot under 8%, speed-band still passes, load recovery still <0.7 s.

## Block 1, run 3 result (~min 40)
Run 3 (new seed): overshoot PASS, speed-band FAIL 15.21%. Log: after load drops 23->10 at cmd 3900, speed stays 4493 rpm (error -591); my |err|<300 gate froze the integrator so it could never trim the load drop. Fix: gate only positive error (err<300); negative error always integrates (also unwinds trim faster on overshoot/step-down).
Expect: both speed-band and overshoot pass across seeds; then finish block.

## Block 1, run 4 result (~min 44)
Run 4 (seed 1210263528): speed-band 55.31% and overshoot 8.91%. Findings:
- Seed tolerances change plant gain: this seed 526 permille gives 4514 rpm (~8.6 rpm/permille),
  earlier seed 312 permille gave 2194 (~7.0). My ff gain 1/7.04 overestimated duty -> 8.9% overshoot on start.
- Negative-error integration during the 4500->2200 step drove trim to -200 permille; then the
  positive-error gate (>300 rpm) froze it so 2200 settled at 1363 rpm (38% low).
Fix for next block: ff = target*115/1000 (under-drive for all observed gains, 8.6-9.1 rpm/permille);
freeze integrator only for 200 ms after a new command (use last_cmd_us), then normal PI with
conditional anti-windup and clamp +-200 permille. During freeze only ff+P runs, settling in ~7
closed-loop taus (~26 ms), no windup on start/step-down; load steps integrate immediately.
BLOCK DONE

## Block 2, run 5 (~min 37)
Testing the new controller: ff=115/1000, integrator frozen 200 ms after command, clamp +-200 permille.
Result: run 5 (seed 1638133653) PASS 16/16, 10/10 checks, verdict pass. Idle 2%, stop 875 us, commutation clean.
Mentor notes: the pure-function suite pins sc_pi_step's exact integral update but not gains; the real work is
anti-windup on the plant (seed motor gain varied ~7.0-8.6 rpm/permille, load drop 10->22 costs ~180 rpm).
Students will struggle with integral windup on the first saturating start and with the load step down
freezing a badly gated integrator. Real hardware note: Hall period at 1 us resolution gives clean rpm here;
the plant's instant duty-to-current response and zero cogging are more ideal than a real spindle. Also
sc_io.c's sc_bridge_off only clears enables and leaves duties; harmless with the model but on real TIM1
I would also zero the compare registers. API note: sc_bridge takes irq_lock each call and we call it from
the Hall ISR and thread under irq_lock; nested masking works on Zephyr but is worth teaching.
BLOCK DONE

