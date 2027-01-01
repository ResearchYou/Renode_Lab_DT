# Journal of Sofia Martins

## Block 1, start (~min 0)
Arrived and read `problem/problem.md` and the datasheet carefully. Things I had to look up or that are not explained: SPI (Serial Peripheral Interface), PROM (Programmable Read-Only Memory), CRC (Cyclic Redundancy Check), FIFO (First In, First Out), R/W, POR (power-on reset), OS (oversampling), MSB, W1C, CPOL/CPHA, ELF, UART. Some are explained in brackets in the statement, some only in the glossary. Good that the statement has a glossary.

Maths written down before coding (datasheet section 9):
- dT = T_raw - C5,  dP = P_raw - C10
- dT2 = (dT*dT) >> 12,  dPdT = (dP*dT) >> 12
- T = C6 + ((C7*dT)>>13) + ((C8*dT2)>>26)
- P = C1 + ((C2*dT)>>16) + ((C3*dP)>>12) + ((C4*dPdT)>>28) + ((C9*dT2)>>30)
Calibration words: `cal[0]=C1 ... cal[9]=C10`, so C5=cal[4], C6=cal[5], C7=cal[6], C8=cal[7], C9=cal[8], C10=cal[9].
Important: products like C4*dPdT do not fit in 32 bits -> use int64_t for everything. The shifts are arithmetic right shifts (floor), which on the PC/Linux C compiler for signed negative int64_t is what `>>` does; I will verify with the worked example.

CRC (section 6): CRC-16/CCITT-FALSE, polynomial 0x1021, initial 0xFFFF, no reflection, no final XOR, over 22 bytes. Check value of "123456789" is 0x29B1 and the worked PROM gives 0x4992.

Plan for this block: implement only the two pure functions `tm24_prom_crc` and `tm24_compensate` in `firmware/src/tm24.c`, then run `check` to test against the host vectors. I will leave `tm24_run` and `tm24_fifo_times` for later blocks. This keeps my typed lines within the block pace.

## Block 1, check 1 (~min 15)
Doing: wrote `tm24_prom_crc` (byte-wise XOR into the top of the register, 8 shifts per byte with 0x1021) and `tm24_compensate` using int64_t for all intermediates and the shifts exactly as in section 9.
Expect: the worked CRC 0x4992, the five seed CRCs and all the compensation vectors pass.
Result: `tm24 host suite: all checks passed`. Typing: 19 lines of 60 allowance.
Feeling: confidence 4/5, frustration 1/5. The formulas were clear; the fixed-point shifts matched the worked example, including the negative products.
Next: read section 3/4/7/10 again and plan `tm24_run` (reset quiet time, CHIP_ID, PROM frame with CRC check, single-shot at OS 8 every 100 ms, one 6-byte raw read frame). I still need to think carefully about what "print one data line every 100 ms" means for the loop timing and how to wait without polling.

BLOCK DONE

## Block 2, start (~min 20)
Re-read datasheet sections 3, 4, 5, 6, 7, 10 and the rule table. Ambiguities/notes:
- R1 says reset frame first, then nothing before the 2.8 ms quiet time has passed. I will send the 2-byte reset frame (command 0x0F, data 0x5A), then sleep 3000 us (> 2800 us, and tick rounding only makes it longer).
- Section 10 says on power-on the chip may answer 0xFF for up to 200 ms. After the quiet time I will poll CHIP_ID (0x80 read, 2-byte frame) with 1 ms sleeps until it is 0x24, with a timeout (500 ms) printing `FAULT ID` and returning. Polling with sleeps, not a busy loop.
- R3: PROM frame starts at 0x20, reads 24 data bytes, total 25 bytes. Bytes 1..22 of rx are the first 22 PROM bytes, bytes 23..24 are the stored big-endian CRC. Check `tm24_prom_crc(&rx[1])`; on mismatch print `FAULT PROM` and return without any CONTROL write.
- Calibration words are big-endian signed 16-bit from PROM data bytes 0..19: C1 = (rx[1]<<8)|rx[2], ... C10 = (rx[19]<<8)|rx[20].
- R4/R5: CONTROL write = MODE_SINGLE (1) | (OS_8 code 3 << 2) = 0x0D. Conversion time at OS 8 is 4.1 ms, so sleep 5000 us before reading. Raw read is one 7-byte frame from 0x10 (command 0x90 + 6 zero bytes), pressure bytes 1..3, temperature bytes 4..6, sign-extend 24-bit to 32-bit.
- R6: T is uptime in ms when sample read from chip. I will take `tm24_uptime_ms()` right after the raw read frame completes. Lines every 100 ms: absolute schedule `next += 100` with `tm24_sleep_until_ms(next)` to avoid drift.
- R7: all command bytes have bit 6 = 0; frames are 2, 2, 25, 2, 7 bytes; only write RESET (0x0F) and CONTROL (0x02).

Plan: write the whole `tm24_run` now, then `run-twin` to check. I may go over the 30-line pace this block; I will check with `typing-left` before running.

## Block 2, run 1 (~min 35)
Doing: wrote `tm24_run` with reset, ID poll, PROM frame + CRC check, OS 8 single-shot every 100 ms, 7-byte raw read frame, compensation and UART line; ran `run-twin`.
Expect: build succeeds and the checks run.
Result: build failed on line 56: `'TM24_REG_RESET' undeclared`. I forgot `#include "tm24_regs.h"` — the starter file only included `tm24.h`. Typing was 58/60 lines, so this fix is 59/60.
Feeling: confidence 3/5, frustration 2/5. Silly include mistake, but at least the rest compiled with no other errors; the typed-line limit is tight because writing the whole driver took 58 lines in one block.

## Block 2, run 2 (~min 50)
Doing: added `#include "tm24_regs.h"` and ran `run-twin` again.
Expect: build passes, rules mostly pass first time.
Result: ALL checks passed — 18/18 points, 12/12 checks, task 10/10. reset-timing gap 3399 us >= 2800 us; CHIP_ID frame 2 returns 0x24; PROM 25-byte frame, run B prints one `FAULT PROM` and no data line; no BUSY_READ with worst trigger->raw wait 5495 us; 100 data lines, worst period deviation 501 us; P/C exact and worst T error 502 us.
Feeling: confidence 5/5, frustration 1/5. Relieved it worked on the first complete run. The 100 ms schedule with `tm24_sleep_until_ms` was the right choice; the T read after the raw frame was within tolerance.
Next: session complete at level 1. I did not touch `tm24_fifo_times` because the statement says it is level 2 only and may be left at level 1.

BLOCK DONE

