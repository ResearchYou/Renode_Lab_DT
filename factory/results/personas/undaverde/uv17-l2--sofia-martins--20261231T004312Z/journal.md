# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the given code. This is level 2 of level 1.

Math/notes before coding:
- CRC-16/CCITT-FALSE: start 0xFFFF, polynomial 0x1021, over all bytes before CRC, big-endian CRC at end. Test "123456789" -> 0x29B1. Frame: addr, type, len, payload[len], crc_hi, crc_lo. Total length = 3 + len + 2.
- frame_parse must reject: len (actual) shorter/longer than [len byte] says, [len byte] > 16, bad CRC. Address is checked in my control loop, not in frame_parse.
- R9 grid: MAIN green must start when corridor_phase(corridor time, offset_ms[node], cycle_ms) == 0, within 5 ms, from 14 s on. Cycle length may change at most 6 ms per cycle. Before first MAIN green clock may be set at once.
- R13 silence >2500 ms: keep same plan on own clock, no flash, still within 5 ms of grid; rejoin without jump.
- R14 fault: flash both vehicle yellows within 200 ms, ped dark, period 50..200 ms; keep flashing until RESET for me (broadcast or own address), then flash <=2500 ms, all red >=300 ms, green.
- R8: bad CRC or address != 0x0F and != 0x10+node has no effect.

Words/abbreviations I had to look up or that were not defined:
- RS-485 is just the serial bus from level 1 notes.
- "slew" / ppm: ppm = parts per million (300 ppm = 0.3 ms per second drift). slew_ppm(phase_err_ms) gives -200 ppm per ms of error, clamped +/-600 ppm. So positive error (we are late?) -> negative ppm, meaning slow down? Wait, I need to think about sign carefully later.
- "holdover" = what R13 calls carrying on when SYNC is silent.
- "corridor time" is the centre's bench-millisecond time in the SYNC payload.
- PAYLOAD length and CRC are big-endian ("high byte first").
- "preempt", PLAN, RELEASE frame types are in corridor.h but not in problem.md section 3 table; I will only handle SYNC (0x01) and RESET (0x05) as section 3 says.

Plan for this block: implement frame.c CRC and parser, run the host check. Then next block work on control.c.

## Block 1, after check (~min 27)
Doing: wrote crc16_ccitt_false with 0xFFFF / 0x1021 bit loop and frame_parse checking len<3, payload>16, total length 3+len+2, CRC big-endian, then filling out (source: problem.md section 3).
Expect: host test checks 0x29B1 on "123456789".
Result: check says "tests: 9 cases, 0 failed", exit 0. Good.
Feeling: confidence 4/5 that the pure part is right; frustration 2/5 that the typing pace made this block cost 27.3 minutes already, so I stop here instead of starting control.c.
Next block: design the corridor clock and rewrite control.c carefully. I still need to work out the sign of slew_ppm and whether my all-red wait to align MAIN green satisfies R9 and slew-limit.

## Block 2, mid-edit (~min 63)
Doing: added to control.c a corridor-clock estimate from SYNC frames. `corr_at` computes corridor time = last SYNC corridor time + local elapsed time + rate_ppm correction. Rate is estimated from the first SYNC (anchor) and the latest when the anchor is at least 2000 ms old: rate_ppm = ((delta corridor) - (delta local)) * 1e6 / (delta local). Negative ppm means local clock is fast (corridor advances slower than local), so I add d*rate_ppm/1e6. This is used for carry-on during silence (R13) without flashing.
Also added: frame receive buffer, CRC/address filter via frame_parse, SYNC handling, RESET handling (clears fault latch, restarts PH_FLASH_START, clears ped/pending), fault-edge latch and entering PH_FAIL_FLASH.

Sign check I worked through: crystal "150 to 300 ppm fast or slow"; I stored rate as d(corridor)/d(local) - 1, not the crystal error; so local fast gives negative rate. Good.

Two things not finished yet: the phase transitions still use the old level-1 conditions (no grid alignment in PH_ALLRED_START / PH_AR_CROSS, PH_FAIL_FLASH not handled in the if-chain), and the flash condition only handles PH_FLASH_START, not PH_FAIL_FLASH. I had to squash some lines because I was at 70 typed lines over the 60 allowance; now 54 typed lines, block costs 36 min. I stop here.
Feeling: confidence 2/5 until I test; a bit frustrated that formatting made me go over the allowance and I had to compress code. Also worried "period 50..200 ms" might mean half-period or full period, I use 50 ms half = 100 ms full.
BLOCK DONE

## Block 3, before run 1 (~min 63)
Doing: finished the phase transitions. After start-up all-red (>=500 ms) I now wait until corridor_phase(corr, offset, cycle) is 0 or 1 before entering MAIN green. In PH_AR_CROSS (all red before MAIN) I wait until elapsed >= 90 and corridor_phase <= 5 before starting MAIN green. PH_FAIL_FLASH now also flashes both yellows (50 ms half period) and stays there until reset; RESET restarts PH_FLASH_START and clears the fault latch.
Expect: build and host-tests should pass; startup/conflict/phase-order etc should still pass; corridor-offset and holdover should be close; fail-safe might have timing issues if my half-period interpretation is wrong.
Feeling: confidence 2/5, nervous; first run of the whole thing.
Next: run-twin and read the failure order recommended by section 6.

## Block 3, after run 1 (~min 67)
Result: run-twin passed 34/34 points, 17/17 checks, 1 run used (seed 1750043401). Main green off its offset by 0.69 ms (limit 5), cycle length changed by 1.20 ms (limit 6), silence offset 0.60 ms (limit 5), fail-safe flash 0.8 ms after fault (limit 200). Pure functions 80/80.
Feeling: confidence 5/5, very relieved; the corridor_phase <= 5 ms wait and the rate estimate worked without needing to change them. Frustration 1/5 only that I spent the first block over the typing pace.
Done: session passed. Ready to write feedback.json when the schema is shown.
BLOCK DONE