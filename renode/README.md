# The emulated hardware

Three STM32F4 (Cortex-M4F, Zephyr board `stm32f4_disco`) run the same firmware, one in each
substation. Each has a `GridClock` at `0x50000000` with its interrupt on line 62. USART2 is your debug
log; the report shows it and grades nothing in it.

`src/gridclock.c` wraps these registers; you need the table only to read that file.

| Offset | Access | Content |
|---|---|---|
| `0x00` | read | frames waiting; reading takes the interrupt back |
| `0x04`, `0x08` | read | hardware clock in ns, low word (freezes the high word), high word |
| `0x0C` | read | cable asymmetry in ns, signed |
| `0x10` | read | length of the first waiting frame, 0 for none |
| `0x14`, `0x18` | read | its arrival stamp |
| `0x1C` | write | drop the first waiting frame |
| `0x20` | write | send that many bytes of the transmit buffer |
| `0x24`, `0x28` | read | departure stamp of the frame sent last |
| `0x30` | write | rate correction in ppb, signed |
| `0x34`, `0x38` | write | jump of the clock in ns, low word, high word (this one does it) |
| `0x3C` | write | quality: 0 UNSYNC, 1 LOCKED, 2 HOLDOVER |
| `0x40` | read | milliseconds since power-on |
| `0x50` to `0x58` | read | your portIdentity |
| `0x60` to `0x68` | read | the master's portIdentity (level 1) |
| `0x100` to `0x17F` | read | first waiting frame, little-endian words |
| `0x200` to `0x25F` | write | transmit buffer, little-endian words |

- The interrupt comes 50 to 500 us after a frame arrived, and about ten times a second without a frame.
- The timers TIM1 to TIM14, the RTC and the watchdog have no address in this lab: they read 0. SysTick
  works, from a clock with an error of its own.
- `gc_now_ns()` moves in steps of about 1 ms. Simulated time stands still while a few instructions run, so
  measuring latencies with it shows nothing.
