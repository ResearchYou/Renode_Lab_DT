# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the whole statement once; skimmed main.c, bench.c, headers and the given modules.
The task is textbook CCSDS + HMAC command gate + mode machine; nothing exotic. Wrote all four
modules in one pass: ccsds build/parse, tc_check in the mandated order (length, APID, MAC,
counter window, opcode, state), modes with SAFE trip/leave and calm/fast debounce, HK fields.
Expect: host tests pass, bench checks mostly green. Reviews:
- tc_check updates last_counter after MAC+counter pass, before opcode/state, matching "spent
  whatever its answer".
- n < 12 leaves out untouched (tc-bad-length-tiny).
- One thing that smells: main.c calls modes_step/control on every 50 ms tick and clears the
  *_new flags, so debounce counts only on rate_new. looks right.
- Realism note for mentors: bench.c RX filter bank with an unused 0x7FF half taking every frame
  is a CAN quirk of STM32; okay for a lab.
Typing pace came out higher than planned (119 lines, ~30 min charged) because I wrote all
modules at once. Next: run-twin.

## Block 1, run 1 (~min 30)
Result: 66/66 host cases; all 11 bench checks PASS, 24/24, passed=1.
Feeling: confidence 5/5, satisfaction high. No hints needed.
Mentor notes:
- The spec is precise and matches the host cases; a student who reads the ordering and the
  "spent on codes 0/5/6" sentence carefully will pass. Most likely slips: MAC before APID,
  forgetting to update last_counter on code 5/6, and counting debounce on every 50 ms call
  instead of rate_new reports.
- Realism issues: bench.c's unused half filter bank accepting every frame is a neat trap for
  people who rewrite drivers; link_tx sleeping 2 ms per frame is fine on this bus model but on
  real CAN at 500 kbit/s the 8-byte frames would take ~0.3 ms each, not 2 ms. The compressed
  orbit (110x) means HK aging checks in bench time are synthetic; real battery dynamics would
  not be this deterministic. Otherwise the ECS/TC flow (HMAC, sliding window, SAFE trip with
  hysteresis) is realistic for a student CubeSat.
BLOCK DONE

