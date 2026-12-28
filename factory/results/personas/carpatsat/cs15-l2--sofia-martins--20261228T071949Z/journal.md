# Journal of Sofia Martins

## Block 1, start (~min 0)
Doing: read `problem/problem.md` completely and the three contract files `src/planner.c`, `src/record.c`, `src/fault.c`; checked `include/obc_modules.h`, `obc_bench.h`, `main.c`, `modes.c`, `bench.c`, `crc32.c`.
Notes/language:
- Abbreviations I noted: CCSDS, APID, HK, MRAM, CRC, EPS, ADCS, SOC, OBC, TC, TLM. Most are in the glossary, good; "MRAM" is only expanded as "non-volatile memory" there. "u16"/"u32"/"u8" are not in the glossary, I read them as unsigned 8/16/32-bit integers.
- Ambiguity: `src/planner.c` comment says payload "3.60 W", while the statement's energy section says payload 4.00 W (and the latch-up is 4.00 + 2.40 = 6.4 W, so 4.00 W looks right). I will write this down and not silently pick one.
- The record contract is clear: 16 bytes, `crc = CRC-32` of the 12 bytes before `crc`, both copies must hold same new generation and state when `record_store` returns. Equation: bytes 0..11 = generation(4) || counter(4) || seq(2) || mode(1) || reserved(1); crc = crc32(bytes 0..11). Generation = previous valid generation + 1, or 1 if neither copy is valid.
- `record_store` receives `r` with counter/seq/mode from `main.c` (other fields zero), so it must fill generation, reserved=0 and crc itself.
- For fault: latch-up count only on `in->eps_new` reports with `payload_w10 > 40`; reset the consecutive count on any EPS report <= 40. Keep payload off until `now_ms + 2000`. For ADCS silence: if no `rate_new` for >= 500 ms while switch bit 0 is on, keep ADCS off for 1000 ms, then release; 400 ms gap must not trigger.
- I will start with `record.c` because it is small and self-contained.

## Block 1, writing record.c (~min 10)
Doing: implement `record_load` (read both, check crc32 of first 12 bytes, choose valid copy with higher generation, A on tie) and `record_store` (load previous valid generation, next = prev+1 or 1, fill reserved=0 and crc, write both copies with the same struct).
Expect: record functions compile; host record tests should pass; planner and fault still stubs so full run later.
Feeling: confidence 3/5 on record, 2/5 on planner energy numbers until I write the equations. The 3.60 W vs 4.00 W sentence is annoying.
Next: write record.c, then start equations for the planner reserve in the next block.

Result: wrote `record.c` (validated CRC of 12 bytes, chose higher generation with copy A on tie; store computes next generation from valid copy and writes both A and B with identical struct and fresh CRC). `typing-left` says 30 typed lines of 60 allowance, block costs 20 minutes.
Feeling: confidence 3/5, frustration 2/5 (mostly the 3.60/4.00 W discrepancy). Did not run the twin yet because planner and fault are still empty stubs.
Next block: write fault.c, then derive the planner energy equations (eclipse cost in % = P*t*110/3600/capacity*100).

