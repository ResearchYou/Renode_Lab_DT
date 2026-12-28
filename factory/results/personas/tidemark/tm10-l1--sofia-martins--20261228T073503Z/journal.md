# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, DATASHEET.md, tm24.h, tm24_regs.h, starter tm24.c, tests.

Math notes (datasheet section 9):
  dT = T_raw - C5
  dP = P_raw - C10
  dT2 = (dT*dT) >> 12
  dPdT = (dP*dT) >> 12
  T = C6 + ((C7*dT) >> 13) + ((C8*dT2) >> 26)
  P = C1 + ((C2*dT) >> 16) + ((C3*dP) >> 12) + ((C4*dPdT) >> 28) + ((C9*dT2) >> 30)
Products overflow 32 bits, so every intermediate in int64_t. Arithmetic shifts
(floor toward -inf), as the worked example shows (negative >> gives floor).

CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final XOR,
over 22 bytes (bytes 0..21, including reserved 0xFF 0xFF). Check value of
"123456789" = 0x29b1; worked PROM CRC = 0x4992.

Abbreviations noted: W1C (section 4 STATUS) is not spelled out; I read it as
"write 1 to clear" from bit 3/4 descriptions. MSB/CPOL/CPHA explained by context.
"hundredths of a degree" = centi-degC.

Plan: implement tm24_prom_crc and tm24_compensate first, test with `check`.
Expect: worked example CRC 0x4992 and P=101325 C=2150.

## Block 1, check 1 (~min 12)
Doing: wrote tm24_prom_crc (bitwise CRC-16/CCITT-FALSE) and tm24_compensate
(int64_t intermediates, arithmetic >>). Ran `check`.
Expect: host suite passes.
Result: "tm24 host suite: all checks passed". Good, the formulas and shifts
are right for the worked and seed vectors.
Feeling: confidence 4/5, frustration 1/5. The shifts were the only doubt,
but the negative worked example matches.
Next: design tm24_run. Before writing I must re-read the timing rules:
soft reset write first, then wait >2.8 ms quiet time. Also power-on can
answer 0xFF for up to 200 ms until CHIP_ID reads 0x24. Not sure yet how
to reconcile "write soft reset first" with power-on not ready for up to
200 ms — maybe send reset first, then wait, then poll CHIP_ID until 0x24
before touching PROM/configuration. Also unsure whether the chip ignores
the reset frame during power-on load; will check hints/run if needed.
## Block 2, run 1 (~min 30)
Doing: wrote tm24_run. Waited 250 ms for power-on (datasheet section 10 says
up to 200 ms of 0xFF), then first frame = soft reset 0x5A to RESET, wait 3 ms
(quiet 2.8 ms), poll CHIP_ID until 0x24, read PROM as one 25-byte frame
(command 0xA0 + 24 bytes), compare CRC, parse C1..C10 big-endian signed.
Then every 100 ms: write CONTROL = MODE single | OSR 8 (0x0D), sleep 5 ms
(conversion 4.1 ms), one 7-byte read from 0x10 (0x90), sign-extend the two
24-bit values, print T=uptime P C. Used absolute tick += 100 so lines do not
drift. Compacted code to fit allowance (58 typed lines).
Expect: host suite already passes; twin should pass timing, identity, prom,
busy-read, raw-one-frame, line-period, line-values, protocol.
Result: run 1 passed everything, 18/18 points, 12/12 checks. Error messages
all green. Worst T error 500 us <= 1500 us, gap after reset 3494 us >= 2800.
No BUSY_READ, 97 lines, exact P/C.
Feeling: confidence 5/5, frustration 1/5. Relief that the timing design
(absolute 100 ms ticks, 5 ms wait after OSR 8 trigger, single 7-byte read)
worked first time. The statement and datasheet were mostly clear; "W1C"
and the timing wording about waiting before the first frame were the only
small bumps.
Next: done at level 1; session passed.
BLOCK DONE

