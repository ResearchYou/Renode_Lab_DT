# Journal of Sofia Martins

## Block 1, start (~min 0)

Read `problem/problem.md` and the starter `firmware/src/slidestage.c`. The starter is level 1: one axis x, TIM2 interrupt makes one step, TODO(level 2) for y/line, STOP, reference mark, and `ss_home` is empty.

Equations/notes before coding:
- Step = 83/8 um = 10.375 um. Target absolute: steps = round(um*8/83), reported = round(steps*83/8). Both pure functions are already implemented; I checked the rounding signs.
- Limits I must plan with: v_start = 100 steps/s, v_max = 1900 steps/s, a = 20000 steps/s^2. Rotor bears more (115 / 2090 / 23000), so room for rounding.
- Pure shape: r = floor((vmax^2 - v0^2)/(2a)) = floor((1900^2-100^2)/40000) = floor(3,600,000/40,000) = 90 steps. For 1000 steps: 90 up, 820 cruise, 90 down, peak 1900.
- Deadline: ideal(D=1000) = 2*(1900-100)/20000 + (1000-180)/1900 = 0.18 + 0.4315789 = 0.611579 s. 1.5x = 917,369 us, plus 20,000 us on reversal = 937,369 us. So I have slack, but not huge.
- Reversal pause: last STEP one way to first STEP other way >= 20 ms (check allows 500 us less).
- Homing: fast negative >=250 steps/s, brake, back off positive >=15 steps, slow negative <=115 steps/s, switch closed unbroken 5 ms, stop within 2 steps, answer 0,0. Bounce up to 2 ms. Pause for each direction reversal too.
- Line move: straight line, both axes start/end together, perpendicular error <= 2.0 steps. I think I should use one timer ISR that schedules both axes so simultaneous steps really have the same timestamp.
- Slip: x mark closes at x >= 578 steps (6000 um). Compare commanded x with mark; on mismatch ramp down at full decel, answer fault with true position after braking. Need separate commanded count vs true position because slip moves true x back 4..8 steps.
- STOP: `ss_bench_take_stop` checked in ISR, ramp down within limits, answer done with true position after braking.

Ambiguities / words I had to look up (some are defined in Terms, I am listing them because the first read was slow):
- "start-stop speed", "ramp", "cruise", "peak speed", "trapezoid" are defined in Terms.
- "ties away from zero" is clear mathematically (e.g. 42.5 -> 43, -42.5 -> -43); examples confirm 4 steps = 41.5 um -> 42 um.
- "both axes start and end together": no number in the statement for the start/end tolerance; I will aim for the same timer event / same microsecond.
- "debounce" defined as "wait until the switch has stayed closed without a break"; "collapse bounce before debouncing" means first ignore the <=2 ms chatter, then require 5 ms clean closed.
- "STAMP" and "END" are defined; "ANS"/"REQ" defined.
- "put the last step back (`LOST ... back=1`)" for ENABLE low above 115 steps/s: so disable only after slowing to <=100 or after motion ends below 115.
- "the first interval counts from rising edge of ENABLE": wait `ss_interval_us(0,...)` before first pulse. The starter already does this for x.

First I want to check that the starter host tests really pass before touching anything. Running `check` (no twin run).

Result: 24 cases, 24 passed, 0 failed. Good, pure functions are already done; I do not need to touch `ss_pure.c`.
Feeling: confidence 3/5 (maths clear, C/timer plumbing less so), frustration 2/5 (many abbreviations, but Terms helped). I understand the ideal move formula and the shape examples.
Next: design one timer scheduler for two axes and the homing state machine. I will write the plan in the journal first, then implement slowly, keeping level 1 checks green.

## Block 2, notes and redesign (~min 20)

Plan before typing:
- Keep one timer (TIM2) interrupt as the step clock, but make it a small scheduler for two axes. Only one axis is the clock/major axis at a time; for a line move the minor axis steps on the same timer events using an integer Bresenham target, both first and last step forced together. This keeps simultaneous pulses at the same timestamp and keeps perpendicular error below ~1 step.
- Positions: keep `pos[2]` (true, reported) and `cmd[2]` (commanded pulses, compared with the mark). Before a slip they are equal. On x I expect mark closed when `cmd[0] >= 578`; if not, I ramp down and when the mark finally closes at commanded step `c > 578`, the slip is `c - 578`, so I subtract that from `pos[0]`.
- Stop/fault braking: reuse the pure shape functions. If current speed is `v`, braking steps `r = ss_ramp_steps(100, v, 20000)` (same floor formula as pure). Construct a decel shape with `n_up=0, n_cruise=0, n_down=r`; `ss_interval_us(j, &decel_shape, 100, 20000)` for j=0..r-1 gives the mirrored decel intervals ending at speed 100, so ENABLE can go low safely after the last brake step. Stop distance is ~`(v^2-100^2)/(2a)` steps, below the 1.5x ideal limit.
- Homing: main-thread blocking busy-wait steps, no timer conflict. Fast cruise 1000 steps/s after a 24-step ramp (ramp formula: `(1000^2-100^2)/(2*20000)=24`), on switch closed brake with the same decel shape, then 20 ms pause, slow back-off positive at 100 steps/s until open +20 steps, 20 ms pause, slow negative at 100 steps/s; when the pin reads closed, poll it for 5 ms unbroken (restart the 5 ms window on any open reading) and stop. ENABLE off only at <=100 steps/s; disable between phases so the first interval counts from ENABLE rising again. Keep a 20 ms pause before every direction reversal.

