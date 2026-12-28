# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, include/obc_modules.h, main.c, bench.c, hmac_sha256.c, planner.c.
Abbreviations I checked in the glossary: CCSDS, APID, MAC, HMAC, SOC, HK, ACK, EPS, ADCS, MRAM, CAN, DLC, UART. All are defined there, good. "Debounce/hysteresis" also in the glossary.

Header equations (from problem.md "Packet layouts"):
- bytes 0-1: version(15-13)=0, type(12)=0, sec_hdr(11)=0, APID(10-0)=0x02A -> 0x002A.
- bytes 2-3: seq_flags(15-14)=3, seq(13-0) -> 0xC000 | (seq & 0x3FFF).
- bytes 4-5: length = data field bytes - 1. Data field = service byte + n data bytes = n+1 bytes, so length = n. (This took me a moment: the service byte counts in the data field.)
- total packet = 6 + 1 + n = 7 + n bytes.

Plan: implement ccsds.c and housekeeping.c first (small, pure), then telecommand.c and modes.c in the next block (I only have 30 lines of pace per block).

Writing ccsds.c and housekeeping.c now.

## Block 1, run 1 (~min 29)
Did: implemented ccsds_build, ccsds_parse and hk_fill. Left telecommand.c and modes.c as stubs for now.
Expected: build passes, host suite fails on tc/modes stubs, my ccsds/hk cases pass. The report only shows the first 5 failing lines (all tc-*), which is what I expected since tc_check still returns 1.
Result: build PASS; host suite 24 of 66 cases right, first failures all tc-*; run stopped before bench because host suite is red. 24 passing is consistent with ccsds + hk cases all green, though I cannot see their individual lines in the shortened output. I can read logs/run-01.log if needed.
Feeling: confidence 3/5, frustration 1/5. The length-field derivation (length = n because service byte counts in data field) matched the tc-valid test's expected first counter 95955? Actually tc_check is still a stub, so cannot confirm tc yet.
Next: implement telecommand.c (about 45-50 lines) in block 2, then modes.c in block 3.

Typing so far: 43 of 60 allowance; block cost 28.7 min.
BLOCK DONE

## Block 2, work (~min 50)
Wrote telecommand.c. Notes to myself:
- Order matters: length, APID, MAC, counter, opcode, state. Why MAC before counter: otherwise an attacker could probe the counter window with forged packets and shift nothing, but could learn/consume last accepted counter without authenticity. The statement says "Nothing may depend on unauthenticated data."
- Window check in unsigned 32-bit arithmetic: delta = counter - last; accept iff 1 <= delta <= 64. This handles wrap-around naturally because uint32_t subtraction is modulo 2^32.
- Fill out fields whenever n >= 12, before any check returns; for n < 6 return length error without reading length bytes. Note tc-bad-length-tiny is 10 bytes, so it still fills out fields at n=10 (>=12? no! 10 < 12, so untouched as the statement requires).
- Codes 0, 5, 6 update last_counter; codes 1-4 do not.
Also implemented modes_switches (ADCS on unless SAFE; heater on in eclipse; payload only NOMINAL + sun + payload_ok). Left modes_step for next block.
No run this block because the host suite would still fail on the modes_step stub.
Feeling: confidence 4/5 on telecommand, 1/5 tiredness. The wrapping counter arithmetic feels clean because of modular subtraction.

Typing this block: 49 of 60; block cost 32.7 min.
BLOCK DONE

## Block 3, run 2 (~min 83)
Implemented modes_step: trip to SAFE when eps_new && soc<80; leave SAFE only on leave_safe to DETUMBLE; count calm reports (<200) to 10 for NOMINAL, count fast reports (>500) to 3 for DETUMBLE; clear counts when entering any mode. Strict inequalities: 200 is not <200, 500 is not >500. Counts updated only on rate_new reports, and reset to 0 on the opposite report.
Also modes_switches already done. All four files now implemented.
Expected: host suite green, then the bench run; I hope all checks pass, maybe hk truth timing or mode timing could be off.
Running the twin now (run 2 of 16).

## Block 3, run 2 result (~min 86)
Result: PASS, 24/24 points, 11/11 checks, 9/9 task checks. Host suite 66/66. Bench checks all green: R1 worst 19 ms, R2 0, R3 worst 48 ms, R4 worst 56 ms, R5/R6 0 wrong, R7 28 ms, R8 28 ms, R9 0, R10 28 ms, bus: 0 foreign, max 0x200 gap 500 ms, 20 frames/s max.
Feeling: confidence 5/5, very relieved. The counter window modular subtraction and strict inequalities were the two spots I worried about, and both checked out first try. The only thing that slowed me down was the typing pace (each block 30 lines is not much when four files have to be written and the comments are long).
Next: write feedback.json as the harness asks.
BLOCK DONE