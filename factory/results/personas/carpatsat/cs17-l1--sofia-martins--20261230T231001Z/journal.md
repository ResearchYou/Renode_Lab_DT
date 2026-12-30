# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md once, slowly. It is in English and very dense. I write down the terms I must look up in the glossary and the ones that are NOT defined there:
- CAN, CCSDS, APID, EPS, ADCS, HMAC, ACK, HK, SOC, MAC, UART, ADC are in the glossary.
- "MRAM" is used everywhere (e.g. "MRAM configuration page") but I did not see its abbreviation expanded. I only understand that it is non-volatile memory surviving a power cut.
- "CCSDS" is expanded, "APID" is only "application process id", I would not know what a "process" is here; the glossary says both directions use 0x02A, so I will just compare the number.
- "HMAC-SHA-256" is defined as keyed hash, good. "MAC" is the first 8 bytes.
- "RTOS", "Zephyr", "Renode" not explained in the statement, only in the lab path; I ignore them.
- "spare[8]" fields in the structs: comment says "yours", so free scratch memory. Fine.
- The phrase "a silent unit's repeated last value is not aged past its report chain" in R3 is very hard to parse; I re-read the ADCS example three times and I think it means HK may only carry a value that some unit actually reported in the last 300 ms, measured from the report that last changed/stated it. I will come back to this when doing housekeeping.

The maths of the header (packet layout, lines 49-57):
- word0 = (version<<13)|(type<<12)|(sec<<11)|APID. For telemetry: version 0, type 0, sec 0, APID 0x02A -> 0x002A, bytes 00 2A.
- word1 = (3<<14)|seq = 0xC000|seq, 14-bit, wraps modulo 16384.
- word2 = length = data field bytes - 1. Data field includes the service byte. For ACK: 1 service + 5 = 6 -> length 5. For HK: 1 + 10 = 11 -> length 10.
- Total packet bytes: 6 header + 1 service + n data = 7 + n.

I will start with the simplest pure file, ccsds.c: pack the header, copy service then data, increment sequence count modulo 16384; parse header big-endian and check length+7 == n.
Expect: host tests ccsds pass, but the whole run cannot pass yet because the other three modules still return placeholders. I will run-twin once to see the report format after writing ccsds and maybe housekeeping.
Also wrote hk_fill (10 bytes after service): mode, soc, rate big-endian (I must swap the little-endian CAN value bytes), true switches byte as given, sun 0/1, counter big-endian. This is just packing, no logic.
I will run the twin once now to see how the host suite reports and to check my two files before writing the harder telecommand and mode code.
Expect: ccsds and hk host cases green, telecommand and modes red because they are still stubs.
Result (run 1): build PASS. Host suite FAIL 24 of 66 cases right. The shown failures are all tc-... cases (the stub returns code 1, out fields 0). The expected tuple is `code, out.counter, out.opcode, out.arg, s->last_counter` (e.g. tc-valid-noop expects 0, 97889, 0, 0, 97889). Since 24 cases are right, I think all ccsds and housekeeping host cases pass. No bench run because host suite was red, as the statement said.
Feeling: confidence 4/5 on ccsds and housekeeping now; a bit relieved the build is clean. Frustration 2/5 still on R3 wording to check later in the bench.
Next block: implement tc_check with the 7 checks in order, using hmac_sha256 from the bench header.

