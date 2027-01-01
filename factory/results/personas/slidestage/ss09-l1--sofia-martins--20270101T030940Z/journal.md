# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and renode/README.md. Level 1 is x only, move to a target in um, convert to steps, no lost steps, report true position. The statement gives exact formulas for the pure functions, so I will start there as "Where to start" says.

Equations I wrote down first:
- um -> steps: sign(um)*floor((abs(um)*16 + 83)/(2*83)). Example 10 -> floor(163/166)=0? Wait: (10*16+83)=243; 243/166=1 -> 1. Good.
- steps -> um: sign(s)*floor((abs(s)*166 + 8)/(16)). Example 4 -> (664+8)/16=42.
- ramp: if v1>v0: floor((v1^2-v0^2)/(2a)), else 0.
- shape: r=ramp_steps(v0,vmax,a); if r>0 && total>=2r trapezoid, else triangle with n_up=n_down=floor(total/2), n_cruise=total%2, v_peak=floor(sqrt(v0^2+2a*n_up)). total 0 -> counts 0, v_peak=v0.
- interval: n in total: up k=n or down k=total-1-n for the first and last halves. For a step from speed v_k to v_{k+1}, time = (sqrt(v0^2+2a(k+1))-sqrt(v0^2+2ak))/a * 1e6 us. Cruise = 1e6/v_peak.

Words I had to look up in the statement: "REST"? no. "tick" is defined (timer count 1-10 us). "um" is written everywhere instead of µm; I assume micrometres from the story. "Zephyr" and "Renode" only appear in the given files/README and are explained there as the RTOS and emulator. "SS_" constants in ss.h are clear.

I am not confident with C pointers and structs, but ss_move_shape receives `struct ss_shape *out`; I will write `out->n_up` carefully. Also need to include math for sqrt; the statement says include standard headers in ss_pure.c, so `math.h` is allowed, and link with -lm? Let me check tests/run.sh first.

Result: conversions, ramp and shape pass all 21 sample cases. The interval function is still the stub, so 3 interval cases fail as expected. I used int64_t for the conversions so the multiplication does not overflow. I wrote ss_ramp_steps before ss_move_shape so I could call it. The struct pointer syntax worked on the first try.
Feeling: confidence 4/5, satisfaction 4/5. The formula part is fine; C plumbing still makes me double-check every line.
Next: write ss_interval_us with the sqrt difference formula and run the check again.
BLOCK DONE

## Block 2, start (~min 20)
Continuing with ss_interval_us. For step n in 0..total-1:
- if n < n_up: ramp index k = n;
- else if n >= n_up + n_cruise: on the down ramp, k = total - 1 - n;
- else cruise: 1e6 / v_peak.
For a ramp step: (sqrt(v0^2 + 2a(k+1)) - sqrt(v0^2 + 2ak)) / a * 1e6, rounded to nearest, minimum 1. I will use double sqrt and floor(x + 0.5).

Result: `check` says 24 cases, 24 passed, 0 failed. host-tests should be green now.
Then I started `slidestage.c`. I do not know Zephyr timers well, but the statement says (R15) a "thread per step accepted", so I will not write the TIM2 interrupt at first: `ss_move` can wait for each step with `k_busy_wait` from the Zephyr kernel header. I am not 100% sure the timing will be accurate enough, so this is a hypothesis; the twin run will tell me. I put in `ss_start`, the soft-limit refusal (no pulse), the zero-move immediate `done`, and the two state variables `pos_steps` and `last_dir`. The motion loop is not written yet; it still answers `done` without moving.
Feeling: confidence 3/5: the pure part is done, the C/Zephyr part is new to me. I worry that busy waiting is not the "timer interrupt" the hints talk about, but the rules explicitly allow a thread per step.
Next: add the direction, ENABLE, reversal pause, interval loop, and run the twin.
BLOCK DONE

## Block 3, run 1 (~min 45)
Doing: filled in the motion loop in slidestage.c. DIR follows the sign of target - pos_steps; ENABLE high; if direction reversed from last_dir, wait 20 ms; for step n, wait ss_interval_us(n) (subtracting the 50 us I keep STEP high), pulse high 50 us, low; update pos_steps; ENABLE low; answer done with ss_steps_to_um(pos_steps). I chose 50 us high because the rotor only looks at the rising edge and I want the model to be sure to see the pin high.
Expect: build succeeds, host-tests green (pure functions already pass). I hope position/reported/pause/deadline are green. I am not sure about no-loss: my first interval is measured after ENABLE goes high, as the statement says, and spacing should be the sqrt formula from ss_interval_us.
Feeling: nervous, confidence 2/5. k_busy_wait may not be accurate or may be too slow in the emulator.

Result: 23 of 23 points, all 12 checks PASS on the first twin run. host-tests 114/114 cases right. The run took 128 s of emulator CPU time (budget 410 s), so the busy-wait thread-per-step design was accepted. No lost steps, enable, soft limits, pause, deadline all green. I was not expecting it to work first time; my doubts about k_busy_wait accuracy were unfounded because the rotor tolerance covers the small interval rounding.
Feeling: confidence 5/5, very relieved and happy. I understand the link now: the interval table is the time between consecutive rising edges from the kinematics v^2 = v0^2 + 2 a k.
Next: the lab is passed. Ready for the feedback questions.
BLOCK DONE

