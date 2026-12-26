# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md and the headers. This is the first time I see CCSDS, APID, HMAC and "housekeeping".
I write the bit equations before touching C:
- Header word 0 = (version<<13)|(type<<12)|(sec_hdr<<11)|APID = 0x02A for telemetry (type 0).
- Header word 1 = (seq_flags<<14)|seq_count = (3<<14)|seq.
- Length = data field bytes - 1; data field = service byte + data, so for n data bytes length = n.
- ccsds_build must return 7+n and advance seq modulo 16384 (wrap 16383 -> 0).
- ccsds_parse returns 0 only if length + 7 == n.

Things I note as unclear for later (I may ask a hint if needed):
- "data field bytes minus one" — does the service byte count in the data field? The table says "6-byte primary header followed by a data field" and "its first byte is the service byte", and ACK has length field 5 with 1 service + 5 data = 6 bytes, so yes: length = (1+n)-1 = n. Good, consistent.
- "length field agrees with the number of bytes" for tc: a 20-byte tc has length field 13 (20-6-1).
- The counter window "last + 1 to last + 64 inclusive, in 32-bit wrapping arithmetic": I will compute uint32_t d = c - last; accept if 1 <= d <= 64 (unsigned wrap handles it).
- "An authentic command with a fresh counter is spent whatever its answer: codes 0, 5 and 6" — after the MAC and window checks pass, update s->last_counter even if opcode/state fails. Codes 1-4 leave it unchanged.

Plan for this block: implement ccsds.c and housekeeping.c first (small, pure), then modes.c; telecommand.c next block if I run out of typed lines.

## Block 1, end (~min 36)
Did: implemented `ccsds_build` and `ccsds_parse` (header fields big-endian, seq masked 0x3FFF and advanced, length = n, parse requires n >= 6 and length + 7 == n) and `modes_step` / `modes_switches` (SAFE trip on eps_new && soc < 80; leave SAFE only on leave_safe; calm count 10 with rate < 200; fast count 3 with rate > 500; reset counts on every mode change; switches exactly per table).
Also wrote housekeeping.c, then `typing-left` told me I was 4 lines over the 60-line allowance, so I reverted housekeeping.c to its stub to fit. I learned that rewriting lines also counts toward the typing budget. Block cost ended at 36 minutes because of the 54 typed lines.
Feeling: confidence 3/5. The bit packing is clear to me, but I have not compiled anything yet, and the typing budget is tighter than I expected. I am also unsure whether `modes_step` should reset counts if it stays in the same mode but gets a new trip condition (soc < 80 twice) — I only reset when mode actually changes, which matches "entering a mode clears the counts".
Next block: redo housekeeping.c and write telecommand.c, then run the twin for the first time.
BLOCK DONE

## Block 2, before run 1 (~min 66)
Doing: wrote `hk_fill` (mode, soc, rate big-endian, switches, sun, counter big-endian) and `tc_check` in the required order: length (n==20 and header length+7==n), APID, 8-byte MAC from HMAC of bytes 0..11, counter window via unsigned `d = c - last`, `1 <= d <= 64`, then update `s->last_counter = c` (spent for codes 0, 5, 6), then opcode and SET_MODE state check (arg==1, mode SAFE, soc >= 110).
Expect: build and host tests should pass now; maybe some bench rule I misread.
Feeling: confidence 3/5, slightly nervous about the host suite exact expectations for ccsds_parse on short buffers.

## Block 2, after run 1 (~min 66 + wait)
Result: build PASS, host tests 66/66 PASS, trusted files PASS, run completes, and every bench check PASS: hk-packets, hk-truth, commands-accepted, commands-refused, safe-mode, mode-logic, bus-discipline. Score 24/24, 11/11 checks, verdict pass.
CS_SEED=205300830.
Feeling: relief and surprise, confidence 5/5, frustration 1/5. The unsigned counter-window subtraction and the "set last_counter right after the window check" rule were the two places I was least sure of, and both passed. The bit equations in the journal paid off.
What helped: writing the bit layout down first; reading the exact order of checks in the telecommand section; noticing that the service byte is part of the data field so length = n.
What was unclear in problem.md: the abbreviation CCSDS/APID were only explained in the glossary (I had to look them up), and the wording "length field agrees with the bytes received" for the telecommand needed the header table to resolve (length field 13 for a 20-byte telecommand). Otherwise the tables were precise.
Next: session passed, write feedback if the harness asks.
BLOCK DONE