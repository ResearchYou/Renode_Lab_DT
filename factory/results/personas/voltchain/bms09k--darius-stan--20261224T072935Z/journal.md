# Journal of Darius Stan

## Block 1, start (~min 0)
Looked at problem.md fast, mostly the fault table and the check table. It's a battery firmware thing, 15 checks, 29 points. Big C file with TODOs. Ran `check` like submitting on Codeforces: 30 pass, 130 fail, mostly "expected 120, got 0" and CRC tests failing. CRC is the first TODO and the tests give expected values, so I'll try that first. The frame layout is in chain.h: A5, len (cmd+addr+payload), cmd, addr, payload, crc big-endian. In Python I'd do a bit loop. In C I'll copy the standard CCITT loop.
Feeling: confidence 3/5, frustration 2/5. C types are weird but this part looks like normal logic.
Next: write crc16_ccitt and frame_build/frame_parse/chain_rec_decode, run `check`.

## Block 1, check after TODO 1 (~min 25)
Did: filled TODO 1 in chain.c — CRC loop with poly 0x1021 and init 0xFFFF, frame_build with A5/len/cmd/addr/payload/CRC big-endian, frame_parse checking sync/short/len/CRC, frame_build_error with 0xC0|cmd, and chain_rec_decode for 15/19 byte big-endian records. That was more lines than I planned (wrote a small helper be16 too), C is verbose.
Expect: the CRC, frame and record tests go green, chain_transact/auto_address still red, all proto tests still red.
Result: check is taking long to compile/run; verdict not back yet when the block ended. I also peeked at test_proto.c derating tests while waiting (charge 120/60/20/0 at 4.15/4.18/4.20, discharge 600/400/200/100 at 3.10/3.05/3.00/2.95). The helper tables are already there, so limits_update is just picking max cell/min cell/hottest temp and the latch.
Feeling: confidence 3/5, frustration 2/5. Waiting on the compiler is boring.
Next: read the check verdict, fix if I broke something, then do limits_update.
BLOCK DONE

## Block 2, start (~min 60)
Verdict from block 1: CRC and record tests green, but frame_parse returned -4 on valid frames. Found it: CRC covers `len` through payload = flen+1 bytes, I passed flen+2 (included CRC high byte). Fixed that one number.
Also did TODO 2 while I was in chain.c: chain_transact loops attempts (build, send, wait_answer with timeout per hop), keeps error answers as success, returns timeout otherwise; chain_auto_address sends AUTO_ADDRESS addr 0 payload {1} with 2 retries and returns the count byte.
Expect: all chain tests green now, proto tests still mostly red.
Result: chain all green (56 passed, 78 failed overall). While I had momentum I also implemented limits_update in proto.c: scan cell min/max and hottest module, return 0/0 if any module invalid or older than 500 ms (without touching the latch), otherwise discharge_table(vmin,hottest) and charge_table(vmax) with the latch stepping down only, released when the table returns to 12 A.
Result after limits: 72 passed, 46 failed. All limits and charge latch tests green. Still red: soc_update, protect_update, balance_update, plus the big bms.c TODOs (startup/precharge/measure).
Feeling: confidence 4/5, frustration 2/5. Pattern matching against the tests works.
Next: soc_update and balance_update in proto.c, then protection.

## Block 2 late / time check (~min 188+)
Did: implemented soc_update (init all cells to 0.72, coulomb count with current_da/10 A and dt_ms/1000 * 60 / (20*3600), rest timer |I|<=5 for 2000 ms then OCV mean) and balance_update (1 s re-eval, stop band 5 mV for already-bleeding, select >15 mV highest up to 2 per module, clear when not allowed).
Result: check shows 86 passed, 18 failed. All SoC and balancing tests green. Only protect_update (10 tests) and the untested bms.c glue (startup/precharge/measure/control) are left. I typed way more than 30 lines in this block so I probably blew past the 240 min budget.
Feeling: confidence 2/5 about time, frustration 4/5. The online-judge part is almost green but I never even ran the twin, and 18 red is still not passing.
Next: protect_update, then bms.c.
BLOCK DONE

