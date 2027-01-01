# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and DATASHEET.md completely once. Straightforward SPI sensor driver:
CRC-16/CCITT-FALSE and fixed-point compensation are pure functions; `tm24_run` is
reset -> quiet time -> CHIP_ID -> PROM CRC -> 100 ms single-shot OSR8 loop.
Realism notes so far:
- Datasheet says power-on writes are ignored for up to 200 ms while PROM loads. So a
  reset frame sent immediately after power-on can be silently ignored; a real driver
  would poll CHIP_ID until 0x24, then re-issue soft reset to land in a known state.
- Reading 0x11/0x12/0x14/0x15 without a latch returns 0: odd but documented; not needed
  for level 1.
- Arithmetic right shift on negative signed integers is implementation-defined in C;
  datasheet specifies floor, so I'll use an explicit shift helper to be portable.

Plan this block: implement both pure functions + level-1 `tm24_run` (reset, ID poll,
PROM frame+CRC, single-shot OSR8 every 100 ms using absolute sleeps, one 7-byte raw
read frame per sample, print T/P/C). Then `check` and one `run-twin`.

## Block 1, check 1 (~min 20, typed 115 lines, block costs 28.8 min)
Doing: wrote full level-1 driver, explicit floor-shift helper, 25-byte PROM frame,
7-byte raw frame, absolute 100 ms schedule. I typed a bit fast for the block pace.
Result: host suite all checks passed.
Expect: run A green on most; watch reset-timing (my second reset after ID poll),
line-values and line-period. Feeling: confidence 3/5 on the emulator subtleties,
frustration 1/5. Next: run-twin once and read the chip log if anything is red.

## Block 1, run 1 (~min 29)
Result: 18/18 all checks pass, run A and B both clean. 100 data lines,
worst T error 96 us, worst period deviation 35 us, no BUSY_READ, no protocol
violations. Run B printed one FAULT PROM at 8004 us, no data lines, no writes after PROM.
Realism verdict for other mentors:
- The lab is realistic in structure (SPI framing, latch, BUSY, CRC, fixed-point
  compensation) and the report sentences are very readable for students.
- Unrealistic/odd details worth explaining: power-on accepting writes is ignored for
  up to 200 ms while reads return 0xFF (so my first reset may be a no-op; I poll ID and
  reset again); reading 0x11/0x12/0x14/0x15 without a latch returns 0; and the need to
  use absolute-time sleeps or the 100 ms period drifts.
- Main traps for students: 64-bit intermediates + floor arithmetic shifts, single
  PROM and single raw frame, waiting >4.1 ms after OSR8 trigger, T timestamping.
Feeling: confidence 5/5, frustration 1/5. Task solved in 29 min, 1 run, 0 hints.
BLOCK DONE