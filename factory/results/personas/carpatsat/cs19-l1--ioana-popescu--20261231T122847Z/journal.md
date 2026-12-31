# Journal of Ioana Popescu

## Block 1, start (~min 0)
Doing: read problem.md top to bottom, then the four stub files and main.c. Only the four modules in src are mine; main.c shows how they are called. I filled in ccsds.c (header bytes, APID 0x02A, seq flags 3, 14-bit count, length = data bytes - 1) and housekeeping.c (mode, soc, rate big-endian, switches, sun, counter big-endian). I still left telecommand.c and modes.c empty because I ran over the 50-line block allowance (37/50 typed lines eaten already). Expect: compile is OK but host tests are still red until the other two are done. Feeling: confidence 2/5, frustration 2/5 — header bit packing needed care and there are many checks in the spec. Next: implement tc_check checks in the required order, then modes_step/modes_switches.
## Block 2 (~min 30)
Doing: filled telecommand.c with the checks in the exact order length (20 bytes and length field 13), APID, MAC (first 8 bytes of hmac_sha256), counter window last+1..last+64 wrapping, opcode 0/1/2, then SET_MODE state check (arg 1, SAFE, soc >= 110). Updated last_counter for codes 0, 5, 6 only, and copied raw counter/opcode/arg when n >= 12. Also filled modes_switches (ADCS off only in SAFE, heater on in eclipse, payload only NOMINAL in sun with payload_ok). Still left modes_step single out of the 50-line allowance this block (42/50). Expect: host suite still red on modes_step until next block. Feeling: confidence 3/5, frustration 2/5 — I am not sure about bit masking for APID, I always have to think about (p[0] & 7) << 8. Next: modes_step with the SAFE trip and rate debounce counters, then run-twin.
## Block 3, before run 1 (~min 61)
Doing: finished modes_step: SAFE trip on eps_new with soc < 80, leave SAFE only on leave_safe, calm counter for rate < 200 reaching 10 goes NOMINAL, fast counter for rate > 500 reaching 3 goes back DETUMBLE, counts cleared on mode entry. All four files now have code. Expect: build passes, host tests maybe some edge case on masks, bench checks mostly green. Feeling: confidence 3/5, nervous 3/5.

## Block 3, after run 1 (~min 80)
Result: all 11 checks and 66/66 host cases passed on the first twin run, 24/24 points. The report shows R3 worst 34 ms, R4 worst 67 ms, R7 10 ms, R8/R10 60 ms, bus longest gap 500 ms. I am honestly surprised nothing was red; the bit masks and check order went right. Feeling: confidence 5/5, relief 5/5. Next: session done, write feedback.json and answer the discussion questions.
BLOCK DONE

