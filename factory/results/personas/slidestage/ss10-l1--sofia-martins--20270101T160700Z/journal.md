# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully, twice. Terms I checked: "STAMP", "END", "tick" (1 to 10 us), "soft limit" (+/-25,000 um), "pure function" (only its arguments). "um" is written for micrometres. I do not know zephyr/renode/CAN; I will stay with the formulas in the statement.

Equations I wrote down before coding:
- steps from um: sign(um) * floor((|um|*16 + 83) / 166). Ties away from zero. The statement gives the exact formula, so I copy it.
- um from steps: sign(s) * floor((|s|*166 + 8) / 16). Example 4 -> 42, -4 -> -42.
- ramp length: (v1^2 - v0^2)/(2a), floor, 0 if v1<=v0.
- shape: r = ramp_steps(v0,vmax,a). If r>0 and total>=2r: r / total-2r / r, v_peak=vmax. Else up=down=floor(total/2), cruise=total mod 2, v_peak=floor(sqrt(v0^2+2a*up)).
- interval: up/down k=n or total-1-n, nearest of (sqrt(v0^2+2a(k+1))-sqrt(v0^2+2ak))/a*1e6, at least 1; cruise nearest of 1e6/v_peak.

I rewrote the interval formula to avoid subtracting two close square roots: (sqrt(X)-sqrt(Y))/a*1e6 = 2e6/(sqrt(X)+sqrt(Y)). I use integer sqrt on values scaled by 2^20 and round the final division, because I do not want to depend on libm in the firmware. Expectation: host sample suite should pass. Let me run `check` first (no twin run used).

## Block 1, after check (~min 39)
Result: I first hit the typing allowance (63 lines, allowance 60) and had to delete comments and blank lines before `check` would start. That cost time: the block says 59 typed lines and 39.3 minutes of session time. I did not expect writing the five pure functions to eat almost two blocks' worth of time; I wrote them in my usual careful style with an integer square root helper.
`check` result: 24 cases, 24 passed, 0 failed. So `host-tests` should be green. I am relieved but also aware I spent nearly 40 minutes on this part.
Feeling: confidence 4/5 on the maths, frustration 2/5 about the line allowance. Next: in the next block I need `slidestage.c`: set TIM2 to 1 us, answer refused/zero moves, then the timer interrupt step loop. I also need to be much more economical with typed lines.
BLOCK DONE

## Block 2, start (~min 39)
Now the target side in `slidestage.c`. I will be economical with typed lines this time.
Plan before coding:
- TIM2 at 0x40000000: prescaler 83 -> 1 us tick, ARR = interval - 1, update interrupt. IRQ is 28 for TIM2 on STM32F4. Enable TIM2 clock in RCC APB1ENR bit 0.
- In the timer ISR: clear update flag, emit a rising STEP pulse (low then high), advance step index. If more steps, set ARR to `ss_interval_us(idx, ...) - 1`; else stop the timer (CR1=0) and give a semaphore.
- Wait before first pulse: timer's first update fires one `ss_interval_us(0)` after start, which is the interval from ENABLE rising. Enable ENABLE after DIR, start the timer.
- Reversal pause: if there was a previous move and direction differs, `k_sleep(K_MSEC(20))` before DIR/ENABLE (ticks are 2000 Hz, so 20 ms = 40 ticks).
- Refused if |x|>25000, answer current pos. If target rounds to current pos, answer done immediately. Otherwise move, then disable ENABLE, update pos, answer done with `ss_steps_to_um(pos)`.
- Main sleeps on semaphore while ISR steps; should keep idle high.
Expect: build maybe reveals a register/IRQ typo; if it builds, answers/position/no-loss/enable/deadline/idle hopefully green. I expect possible bugs in reversal tracking or timer setup. Running the twin now (run 1).

## Block 2, after run 1 (~min 77)
Result: build passed on the first try. 25 of 25 points, 13 of 13 checks: host 114/114, answers, position, reported, no-loss, enable, soft-limit, pause, deadline and idle all passed. Typing was 56 lines and the block cost 37.3 minutes, still over the 20-minute block pace, so the session is at about 77 minutes of 180.
Feeling: confidence 5/5, very relieved. The timer registers and the reversal pause worked as planned on the first run. I did not need a hint or another run.
Next: write feedback.json when the harness gives its schema. The lab is passed.
BLOCK DONE