## Block 2, writing fault.c (~min 30)
Doing: implemented `fault_step` with state in `f->spare`: consecutive count of EPS reports with `payload_w10 > 40` (3 triggers `payload_off` for 2000 ms; any report <=40 resets the count, so two 4.5 W inrush reports followed by 4.0 W reset and do not trigger). ADCS: track last `rate_new` time, initialize on first call; if switch bit 0 is on and no rate for >=500 ms, set ADCS off until now+1000 ms; while off keep timer fresh, and while switch bit 0 is off reset timer. 400 ms gap stays below 500 ms.
Expect: host fault tests pass (latch-up triggers on 3rd; inrush doesn't; 400ms gap no off; 500ms silence off then back after 1s).
Feeling: confidence 4/5 on fault, 2/5 on planner wording.

## Block 2, planner equations (~min 38)
Math notes for `planner_payload` (character writes equations first):
- One bench second = 110 orbital seconds. E[Wh] = P[W] * t_bench[s] * 110 / 3600. Charge in percentage points = E[Wh] / C[Wh] * 100.
- With worst battery C = 7.6 Wh, 1 W for 1 bench s = (110/3600)/7.6*100 = 0.40205 points/(W*s).
- Eclipse loads = base 0.90 + ADCS 0.70 + heater 0.70 = 2.30 W; with +4% tolerance 2.392 W. One 15 s eclipse costs 2.392*15*0.40205 = 14.43 points. Statement also says "up to 14.4 %", matches.
- Statement says reserve range 8..24 points above floor (46.0) plus one eclipse, reference 20 points; 26 points fails high-charge-on host tests. So required reported charge at eclipse entry = 46 + 20 + 14.43 = 80.43 %.
- In sun, base+ADCS = 1.60 W, with 4% = 1.664 W. Payload = 4.00 W (using statement, not the 3.60 W comment), with 4% = 4.16 W. Projected charge at eclipse entry if payload stays on: soc_entry = soc + (array_w - 1.664 - 4.16) * t_to_eclipse * 110/3600/7.6*100, with t_to_eclipse = eclipse_entry_ds/10 s.
- Turn payload on if soc_entry >= target (+0.5 point hysteresis when off->on); stay on if >= target; off in eclipse and p->on=false.
Feeling: confidence 3/5; the 3.60 vs 4.00 W discrepancy is still unresolved, and the reserve wording is ambiguous ("above the floor plus one eclipse"), but the numbers 46+20+14.4 = 80.4 line up with the statement's 24 vs 26 boundary (46+24+14.4=84.4 vs 46+26+14.4=86.4; a "high charge" test around 85 % fits). If host tests fail I will check this.
Next block: write planner.c (within typing allowance), then run the twin to see host and bench results.

## Block 3, planner.c and run 1 (~min 55)
Doing: wrote `planner.c` with target 46 + 20 + 14.43 = 80.43 % at eclipse entry, projected using array minus base+ADCS plus payload 4.16 W, hysteresis 0.5 points. Ran `run-twin` (run 1).
Result: build PASS, trusted inputs PASS, host suite 100/103: `planner-on-at-140-with-20-s-to-eclipse` expected 1,1 got 0,0; `record-repair-store` and `record-load-after-repair` expected generation 3 got 1. Bench checks not run because the host suite failed.
Feeling: confidence 2/5 at first, but the failures are informative. The record failure showed the repair case expects the generation counter to continue after both MRAM copies are damaged (from the previous successful store), so a static last-generation value is needed. The planner case at 70 % with 20 s to eclipse showed the projection must assume the payload is off while charging to eclipse (net = array - base - ADCS), then compare with the same 46+20+eclipse target. I removed the payload term from the projection; 3.60 vs 4.00 W no longer matters for the planner.

## Block 3, run 2 (~min 62)
Doing: `record.c` uses static `last_gen`, takes max with any valid copy generation, increments; `planner.c` projects charge to eclipse entry with off-load only. Ran `run-twin` (run 2, seed 546139911, 33 typed lines, block cost 22 min).
Result: ALL PASS, 34/34 points, 16/16 checks. Host 103/103. R11 true charge worst 60.927 % vs limit 44; R12 payload yield 62.3 % vs limit 30; R13 power-cut PASS; R14 latch-up PASS (worst 1 ms vs 500; transients judged 2 of 3 inrush and 2 of 6 4.0 W); R15 ADCS recovery PASS (516 ms vs 800).
Feeling: confidence 5/5, relief; still think the statement's "3.60 W" in planner.c contradicts "4.00 W" in the statement and "reserve from 8 to 24 points above the floor plus one eclipse" is hard to parse even after passing, and "u8/u16/u32" and "MRAM" expansion are missing from the glossary.
Next: session passed; write feedback when the harness asks.
BLOCK DONE