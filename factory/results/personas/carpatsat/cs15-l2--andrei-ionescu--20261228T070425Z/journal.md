# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 15)
Read the starter files first, then skimmed problem.md. This is Zephyr, never touched it; the module files are plain C so no HAL nonsense. Wrote the three level 2 modules in one go:
- record.c: generation static counter, CRC over first 12 bytes, write both copies identically, load picks higher valid generation (A on tie). Restore generation in load.
- fault.c: 3 consecutive EPS reports >40 -> payload off for 2000 ms; inrush 45,45 then 40 resets count. ADCS: 500 ms without rate report while switch bit0 on -> off 1000 ms, then wait again.
- planner.c: projected charge at eclipse entry = soc - net_drain * time_to_eclipse; require 46% + ~14.4% eclipse + 20 pt reserve = ~80.5%, hysteresis 8 pts; sun only.
Feeling: confident 3/5, annoyed 1/5 at first-time toolchain. Expect: build and native tests mostly green, maybe planner boundary cases off.
Next: run-twin.

## Block 1, run 2 (~min 33)
Run 1: build/trusted green, host 100/103. Failures: planner-on-at-140-with-20-s-to-eclipse expected on (I was too conservative: I used 40 when payload_w10=0 and clamped negative drain, so predicted charge couldn't rise); record repair-store expected generation 3 after existing MRAM gen 2 but my static gen reset to 1 (store must take max generation from MRAM before incrementing).
Changed: planner uses reported payload_w10 directly and allows net charge (negative drain); record_store reads both copies and increments max existing generation.
Expect: native-tests all green, bench starts.
Feeling: confidence 3/5, frustration 2/5 (3 hints already spent on what the statement mostly said).

## Block 1, run 3 (~min 38)
Run 2: 102/103, record and planner-on-at-140 fixed. New fail: planner-random-low-with-sun expected off got on. My allowance of future charging let a low reported charge project above the on threshold. Hint 4 says keep the off threshold above floor plus the next eclipse. Added a current-charge gate OFF_U8 = 46% + 14.4% + 4 points hysteresis = 64.5%; on still requires projected >= 80.5%.
Expect: native green, bench runs.
Feeling: confidence 3/5, frustration 3/5, I am guessing at the reference planner from failure names.

## Block 1, run 4 (~min 55)
Run 3: host 103/103 green, bench 14/16. R12 only 3.1 s payload vs best 27.7 s; R14 no clean latch-up, planner switched off 30 times on 4.0 W transients. Cause: EPS reports payload_w10=0 when off, so my raw-power projection thought it was charging, turned on, then saw 40 and turned off -> 100 ms chatter.
Changed: predict with nominal 40 (ignore measured 0/40), turn on at projected >= 161 (80.5%) with soc >= 129, keep on down to OFF=123 (61.5%, just above floor+eclipse). This should run ~13 s at end of sun 2 and keep entry charge ~80%.
Expect: host still green (hope planner-on-at-140 tests the keep-on path), bench R12/R14 green.
Feeling: confidence 4/5 that the physics is right now, frustration 2/5.

## Block 1, run 5 (~min 59)
Run 4: host failed only planner-on-at-140-with-20-s-to-eclipse again -> that test must start p->on=false and use payload_w10=0/array charging, so prediction has to use the reported payload power raw (as in run 3, which passed all host). Nominal 40 gave projected 123 < 161.
Changed: off state: raw net power projection, require soc >= 140 (70%) AND projected >= 161. Keep-on: only current reported soc >= 127 (63.5%, above floor+eclipse 121). Reason: when on, projected-at-entry stays ~constant anyway; switching off by current charge avoids 100 ms chatter from payload_w10 flipping 0/40. Expect sun2 payload ~15+ s then pause/recharge, floor safe.
Expect: host green, R12/R14 green.
Feeling: confidence 3/5, frustration 3/5. I want my STM32 board back.

## Block 2, run 5 (~min 36)
Ran the prepared planner. Result: ALL GREEN 34/34, 16/16 checks. Host 103/103, R12 payload 88.6% of best, R14 latch-up 28 ms and transients clean, R11 floor 53.4%, R15 505 ms.
Feeling: relieved 5/5, still think Zephyr/Renode tooling is strange compared to CubeIDE, but the lab itself is solid.
Done.

BLOCK DONE