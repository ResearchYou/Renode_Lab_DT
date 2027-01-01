# SlideStage level 1: hints, from orientation to the last detail

## Hint 1: where to start
Write `src/ss_pure.c` first: as long as `host-tests` is red nothing else is run. The sample suite (`bash firmware/tests/run.sh`) has the known answers of the statement. Then `src/slidestage.c`: get one plain move right (ENABLE, DIR, pulses, answer) before you think about the rest.

## Hint 2: the interval between two steps
`ss_interval_us` is off by more than 10 us. The speed after k steps up the ramp is `sqrt(v0^2 + 2*a*k)`; the interval is the difference of two neighbours divided by `a`. Whole steps per second are too coarse for that difference: take the root of the value times 1,000,000 (thousandths of a step per second, 64 bits), or use `2 / (v1 + v2)`, which is the same number without a difference. The way down mirrors the way up.

## Hint 3: a timer interrupt that makes the steps
TIM2 through its registers: clock on in `RCC->APB1ENR`, `PSC = 83` for 1 us, `ARR` = interval - 1, `DIER` update interrupt, `IRQ_CONNECT` and `irq_enable`. The interrupt clears its flag, makes one step and writes the next `ARR`. The prescaler counts only from an update event on: set `EGR` UG once in `ss_start` and clear the flag before you enable the interrupt, or it looks like a first step. A thread that waits for each step is allowed too.

## Hint 4: the first step is lost
`no-loss` is red and the first `LOST` line has the reason `start`. The rotor counts its first interval from the rising edge of ENABLE. Raise ENABLE, wait `ss_interval_us(0, ...)` and only then make the first pulse.

## Hint 5: steps are lost later in the move
The reason is `speed`, `accel` or `stop`. Use the shape for the whole move: `n_up` steps faster, `n_cruise` even, `n_down` slower, and take step n's interval from `ss_interval_us(n, ...)`, not from a table of another move. Do not drop ENABLE before the last step.

## Hint 6: small moves drift
`position` is red after many small moves. Convert the absolute target with `ss_um_to_steps` and subtract the steps you hold; do not convert the distance and add it up.

## Hint 7: position or reported
`position` red: the answer came before the last pulse, or a step more or less was made. `reported` red: the answer carries the asked target. Count the steps where you make the pulse and answer with `ss_steps_to_um` of that count, also when you refuse.

## Hint 8: the pause
`pause` is red. When the direction changes, 20 ms must pass from the last pulse one way to the first pulse the other way, so keep the time of the last pulse. Only then: a pause before every move costs time that `deadline` does not give you.

## Hint 9: deadline and refusals
`deadline` is red: the whole ramp has to be used, at 20,000 steps/s^2 up to 1900 steps/s; half the acceleration still passes, a quarter does not. A target equal to the position you hold is answered `done` at once without a pulse; 25,000 um is allowed, 25,001 um is refused.

## Hint 10: the processor has to sleep
`idle` is red. Somewhere a loop waits for the clock. Let the timer interrupt make the steps and let `ss_move` wait on a semaphore (`k_sem_take`) that the interrupt gives after the last step; for the 20 ms before a reversal use `k_sleep` or one more timer interval. `k_yield` and `k_busy_wait` do not sleep.