I am rewriting `slidestage.c` slowly in pieces (it will not build until the pieces are all there).

Typed: constants, globals, isqrt, answer with both x and y (~min 28). No compile yet.

## Block 3, motion primitives (~min 40)

Typing the pulse helper, the Bresenham target for the minor axis, the current-speed estimate from the trapezoid, and the decel setup. Still no build; I am keeping the pieces small because I am not confident with structs/bit masks and the compiler will catch typos later.

One detail I checked: `ss_ramp_steps(100, v, 20000)` is the same floor formula as the statement's decel distance, and the decel shape with `n_down=r` gives intervals from speed `v` down to 100 in reverse order because `ss_interval_us` maps a down index to `k = total-1-n`.

## Block 4, mark check and finish (~min 69)

Typing `check_mark` and `finish`. I am aware `check_mark` assumes the slip move crosses the mark on x while moving positive; if the log later shows a negative crossing I will revisit it. The decel/finish path disables ENABLE only after speed 100.

## Block 5, timer interrupt (~min 89)

Writing the TIM2 interrupt with the two branches (normal step and braking step), checking STOP after each normal step, and using the decel shape for intervals. I wrote the minor Bresenham target against the commanded major step count, including during braking, so a stopped line move stays near the original line.

## Block 6, startup and start of ss_move (~min 121)

Writing `ss_start` (same TIM2 setup as the starter) and the first half of `ss_move`: refuse outside the soft limits, convert both absolute targets with `ss_um_to_steps`, compute deltas from `pos[]`, answer immediately for a zero move, and wait out any reversal pause on either active axis before enabling. I use `k_usleep` for the pause like the starter, with 500 us extra.

Still no compile; the rest of `ss_move` and homing are next.

## Block 7, rest of ss_move and homing helpers (~min 150)

Finishing `ss_move` (choose major axis, set globals, enable active axes, start the first timer interval from ENABLE rising) and adding the homing pulse/phase helpers. In `home_phase_begin` I wait the 20 ms reversal pause before raising ENABLE, so the first interval after ENABLE is a clean start and the pause is measured from the last old pulse.

## Block 8, fast homing and brake (~min 177)

Typing `home_brake` (reuse decel shape ending at speed 100) and `home_fast` (ramp 100 -> 1000 over 24 steps, cruise at 1000 steps/s, stop when the pin reaches the wanted state, then brake in the same direction, then ENABLE low). For a closed start I will call it positive with `stop_closed=0` before the normal negative approach.

## Block 9, back-off, slow approach and ss_home (~min 197)

Adding `home_backoff` (positive at 100 steps/s until open plus 20 steps), `home_slow` (negative at 100 steps/s, check pin before each pulse; once closed poll every 20 us for 5 ms continuous closed, reset on any open) and `ss_home` (x then y, handle closed-at-start by fast positive back-off, zero positions and mark state after each axis, answer done 0,0).

I know the whole file still needs a first build. After this block I will run `run-twin` for the first time and read the log carefully.

## Block 10, first build and run (~min 231)

Before my first `run-twin`: the file should now compile. I expect `build`, `host-tests`, `trusted-inputs`, maybe `run-completes` green, and level 1 checks possibly green if my two-axis rewrite preserved the old behavior. Homing and line/slip/stop may still have bugs. I am most unsure about the timer interrupt timing and whether the homing busy-wait timing is accepted.

Result: 35 of 35 points, all 16 checks PASS on the first run (seed 207755342)! Even `home`, `path`, `stop` and `slip` passed.
Feeling: confidence 5/5, relief 5/5, surprise 4/5. I was sure the C/timer plumbing would have a mistake, and the log says "renode cpu_seconds 291.467" of 430, so my busy-wait homing is heavy but accepted. I should mention in feedback that the busy-wait homing used a lot of emulator CPU; maybe the deadline/CPU limit is worth documenting more clearly. Also I noticed at first the terms list was very long and several phrases ("start and end together", "closed without a break") had no numeric tolerance in the statement.
Next: since the run passed 35/35, the session ends here. Write feedback.

BLOCK DONE