## Block 2, start (~min 31)
Telecommand checks written out as a table before coding:
1. length: n == 20 AND header bytes 4-5 (big-endian) == 13 (since length+7 == n). Else 1.
2. APID: ((p[0] & 0x07) << 8) | p[1] == 0x02A. Else 2.
3. MAC: HMAC-SHA-256(key 16 bytes, p[0..11]) first 8 bytes == p[12..19]. Else 3. `hmac_sha256(key, klen, m, n, out[32])` is in obc_bench.h.
4. counter window: unsigned 32-bit difference d = counter - last_counter (C wraps); accept 1 <= d <= 64. Else 4. This handles wrap and replay (d=0) and last+65 (d=65).
5. opcode: 0, 1 or 2. Else 5.
6. state: only if opcode 1: accept only arg == 1 && mode == SAFE && soc >= 110; else 6.
7. else 0.
Side effect: codes 0, 5 and 6 replace last_counter with out->counter; codes 1-4 leave it. Output fields filled whenever n >= 12, BEFORE the checks (so even for code 1 or 2). For n=10, untouched.
Plan: fill out fields first when n >= 12, then the checks in order. On code 0/5/6 set s->last_counter = cnt.
Expect: all tc host cases pass (including bad-length-short/long/field, bad-apid-and-mac, tiny).
I wrote tc_check with that order. For the MAC I compare the 8 bytes one by one and return 3 on the first mismatch. I used `(uint32_t)(cnt - last) - 1u >= 64u` to reject d=0 and d>64 in one test; I hope this is not too clever, but I traced d=64 -> 63 < 64 accepted, d=65 -> 64 rejected, d=0 -> wraps to 0xFFFFFFFF rejected.
Running the twin now to see tc cases.
Expect: tc host cases pass, modes still fail (stub). Still no bench because host suite will be red on modes.
Result (run 2): build PASS; host 49 of 66 right, and all shown failures are modes-... (expected 2, got 1, i.e. DETUMBLE instead of NOMINAL). That means all 25 tc cases and the 24 earlier ones are green. Still no bench because host suite red.
Feeling: confidence 5/5 on tc now. Took 30 minutes again; I am at minute 61 of 180 with 14 runs left. Still OK on time, but I should be a bit quicker on the next two files.
Next block: modes_step and modes_switches.

## Block 3, start (~min 61)
Mode machine, writing the rules as I read them:
- Trip: if eps_new && soc < 80 -> SAFE. Note strict `< 80`: 80 (40.0 %) stays, 79 (39.5 %) trips. Clear counters.
- Leave SAFE: only if leave_safe true -> DETUMBLE. Clear counters.
- DETUMBLE -> NOMINAL: on rate_new calls, count consecutive rate_x100 < 200 (strict; 200 = 2.00 is not below). At 10 -> NOMINAL, clear counters. Any report >=200 resets calm to 0.
- NOMINAL -> DETUMBLE: on rate_new, count consecutive rate_x100 > 500 (strict; 500 = 5.00 is not above). At 3 -> DETUMBLE, clear counters. Any report <=500 resets fast to 0.
- SAFE ignores rate reports.
Switches: ADCS = (mode != SAFE); HEATER = !sun (on in eclipse every mode); PAYLOAD = (mode == NOMINAL) && sun && payload_ok.
I need to be careful that counts only update when the corresponding *_new flag is true, because modes_step is also called every 50 ms without a new report.
Expect: all host cases pass, then the bench runs for the first time. The bench will still fail some checks because planner/fault/record are level 2? No: problem says given planner.c etc are wired and stay. Only my four modules matter at level 1. Maybe the bench passes everything if my modules are right.
Result (run 3): PASS everything! Build PASS, host 66/66, and all 11 checks green: hk-packets worst jitter 19 ms, hk-truth worst age 76 ms, ACK worst 66 ms, SAFE trip 21 ms and leave 21 ms, mode logic 0 wrong, bus discipline longest keepalive gap 500 ms and 15 frames/s. Seed 119206730. Score 24/24, task 9/9, verdict pass.
Feeling: very relieved, confidence 5/5. I was worried about R3 wording (that sentence about a silent unit's repeated last value really needs a clearer rephrasing in the statement, and MRAM is never expanded), but my straightforward packing of the latest inputs passed because main.c calls hk_fill right after taking reports. I did not need any hint. Total session time used: about 61 + 25 = 86 minutes, 3 runs.
Next: write feedback.json.

BLOCK DONE

