# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter (main, app, meter_io, meter.h) first, then skimmed problem.md. Standard STM32-style interrupt framing: USART2 RX ISR assembles 7 bytes, pulse IRQ takes the counter. Wrote CRC/parse/build/grid and app in one go: answer straight from byte ISR (well under 4 ticks), pulse total accumulated in the pulse callback, main thread sleeps until each grid tick via k_sleep. Never used Zephyr or Renode, but k_sleep/K_TICKS looks like the HAL_Delay equivalent. Expect build/host tests pass; maybe poll_out inside UART ISR is risky.

## Block 1, runs 1-3 (~min 24)
Run 1: pure functions 44/44, answers/deadline/idle pass. Two fails: temp read at 1005 us for grid 2005 us (forgot meter_start returns t0 two ticks ahead), pulses lost 2 of 78. Polling peer.log showed the pulse register likely ran dry/overflowed while uart_poll_out busy-waited inside the UART RX ISR and blocked the lower-priority pulse IRQ. Moved answer send to the main thread, woken via k_msgq from the byte ISR; fixed the first grid sleep too. Run 2 failed on `static K_MSGQ_DEFINE` duplicate static (Zephyr macro already static). Run 3: 21/21, all checks green. Feeling: good, 3/5 confidence -> 5/5; Zephyr's k_sleep/K_TICKS and k_msgq map cleanly onto FreeRTOS habits, though the static macro surprise and spending one run on it was annoying.
BLOCK DONE