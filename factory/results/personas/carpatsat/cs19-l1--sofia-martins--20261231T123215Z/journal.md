# Journal of Sofia Martins

## Block 1, start (min 0)
Read problem.md twice, carefully. This is a lot of new vocabulary. Notes on terms:
- CCSDS, APID, sequence count, sequence flags, length field, MAC, HMAC, HK, EPS, ADCS, SOC all in glossary.
- "MRAM" is NOT in the glossary; from context it is some non-volatile memory holding the config page. "CCSDS" is spelled out but I still do not know the standard. "Debounce" and "hysteresis" are defined, good.
- "aged" in R3 is a strange verb; the example clarifies it: a value is too old if a newer differing report happened more than 200 ms ago (chain 100 ms + 300 ms limit? example says 48 at 450 ms is aged 150 ms, 50 at 550 ms past the 202 ms chain). I will come back to this; it seems main.c just sends in->soc etc. so maybe no ageing is done by me at all. Actually hk_fill just copies latest inputs, so R3 is about how the bench ages a value relative to the latest report; my job is just to send newest values. Good.

Equations for CCSDS header (bytes 0..5 big-endian):
word0 = (version<<13) | (type<<12) | (sec_hdr<<11) | APID
        version=0, type=0, sec_hdr=0, APID=0x02A  => word0 = 0x002A.
word1 = (seq_flags<<14) | seq_count, seq_flags=3 => 0xC000 | (seq & 0x3FFF).
length field L = (data field bytes) - 1. Data field = service byte + n bytes, so L = (1+n)-1 = n.
Total packet bytes = 6 + 1 + n = 7 + n. Check L + 7 = n + 7. ok.

HK data field (10 bytes, indices 0..9):
0: mode; 1: soc; 2..3: rate BE; 4: switches; 5: sun; 6..9: last accepted counter BE.

Ambiguity noted: "first packet after first boot carries configured sequence count + 1 (last_seq is the count of the last packet already sent)". main.c already sets seq = last_seq + 1, so ccsds_build just uses *seq. Fine.

Plan: write ccsds.c and housekeeping.c first (easy, pure packing), then telecommand.c, then modes.c.

Doing: writing ccsds_build/ccsds_parse and hk_fill.
Result: ccsds.c and housekeeping.c written. That already came to 44 typed lines, over my 30-line pace, so typing-left says this block costs 29.3 min. I have only 16 lines of the 60-line hard allowance left, not enough for telecommand.c or modes.c. I will stop here before running (code incomplete).
Feeling: confidence 3/5 (packing bits I understand), frustration 2/5 (I wrote more lines than planned; C plumbing is slow for me).
Next: in the next block write telecommand.c, then modes.c, then run the twin.

BLOCK DONE

## Block 2, start (min 29)
Read telecommand section again. Equations / order:
1. length: n==20 AND header length field p[4..5] == 13 (data 14 bytes - 1).
2. APID: (p[0]&0x07)<<8 | p[1] == 0x02A.
3. MAC: first 8 bytes of HMAC-SHA-256(key, p[0..11]) == p[12..19].
4. counter: (counter - last) mod 2^32 in [1,64] inclusive.
5. opcode in {0,1,2}.
6. if opcode==1: arg==1 AND mode==SAFE AND soc>=110, else code 6.
Filling rule: if n>=12 fill out fields from raw bytes BEFORE any return; if n=10 leave untouched.
Counter spending: after check 4 passes, store last_counter=out->counter on every path (codes 0,5,6); checks 1-4 fail leave it unchanged. So set it right after check 4 passes.

Ambiguity noted: "header length field agrees with the bytes received" - I take it as length+7 == n, and n must be exactly 20. For a 20-byte packet that means length field == 13.

Doing: writing tc_check.
Result: telecommand.c written; 40 typed lines this block (26.7 min with the pace cost). Hard allowance is 60 so I have 20 lines left, not enough for modes.c. Stopping before running since modes.c is still empty (would fail build/mode logic anyway).
Feeling: confidence 3/5, the check order is clear now; frustration 2/5 that C takes me so many lines and my blocks keep running longer than 20 min.
Next: write modes.c next block, then run the twin.

BLOCK DONE

## Block 3, start (min 56)
Writing modes.c. Equations/thresholds:
- SAFE trip: only on a new EPS report (eps_new) when soc < 80 (39.5 % trips, 40.0 % does not).
- Leave SAFE: only when leave_safe (accepted SET_MODE DETUMBLE; tc_check already checked mode SAFE and soc>=110).
- Calm count: on each rate_new, if rate<200 calm++ else calm=0. DETUMBLE->NOMINAL at calm>=10.
- Fast count: on each rate_new, if rate>500 fast++ else fast=0. NOMINAL->DETUMBLE at fast>=3.
- Entering a mode clears calm and fast.
- Switches: ADCS = (mode != SAFE); HEATER = !sun; PAYLOAD = (mode==NOMINAL && sun && payload_ok).
Note: exactly 200 is not <200, exactly 500 is not >500, as stated.

Doing: writing modes_step and modes_switches.
Result: all four files now have code; 33 typed lines this block (22 min).
Feeling: nervous, confidence 2/5. I am not sure my ccsds length field or tc length check match the host tests exactly, and R3 ageing still puzzles me.

Doing: running the twin for the first time (run 1).
Expect: either a host test failure naming one of my functions, or the bench run with some red checks. I mostly worry about host tests for edge cases (n=10 bad length tiny, bad length field, wrap of the counter and sequence count).
Feeling: confidence 2/5, anxiety 3/5.
Result: Run 1 passed everything: build PASS, native-tests 66/66 PASS, all 11 checks PASS, 24/24 points, verdict=pass. Seed 366722286. Worst HK jitter 19 ms (limit 100), R3 worst 41 ms (limit 300), R4 worst 56 ms (limit 250), R7 worst 23 ms (limit 400), R8 23 ms (limit 500), R10 23 ms (limit 500), bus 0 foreign frames, max 15 frames/s.
Feeling: relief and surprise, confidence 5/5, frustration 1/5. I did not expect to pass on the first run; I had read the packet tables very carefully because C bit packing is not my strong side. I am still not 100 % sure I understand R3 "aged" wording or what MRAM is, but the checks passed.
Next: session passed; write feedback.json when the harness asks.

BLOCK DONE