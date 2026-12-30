# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. Level 1 files (ccsds, telecommand, modes, housekeeping) stay untouched; I must write planner.c, record.c, fault.c. I looked up the abbreviations: CCSDS, APID, MAC, HMAC, SOC, EPS, ADCS, MRAM, CRC. Several are only in the glossary, not explained in the task text itself (e.g. "MRAM", "latch-up", "inrush", "hysteresis"). The glossary helps.

Math notes before coding:
- Battery 7.6-8.4 Wh; array 4.2-4.8 W in sun; loads base 0.90 + ADCS 0.70 = 1.6 W in sun with payload off, heater off. Net charge in sun = array - 1.6 W.
- Percent charge change per bench second at net P watts: P * (110/3600) / 8.0 * 100 = P * 0.382 %/s (assuming 8.0 Wh). In 0.5 % units: P * 0.764.
- Predictive planner: predicted SOC at eclipse = SOC + net*time_to_eclipse. Target = floor 46 + one eclipse ~14.4 + reserve 20 = 80.4 % (161 in 0.5 % units). Matches host common cases: off <=60 %, off <42.5 %+20 s sun, on at 90 %, on at full.
- Record: both copies identical before packet; generation increments; crc32 over first 12 bytes.
- Fault: 3 consecutive EPS reports payload_w10 > 40 (not >45, so 4.5 W inrush of 2 reports does not count); off >=2000 ms. ADCS: no rate report 500 ms while on -> off 1000 ms; 400 ms gap normal.

Plan for this block: implement record.c only (~30 typed lines). Step 1 done (reading).
Did: wrote record.c: record_store increments static generation, sets reserved 0, computes crc32 over 12 bytes, writes both A and B with the same struct; record_load checks reserved==0 and CRC, picks higher generation, A on tie, false if neither valid.
Typing: 31 lines, slightly over the 30 pace (20.7 min). No run yet.
Feeling: confidence 3/5, some doubt whether record_load should reject reserved != 0 — contract only says valid CRC, but reserved is always 0 so harmless. Also unsure whether generation should resume from loaded value after a power cut; I made it resume so generations stay increasing.
Next block: planner.c.
BLOCK DONE

## Block 2 (~min 21)
Did: wrote planner.c: predictive planner, payload off in eclipse, estimate charge at eclipse entry using net array - 1.6 W and 8.0 Wh over 110 s orbit seconds, compare with 46 + 14.4 + 20 = 80.5 % (target 161 in 0.5 % units).
Expect: host planner common cases pass: off <=60 %, off at 42.5 % with 20 s sun, on at 90 %, on at full battery.
Tried `check`: "This lab has no quick check; use run-twin." Noted.
Feeling: confidence 3/5 on the integer scaling (275/36000); I checked one example by hand: 2.9 W over 20 bench s gives 22.1 %, seems right.
Next: fault.c, then first run-twin.
BLOCK DONE

## Block 3 (~min 41)
Did: wrote fault.c with state in spare[]: payload counts consecutive eps_new reports with payload_w10 > 40, triggers at 3 and keeps off 2000 ms; ADCS tracks last rate_new time, if switch on and 500 ms silence keeps off 1000 ms then clears and resets timer. 400 ms gap cannot trigger.
Expect: build + native tests green for all three modules; bench checks maybe some red if my planner reserve or timing is off.
Feeling: confidence 3/5, nervous about first bench run. Typing 34 lines (22.7 min).
Next: run-twin #1.
BLOCK DONE

## Block 3, run 1 (result)
Ran run-twin #1 (seed 584521293). All checks green on the first try: host 104/104, R11 true charge worst 60.12 % vs 44 limit, R12 payload yield 59.8 % of best vs 30 limit, R13 power cut 1020 ms vs 2000 limit, R14 latch-up 36 ms vs 500 limit, R15 ADCS 514 ms vs 800 limit. Build, housekeeping, commands, modes, bus all pass. Score 34/34, 16/16 checks, verdict pass.
Feeling: relief, confidence 5/5. I checked the numbers by hand but I did not expect every check on the first run. I still find the statement's wording heavy: many abbreviations are only defined in the glossary, and "reserve above the floor plus one eclipse" took me a few readings to parse as 46 + 14.4 + R. The terms "latch-up", "inrush" and "hysteresis" are also not explained outside the glossary. But the host suite 104/104 confirms my integer scaling for the planner.
Ending: passed.
BLOCK DONE