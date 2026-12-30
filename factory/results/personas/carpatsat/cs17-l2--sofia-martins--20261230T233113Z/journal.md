# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. Terms I had to look up in the glossary: APID, CCSDS, MAC, HK, MRAM, CRC, SOC, ADCS, EPS. Some abbreviations in the narrative (e.g. "cut 1", "command set A/B") are only defined in the timing section. "u8"/"u16"/"w10"/"ds" are not in the glossary but I infer u8=unsigned 8-bit, u16=unsigned 16-bit, _w10 = 0.1 W units, eclipse_entry_ds = 0.1 s units.

Energy planning maths written before coding:
needed = 46.0 + 14.4 + reserve = 60.4 + reserve (%).
I choose the "predict charge at eclipse with payload off" kind with reserve 18 points (text says 8..24 passes, reference 20). Predicted extra charge in sun:
net power = array_W - (base 0.90 + ADCS 0.70) W.
Per bench second the battery changes by 110 Ws / 3600 / capacity_Wh * 100 %.
With capacity ~7.8 Wh and net 2.9 W this is about 1.14 % per second.
Predicted(%) = reported_soc*0.5 + rate * eclipse_entry_ds*0.1.
Use hysteresis: turn on above 80.4 %, keep on above 78.4 %, off otherwise and always off in eclipse.

Undefined/ambiguous notes so far: the statement says "the given planner_payload and record.c/fault.c at level 1 are replaced by yours" but the stubs say level 2; I assume these stubs are what I fill in. The 14.4% eclipse cost is "up to" in the text, then used as exact in needed.

Plan: implement planner.c first.
Did: wrote planner_payload with the payload-off prediction, reserve 18, 2-point turn-on hysteresis. Wrote record_load/record_store; generation is read from the copies before incrementing, both copies written with the same new generation and CRC computed over the first 12 bytes. I did not run the twin yet because fault.c is still the empty stub and I expect the host suite would fail on it.
Feeling: confidence 3/5, frustration 2/5. The wording "generation counts up from 1 on every store" vs "record_load returns newest copy" made me wonder whether generation should be a static counter or read from MRAM; reading MRAM seemed safer across resets.
Next block: fault.c, then first run-twin.

## Block 2, before run 1 (~min 31)
Did: wrote fault_step. Payload: count EPS reports with payload_w10 > 40, reset on <=40 (so two 45 reports then 40 reset), on count 3 switch off until now+2000 ms. ADCS: remember time of last rate report; if switch bit 0 is on and 500 ms pass without rate_new, keep ADCS off for 1000 ms, then reset the timer so the board has time to answer after re-enable.
Expect: host suite green, bench checks mostly green on first try.
Run: first run-twin now.
Result: all green on the first run! 104/104 host cases, 16/16 checks, 34/34 points, 14/14 task checks. R11 worst 59.6% (limit 44), R12 56.3% of best (limit 30), R14 latch-up cleared in 43 ms (limit 500), R15 ADCS off acted in 515 ms (limit 800), R13 worst 1020 ms (limit 2000).
Feeling: confidence 5/5, frustration 1/5. Surprised it all worked first time; the careful reading of the planner example and the hysteresis note paid off.
Next: write feedback.
BLOCK DONE

