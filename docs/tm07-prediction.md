# tm07 prediction: moving the driver from src/main.c to src/tm24.c (committed before any edit)

Task tm07 moves the whole driver (SPI frames, waits, UART lines, level 2 IRQ work and fault
handling) out of `src/main.c` into `src/tm24.c`, leaving `src/main.c` as the given board setup
that calls `tm24_run(void)`.  The moved code keeps the same statements, the same order of bus
operations and the same waits; the only new code on the executed path is the given helpers
(`tm24_spi_xfer`, `tm24_sleep_us`, `tm24_sleep_until_ms`, `tm24_uptime_ms`, `tm24_print`,
level 2 IRQ install/arm/time) called across a translation unit boundary instead of static
functions inside `main.c`: one call and return per SPI transaction, per sleep, per UART line,
per interrupt hand-off.

What Renode's virtual time depends on: the emulated Cortex-M executes instructions at the
configured core clock (one or a few clock cycles per instruction); every peripheral event
(GPIO CS edge seen by the TM24 model, the limit timers that end a conversion or push a FIFO
sample, EXTI0, UART bytes) is timestamped from that virtual clock.  Zephyr's 2 kHz tick
(`CONFIG_TICKLESS_KERNEL=n`) rounds every `k_sleep` up to a 500 us boundary, so the driver's
periods are re-anchored to tick boundaries and extra call cycles do not accumulate; only an
event that was within the extra cycles (a few tens of ns, well under 1 us) of a microsecond
or tick boundary can change its logged integer microsecond, and a sleep started within those
cycles of a tick boundary could move by one tick (500 us).

Against tm06 ref3 (`~/lab-runs/tm06/all/output/output/ref3/summary.txt`) I predict, at both
levels and all five seeds (1, 2, 3, 977, 4242) plus the seed 1 repeat:

- Every check PASSes exactly as in ref3; no verdict changes; no check becomes void.
- Every detail number reported by checks.py is **identical to the microsecond**, most
  importantly: `reset-timing` gap 4417 us (L1) / 4403 us (L2); `busy-read` worst wait 5995 us,
  period deviation 6 us; `line-period` worst deviation 34 us (L1 seeds 1/2/3/977) and 35 us
  (seeds 4242); `line-values` worst T error 96 us; `protocol` largest frame 25 bytes and 0
  reserved/over/bad frames; `fifo-drain` worst IRQ->FRAME_START 24 us (L2 s1, s977), 3 us
  (s2, s4242), 23 us (s3); `fifo-samples` worst T error 802 us (s1, s2, s977) and 803 us
  (s3, s4242); `por-recovery` notice 522/7268/3613/4968/6247 us (seeds 1,2,3,977,4242) and
  resume 7321/14067/10412/11767/13045 us; `boot-retry` CHIP_ID frame time and first-data
  delay 36805/37806/37806/36806/38806 us (the 1000 us steps are the 2 ticks of the 200 us
  sleep after INT_ENABLE); `fifo-config` WRITE times 117002 us (s1), 102002 us (s2),
  37003 us (s3), 82002 us (s977), 37003 us (s4242) and CONT_START 5800/10000.
- Frame counts, data-line counts, IRQ 1 edge counts and 0xFF-window frame counts stay the
  same (e.g. L1 100 data lines / 203 log frames; L2 2988 lines / 747 IRQ 1 edges at s1).
- Oracle differences stay 0 on all 24 reference logs.
- The seed-1 repeat stays byte-identical to seed 1 (8 of 8 files `cmp`).
- Variant rows: the 12 patches are re-based on the moved files with the same behaviour, and
  all 24 rows (12 x seeds 1 and 2) fail exactly the checks EXPECTED names; both starters fail
  all run checks the starter rows name (L1 eight checks, L2 five).

Which numbers may move, and by how much, if the prediction is not exact:

- Any CPU-timed log instant (CS edges, frame byte times, UART line times, first-data line)
  may move by **+0 or +1 us** (one call per frame, per line and per sleep, not per byte)
  where it happened to sit within the call cycle count of a microsecond boundary.  Candidates: `reset-timing` CS rise 86/100 us
  and frame-2 CS_EDGE 4503 us, L2 CHIP_ID 117002/102002/37003/82002 us, `fifo-drain` worst
  3/23/24 us (could become 4/24/25 us), `fifo-samples` T error 802/803 us (+1 us).
- The `por-recovery` notice and resume values are quantized to the 10 ms STATUS poll; a +1 us
  shift moves them by +0..+1 us unless a brown-out instant is within 1 us of a poll tick, in
  which case the whole notice moves by 10 ms (50000 limit, lowest margin 85 %, still pass).
- `boot-retry` first-data delay: the first data line is after a tick-anchored sleep and a
  drain; +0..+1 us expected, a 500 us tick slip only if a sleep starts inside the call cost
  of a tick boundary (margins > 61 %).
- Worst case on the 2 kHz tick: a sleep entered within the added call cycles of a tick
  edge moves that phase by 500 us; no such alignment exists in the ref3 numbers above for
  the fixed sleeps (reset ends at 4503 us, tick at 4500; 3 us margin) and the 3800/200 us
  sleeps are at least 1.5 us away from a tick edge.

No limit, check, oracle, model or tm24.py changes are part of tm07: any failed check or any
oracle difference means the move changed behaviour and is reported, not tuned.