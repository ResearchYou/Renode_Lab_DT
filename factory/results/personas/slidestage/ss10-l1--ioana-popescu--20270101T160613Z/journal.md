# Journal of Ioana Popescu

## Block 1 (~min 5)
Read problem.md top to bottom, then the pure functions section closely. The formulas for um_to_steps and steps_to_um are given directly, I just translated them with int64 to avoid overflow. ss_move_shape I copied the branch from the spec; the only new thing is an integer square root, I remember the bit-by-bit algorithm from a PCLP exercise. For intervals I used sqrt from math.h, suite tolerates 10 us.
Expect: host sample tests pass (or compile problems).
Feeling: confidence 3/5, a bit nervous about the sqrt on the board later.
Next: run check.
Result: all 24 sample cases pass on the first try. The typing counter said 42 lines, which costs 33.6 minutes of the block, so I should slow down and split the rest into the next block.
Feeling: confidence 4/5, relieved the formulas worked, slightly annoyed at how fast typing adds up.
Next: read the timer and motion section again and write slidestage.c in the next block.

BLOCK DONE

## Block 2 (~min 34)
Read the timer and motion parts again. I don't know TIM2 registers by heart, the problem says 84 MHz, prescaler 83 -> 1 us. I enabled the TIM2 clock in RCC_APB1ENR (bit 0) because the harness only turned on GPIOD/C. I put the step pulse in the ISR, main thread sleeps on a semaphore until the last step. For the reversal I wait with k_usleep until 20 ms after the last step. Positions are absolute steps, converted back with ss_steps_to_um. I'm a bit unsure about the #include <zephyr/irq.h> and IRQ_CONNECT(28...) since I haven't used interrupts before, but it looked like the harness uses the same style (source: ss_bench.c).
Expect: build works; maybe some check fails.
Feeling: confidence 2/5, a little scared of the interrupt setup.
Next: run-twin.
Result: run-twin passed everything, 25/25 points, 13/13 checks! The timer interrupt, ENABLE timing, reversal pause and deadlines all went green on the first run. I was really surprised, I expected at least the interrupt setup to fail.
Feeling: confidence 5/5, very relieved and happy. Slightly guilty that the formula for intervals came out so clean, but I did write it from the spec.
Next: nothing left, the lab is done. I can answer exam questions about the step fraction, soft limits and why the pause is needed.

BLOCK DONE